"use strict";

const byId = id => document.getElementById(id);
const state = {
  doc: "", session: "", quiz: "", data: null, busy: false, settings: {}, speech: null, lastSpeech: null,
  sourceMode: "source", podcastDuration: "short", noteId: "", showAllCards: false, figuresDoc: "", figures: [],
};
const freshProfile = () => crypto.randomUUID().replaceAll("-", "");
const profiles = JSON.parse(localStorage.getItem("studyProfiles") || '[{"key":"","name":"Principal"}]');
const t = (fr, en) => byId("language").value === "en" ? en : fr;
const selection = () => byId("profile").value;
const preference = name => "professeur:" + selection() + ":" + name;
const applied = name => localStorage.getItem(preference(name)) || "";
const notice = text => { byId("status").textContent = text; };
const remote = () => {
  const provider = applied("onlineProvider");
  const confirmed = byId("remote").checked;
  if (provider && !state.agentRoutingReady) {
    byId("remote").checked=false;
    notice(t("Routage indisponible. Redémarre le serveur V3.2. Mode local actif.", "Restart the V3.2 server. Local mode active."));
    return false;
  }
  byId("remote").checked = false;
  if (provider === "ollama") return Boolean(state.settings.remote && confirmed);
  if (!state.settings.online?.[provider]) return false;
  if (
    confirmed
    || (provider === "gemini" && applied("rememberGeminiStudy") === "yes")
    || (provider === "groq" && applied("rememberGroqStudy") === "yes")
    || (provider === "deepseek" && applied("rememberDeepseekStudy") === "yes")
  ) return true;
  const name = {gemini:"Google Gemini",groq:"Groq",mistral:"Mistral",deepseek:"DeepSeek",qwen:"Qwen · DashScope"}[provider];
  if (!name) return false;
  return window.confirm(t(
    "Autoriser l’envoi de la question, d’extraits du cours et de l’historique utile à " + name + " pour cette action ?",
    "Send the question, course excerpts and relevant history to " + name + " for this action?"
  ));
};
const translate = [...document.querySelectorAll("[data-en]")].map(node => [node, node.textContent]);

function studyHeaders(requestId = "") {
  const headers = {"Content-Type": "application/json", "X-Study-Profile": selection()};
  if (applied("model")) headers["X-Study-Model"] = applied("model");
  if (requestId) headers["X-Study-Request-Id"] = requestId;
  if (remote()) {
    headers["X-Study-Remote-Consent"] = "yes";
    headers["X-Study-Provider"] = applied("onlineProvider") || "ollama";
  }
  return headers;
}

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function button(label, handler) {
  const result = node("button", label);
  result.type = "button";
  result.addEventListener("click", handler);
  return result;
}

function optionList(select, rows, selected) {
  select.replaceChildren(...rows.map(([key, label]) => new Option(label, key)));
  if (rows.some(([key]) => key === selected)) select.value = selected;
}

async function api(path, {data, method = data === undefined ? "GET" : "POST", output = "json",
                          sendRemote = false, signal} = {}) {
  const headers = {"X-Study-Profile": selection()};
  if (applied("model")) headers["X-Study-Model"] = applied("model");
  if (sendRemote) {
    headers["X-Study-Remote-Consent"] = "yes";
    headers["X-Study-Provider"] = applied("onlineProvider") || "ollama";
  }
  let body = data;
  if (data !== undefined && !(data instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  const response = await fetch(path, {method, headers, body, signal});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(typeof error.detail === "string" && byId("language").value === "fr"
      ? error.detail : t("Cette opération a échoué.", "The operation failed.") + " (" + response.status + ")");
  }
  if (response.status === 204) return null;
  if (output === "speech") {
    const rawTimings = response.headers.get("X-Word-Timings");
    let wordTimes = null;
    if (rawTimings) {
      try {
        const parsed = JSON.parse(rawTimings);
        if (Array.isArray(parsed) && parsed.length) {
          wordTimes = parsed.map(item => Array.isArray(item)
            ? {start: Number(item[0]) || 0, end: Number(item[1]) || 0}
            : {start: Number(item?.start) || 0, end: Number(item?.end) || 0});
        }
      } catch {}
    }
    const blob = await response.blob();
    const speechEngine = response.headers.get("X-Speech-Engine") || "";
    const speechVoice = response.headers.get("X-Speech-Voice") || "";
    const wordTimesExact = response.headers.get("X-Word-Timings-Exact") === "1";
    return {blob, wordTimes, wordTimesExact, speechEngine, speechVoice};
  }
  return output === "blob" ? response.blob() : response.json();
}

let queuedVisual = null;
let guidedLesson = null;
let queuedLesson = null;
let lessonStarting = false;
let programmePreparation = null;
let courseOutlineChapters = [];
let activeLessonSeq = 0;
let activeLessonRunning = false;
let activeLessonContext = null;
let chapterQuestions = null;

const processingAvgSec = {
  general: 8,
  lesson: 12,
  audio: 4,
  image: 16,
  quiz: 9,
  import: 8,
};

const processingBar = (() => {
  let timer = 0;
  let hideTimer = 0;
  let active = false;
  let startedAt = 0;
  let stageStartedAt = 0;
  let expectedSec = 8;
  let kind = "general";
  let pct = 0;
  let label = "";

  const formatDuration = sec => {
    const s = Math.max(0, Math.round(sec));
    if (s < 60) return `${s} s`;
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return rem ? `${m} min ${rem} s` : `${m} min`;
  };

  const render = () => {
    const bar = byId("topProcessingBar");
    if (!bar) return;
    const edgeFill = byId("topProcessingEdgeFill");
    const miniFill = byId("topProcessingMiniFill");
    const lblEl = byId("topProcessingLabel");
    const pctEl = byId("topProcessingPct");
    const etaEl = byId("topProcessingEta");
    const clamped = Math.max(0, Math.min(100, Math.round(pct)));
    bar.setAttribute("aria-valuenow", String(clamped));
    if (edgeFill) edgeFill.style.width = clamped + "%";
    if (miniFill) miniFill.style.width = clamped + "%";
    if (lblEl) lblEl.textContent = label || t("Traitement en cours…", "Processing…");
    if (pctEl) pctEl.textContent = clamped + " %";
    if (etaEl) {
      const elapsed = Math.max(0, (Date.now() - startedAt) / 1000);
      if (clamped >= 100) {
        etaEl.textContent = t(`Terminé (${formatDuration(elapsed)})`, `Done (${formatDuration(elapsed)})`);
      } else {
        const rem = Math.max(1, expectedSec - elapsed);
        etaEl.textContent = elapsed >= expectedSec * 0.92
          ? t(`Finalisation… · ${formatDuration(elapsed)}`, `Finalizing… · ${formatDuration(elapsed)}`)
          : t(`~${formatDuration(rem)} restantes · ${formatDuration(elapsed)}`, `~${formatDuration(rem)} left · ${formatDuration(elapsed)}`);
      }
    }
  };

  const tick = () => {
    if (!active) return;
    const elapsed = (Date.now() - stageStartedAt) / 1000;
    const target = 94 * (1 - Math.exp(-elapsed / Math.max(2.5, expectedSec * 0.55)));
    if (target > pct) pct = Math.min(94, target);
    render();
  };

  return {
    start(nextLabel, nextKind = "general", customExpectedSec = null) {
      clearTimeout(hideTimer);
      clearInterval(timer);
      active = true;
      kind = nextKind || "general";
      expectedSec = customExpectedSec || processingAvgSec[kind] || 8;
      startedAt = Date.now();
      stageStartedAt = startedAt;
      pct = 8;
      label = nextLabel || t("Traitement en cours…", "Processing…");
      const bar = byId("topProcessingBar");
      if (bar) bar.hidden = false;
      render();
      timer = setInterval(tick, 250);
    },
    stage(nextLabel, minPct = null, nextKind = null, customExpectedSec = null) {
      if (!active) {
        this.start(nextLabel, nextKind || "general", customExpectedSec);
        return;
      }
      if (nextKind) kind = nextKind;
      if (customExpectedSec) expectedSec = customExpectedSec;
      else if (nextKind && processingAvgSec[nextKind]) {
        const elapsedSoFar = (Date.now() - startedAt) / 1000;
        expectedSec = Math.max(elapsedSoFar + 2, elapsedSoFar + processingAvgSec[nextKind]);
      }
      stageStartedAt = Date.now();
      if (typeof minPct === "number" && minPct > pct) pct = Math.min(95, minPct);
      if (nextLabel) label = nextLabel;
      render();
    },
    done(finalLabel = "") {
      if (!active) return;
      clearInterval(timer);
      const elapsed = Math.max(1, (Date.now() - startedAt) / 1000);
      if (processingAvgSec[kind] && elapsed < 120) {
        processingAvgSec[kind] = Math.round(processingAvgSec[kind] * 0.65 + elapsed * 0.35);
      }
      active = false;
      pct = 100;
      if (finalLabel) label = finalLabel;
      render();
      hideTimer = setTimeout(() => {
        const bar = byId("topProcessingBar");
        if (bar && !active) bar.hidden = true;
      }, 520);
    },
    stop() {
      clearInterval(timer);
      clearTimeout(hideTimer);
      active = false;
      const bar = byId("topProcessingBar");
      if (bar) bar.hidden = true;
    },
    isActive() { return active; },
  };
})();

async function run(task, progressLabel = "") {
  if (state.busy) return;
  state.busy = true;
  notice(progressLabel || t("Traitement en cours…", "Working…"));
  processingBar.start(progressLabel || t("Traitement en cours…", "Processing…"), "general");
  const controls = ["documents", "profile", "language", "sessions", "quizHistory", "newProfile"];
  controls.forEach(id => { byId(id).disabled = true; });
  try {
    await task();
    if (byId("status").textContent === (progressLabel || t("Traitement en cours…", "Working…"))) notice("");
    processingBar.done(t("Traitement terminé", "Completed"));
  } catch (error) {
    processingBar.stop();
    notice(error.message);
  } finally {
    controls.forEach(id => { byId(id).disabled = false; });
    state.busy = false;
    if (queuedLesson || queuedVisual) {
      const nextTask = queuedLesson || queuedVisual;
      if (queuedLesson) queuedLesson = null;
      else queuedVisual = null;
      void run(nextTask);
    }
  }
}

function requireDoc() {
  if (!state.doc) throw Error(t("Importez ou sélectionnez un support de cours.", "Import or select a study source."));
  return state.doc;
}

function context() {
  return {document_id: requireDoc(), language: byId("language").value, level: byId("level").value};
}

function sourceLabel(pages) {
  return t("Pages ou sections utilisées", "Source pages or sections") + " · " + pages.join(", ");
}

function sourceButtons(pages) {
  const list = node("div", undefined, "actions citations");
  list.append(node("small", sourceLabel(pages)));
  pages.forEach(page => list.append(button(String(page), () => run(async () => {
    const section = await api("/documents/" + requireDoc() + "/pages/" + page);
    byId("sourceText").textContent = section.text;
    byId("sourceDialog").showModal();
  }))));
  return list;
}
byId("closeSource").addEventListener("click", () => byId("sourceDialog").close());
function syncAiModeUi() {
  const onlineActive = Boolean(byId("onlineProvider").value);
  byId("modeOnline").checked = onlineActive;
  byId("modeLocal").checked = !onlineActive;
  const localGroup = byId("localAiGroup");
  const onlineGroup = byId("onlineAiGroup");
  localGroup.classList.toggle("is-active", !onlineActive);
  localGroup.classList.toggle("is-inactive", onlineActive);
  onlineGroup.classList.toggle("is-active", onlineActive);
  onlineGroup.classList.toggle("is-inactive", !onlineActive);
  byId("localModeBadge").textContent = !onlineActive ? t("Actif", "Active") : t("Désactivé", "Disabled");
  byId("onlineModeBadge").textContent = onlineActive ? t("Actif", "Active") : t("Désactivé", "Disabled");
}

function voiceOptionLabel(name) {
  if (name === "Piper Pierre") return t("Piper Pierre (masculine · ultra-rapide · 0,2 s)", "Piper Pierre (male · ultra-fast · 0.2s)");
  if (name === "Piper Gilles") return t("Piper Gilles (masculine · ultra-rapide · 0,2 s)", "Piper Gilles (male · ultra-fast · 0.2s)");
  if (name === "Piper Siwis") return t("Piper Siwis (féminine · ultra-rapide · 0,2 s)", "Piper Siwis (female · ultra-fast · 0.2s)");
  if (name === "Piper Jessica") return t("Piper Jessica (féminine · ultra-rapide · 0,2 s)", "Piper Jessica (female · ultra-fast · 0.2s)");
  if (name === "Piper Tom") return t("Piper Tom (masculine · rapide · 0,4 s)", "Piper Tom (male · fast · 0.4s)");
  if (name === "Piper MLS") return t("Piper MLS (rapide · 0,4 s)", "Piper MLS (fast · 0.4s)");
  if (name.startsWith("Supertonic")) return name + t(" (moyenne · ~3 s)", " (medium · ~3s)");
  if (name === "Pocket TTS Estelle") return t("Pocket TTS Estelle (lente · ~9 s)", "Pocket TTS Estelle (slow · ~9s)");
  return name;
}

function modelOptionLabel(name) {
  if (name === "qwen2.5:1.5b") return t("qwen2.5:1.5b (ultra-rapide · ~108 tok/s)", "qwen2.5:1.5b (ultra-fast · ~108 tok/s)");
  if (name === "llama3.2:1b") return t("llama3.2:1b (ultra-rapide)", "llama3.2:1b (ultra-fast)");
  if (name === "llama3.2:3b") return t("llama3.2:3b (rapide)", "llama3.2:3b (fast)");
  if (name === "gemma3:4b") return t("gemma3:4b (équilibré · ~45 tok/s)", "gemma3:4b (balanced · ~45 tok/s)");
  if (name === "qwen3:8b") return t("qwen3:8b (précis · plus lent)", "qwen3:8b (accurate · slower)");
  return name;
}

function refreshSettings() {
  const {models = [], default_model: defaultModel = "", voices = [], remote: remoteEnabled, semantic_model: embedding} = state.settings;
  if (defaultModel === "qwen2.5:1.5b" && !localStorage.getItem(preference("migratedQwenFast"))) {
    localStorage.setItem(preference("migratedQwenFast"), "1");
    const saved = localStorage.getItem(preference("model"));
    if (saved === "llama3.2:3b" || saved === "gemma3:4b") {
      localStorage.setItem(preference("model"), "");
    }
  }
  const defaultLabel = defaultModel
    ? t("Modèle par défaut (" + defaultModel + " · rapide)", "Default model (" + defaultModel + " · fast)")
    : t("Modèle par défaut", "Default model");
  optionList(byId("model"), [["", defaultLabel], ...models.map(v => [v, modelOptionLabel(v)])],
    localStorage.getItem(preference("model")));
  const language = byId("language").value;
  optionList(byId("voice"), [["", t("Voix par défaut (rapide)", "Default voice (fast)")],
    ...voices.filter(v => v.language.toLowerCase().startsWith(language)).map(v => [v.name, voiceOptionLabel(v.name)])],
    localStorage.getItem(preference("voice:" + language)));
  const provider = byId("onlineProvider");
  optionList(provider, [
    ["", t("Désactivé (mode local)", "Disabled (local mode)")],
    ["groq", t("Groq · GPT-OSS 20B (gratuit · ultra-rapide)", "Groq · GPT-OSS 20B (free · ultra-fast)")],
    ["gemini", "Gemini Flash-Lite"],
    ["mistral", "Mistral Small"],
    ["deepseek","DeepSeek"], ["qwen","Qwen · DashScope"],
    ...(remoteEnabled ? [["ollama", t("Ollama distant", "Remote Ollama")]] : [])
  ], localStorage.getItem(preference("onlineProvider")) || "");
  byId("readingEngineRow").hidden = false;
  const defaultReading = state.settings.kokoro_tts ? "kokoro" : "local";
  const savedReading = localStorage.getItem(preference("readingEngine")) || defaultReading;
  byId("readingEngine").value = ["edge", "kokoro", "local", "gemini", "openai", "elevenlabs"].includes(savedReading) ? savedReading : defaultReading;
  if (byId("edgeTtsVoice") && state.settings.edge_voices?.length) {
    const langPrefix = byId("language")?.value === "en" ? "en-" : "fr-";
    const defaultEdge = state.settings.edge_voices.find(v => v.id.startsWith(langPrefix))?.id || state.settings.edge_voices[0].id;
    optionList(byId("edgeTtsVoice"), state.settings.edge_voices.map(v => [v.id, v.label]),
      localStorage.getItem(preference("edgeVoice")) || defaultEdge);
  }
  if (byId("kokoroTtsVoice") && state.settings.kokoro_voices?.length) {
    const defaultKokoro = byId("language")?.value === "en" ? "af_heart" : "ff_siwis";
    optionList(byId("kokoroTtsVoice"), state.settings.kokoro_voices.map(v => [v.id, v.label]),
      localStorage.getItem(preference("kokoroVoice")) || defaultKokoro);
  }
  if (byId("openaiTtsVoice") && state.settings.openai_voices?.length) {
    optionList(byId("openaiTtsVoice"), state.settings.openai_voices.map(v => [v.id, v.label]),
      localStorage.getItem(preference("openaiVoice")) || state.settings.openai_voices[0].id);
  }
  if (byId("elevenlabsTtsVoice") && state.settings.elevenlabs_voices?.length) {
    optionList(byId("elevenlabsTtsVoice"), state.settings.elevenlabs_voices.map(v => [v.id, v.label]),
      localStorage.getItem(preference("elevenlabsVoice")) || state.settings.elevenlabs_voices[0].id);
  }
  syncRemoteTtsBoxes();
  byId("rememberGeminiStudy").checked = applied("rememberGeminiStudy") === "yes";
  byId("rememberGeminiReading").checked = applied("rememberGeminiReading") === "yes";
  if (byId("externalVoiceConsent")) byId("externalVoiceConsent").checked = Boolean(state.settings.external_voice_consent?.granted);
  if (byId("rememberGroqStudy")) byId("rememberGroqStudy").checked = applied("rememberGroqStudy") === "yes";
  if (byId("rememberDeepseekStudy")) byId("rememberDeepseekStudy").checked = applied("rememberDeepseekStudy") === "yes";
  if (byId("allowWebFallback")) byId("allowWebFallback").checked = applied("webFallback") === "yes";
  updateOnlineConsent();
  syncAiModeUi();
  byId("indexDocument").hidden = !embedding;
  updateHudEngine();
}

function refreshLanguage() {
  document.documentElement.lang = byId("language").value;
  translate.forEach(([item, fr]) => { item.textContent = t(fr, item.dataset.en); });
  const learnInput = byId("msLearnQuery");
  if (learnInput) {
    learnInput.placeholder = t(
      "Rechercher un cours (Azure, AZ-900, IA, Copilot, Python, Sécurité…)",
      "Search a course (Azure, AZ-900, AI, Copilot, Python, Security…)"
    );
  }
  refreshSettings();
  syncConfiguredVoicePill({notify: false});
}

function updateOnlineConsent() {
  const provider = byId("onlineProvider").value;
  const ready = provider === "ollama" ? state.settings.remote : state.settings.online?.[provider];
  byId("geminiKeyForm").hidden = provider !== "gemini";
  byId("geminiKey").value = "";
  byId("geminiKeyStatus").textContent = provider === "gemini" && ready
    ? t("Clé configurée pour ce profil.", "Key configured for this profile.") : "";
  if (byId("groqKeyForm")) {
    byId("groqKeyForm").hidden = provider !== "groq";
    byId("groqKey").value = "";
    byId("groqKeyStatus").textContent = provider === "groq" && ready
      ? t("Clé Groq configurée pour ce profil.", "Groq key configured for this profile.") : "";
  }
  byId("remote").checked = false;
  byId("remoteRow").hidden = !ready || provider !== applied("onlineProvider");
  const status = byId("onlineStatus");
  status.hidden = !provider;
  status.textContent = provider === "gemini" && ready && applied("rememberGeminiStudy") === "yes"
    ? t("Autorisation Gemini mémorisée pour ce profil.", "Gemini permission remembered for this profile.")
    : provider === "deepseek" && ready && applied("rememberDeepseekStudy") === "yes"
    ? t("Autorisation DeepSeek mémorisée pour ce profil (sans fenêtre de confirmation, plafond de dépense maintenu).", "DeepSeek permission remembered for this profile (no confirmation popups, spending cap kept).")
    : provider === "groq" && ready && applied("rememberGroqStudy") === "yes"
    ? t("Autorisation Groq mémorisée pour ce profil (sans fenêtre de confirmation).", "Groq permission remembered for this profile (no confirmation popups).")
    : ready
    ? t("Chaque action en ligne demande ton accord. En cas de refus, Ollama répond localement.",
        "Each online action requires consent. If declined, Ollama replies locally.")
    : t("Clé API à configurer.", "Configure the API key.");
  syncAiModeUi();
}
byId("allowWebFallback")?.addEventListener("change", () => {
  localStorage.setItem(preference("webFallback"), byId("allowWebFallback").checked ? "yes" : "");
});
byId("rememberDeepseekStudy")?.addEventListener("change", () => {
  localStorage.setItem(preference("rememberDeepseekStudy"), byId("rememberDeepseekStudy").checked ? "yes" : "");
  updateOnlineConsent();
});
byId("rememberGroqStudy")?.addEventListener("change", () => {
  localStorage.setItem(preference("rememberGroqStudy"), byId("rememberGroqStudy").checked ? "yes" : "");
  updateOnlineConsent();
});
byId("onlineProvider").addEventListener("change", updateOnlineConsent);
byId("modeLocal").addEventListener("change", () => {
  if (!byId("modeLocal").checked) return;
  byId("onlineProvider").value = "";
  if (byId("readingEngine").value === "gemini") {
    byId("readingEngine").value = state.settings.kokoro_tts ? "kokoro" : "local";
    localStorage.setItem(preference("readingEngine"), byId("readingEngine").value);
  }
  localStorage.setItem(preference("onlineProvider"), "");
  if (byId("voiceEngine")) {
    byId("voiceEngine").value = "local";
    byId("liveConsentRow").hidden = true;
  }
  updateOnlineConsent();
  syncRemoteTtsBoxes();
  updateHudEngine();
  byId("applyStatus").textContent = t("Mode IA locale activé (IA en ligne désactivée).", "Local AI enabled (Online AI disabled).");
});
byId("modeOnline").addEventListener("change", () => {
  if (!byId("modeOnline").checked) return;
  if (!byId("onlineProvider").value) {
    byId("onlineProvider").value = state.settings.online?.mistral && !state.settings.online?.gemini ? "mistral" : "gemini";
  }
  updateOnlineConsent();
  byId("applyStatus").textContent = t("Mode IA en ligne sélectionné. Cliquez sur Appliquer pour enregistrer.",
    "Online AI selected. Click Apply to save.");
});
byId("model").addEventListener("change", () => {
  if (byId("onlineProvider").value) {
    byId("onlineProvider").value = "";
    byId("readingEngine").value = "local";
    updateOnlineConsent();
  }
});
function syncRemoteTtsBoxes() {
  const eng = byId("readingEngine")?.value || "local";
  const edgeBox = byId("edgeTtsBox");
  const kokoroBox = byId("kokoroTtsBox");
  const oaBox = byId("openaiTtsBox");
  const elBox = byId("elevenlabsTtsBox");
  if (edgeBox) {
    edgeBox.hidden = eng !== "edge";
    if (byId("edgeTtsStatus")) {
      byId("edgeTtsStatus").textContent = state.settings.edge_tts
        ? t("✓ 100 % gratuit, sans clé API et qualité studio (Vivienne, Rémy, Denise, Henri…).",
            "✓ 100% free, no API key required, studio neural voices.")
        : t("Module edge-tts indisponible — bascule sur voix locale.", "edge-tts unavailable — using local voice.");
    }
  }
  if (kokoroBox) {
    kokoroBox.hidden = eng !== "kokoro";
    if (byId("kokoroTtsStatus")) {
      byId("kokoroTtsStatus").textContent = state.settings.kokoro_tts
        ? t("✓ Kokoro-82M ONNX prêt en local : 100 % hors-ligne, zéro quota, zéro coupure (Siwis FR + voix EN).",
            "✓ Kokoro-82M ONNX ready locally: 100% offline, zero quota, zero interruptions.")
        : t("Modèle Kokoro absent dans .models/kokoro — bascule automatique sur voix locale.",
            "Kokoro model not installed in .models/kokoro — falling back to local voice.");
    }
  }
  if (oaBox) {
    oaBox.hidden = eng !== "openai";
    if (byId("openaiTtsStatus")) {
      byId("openaiTtsStatus").textContent = state.settings.openai_tts
        ? t("Clé OpenAI configurée (chiffrée DPAPI).", "OpenAI key configured (DPAPI encrypted).")
        : t("Collez votre clé OpenAI puis cliquez sur Appliquer.", "Paste your OpenAI key and click Apply.");
    }
  }
  if (elBox) {
    elBox.hidden = eng !== "elevenlabs";
    if (byId("elevenlabsTtsStatus")) {
      byId("elevenlabsTtsStatus").textContent = state.settings.elevenlabs_tts
        ? t("Clé ElevenLabs configurée (chiffrée DPAPI).", "ElevenLabs key configured (DPAPI encrypted).")
        : t("Collez votre clé ElevenLabs puis cliquez sur Appliquer.", "Paste your ElevenLabs key and click Apply.");
    }
  }
}
byId("readingEngine")?.addEventListener("change", syncRemoteTtsBoxes);

bind("applySettings", async () => {
  const provider = byId("modeLocal").checked ? "" : byId("onlineProvider").value;
  const rawReading = byId("readingEngine").value || "local";
  const reading = (rawReading === "edge" || rawReading === "kokoro")
    ? rawReading
    : (byId("modeLocal").checked ? "local" : (rawReading === "gemini" && !provider ? "local" : rawReading));
  const field = byId("geminiKey");
  const key = provider === "gemini" ? field.value.trim() : "";
  field.value = "";
  const groqField = byId("groqKey");
  const groqKey = provider === "groq" && groqField ? groqField.value.trim() : "";
  if (groqField) groqField.value = "";
  const openaiField = byId("openaiTtsKey");
  const openaiKey = openaiField ? openaiField.value.trim() : "";
  if (openaiField) openaiField.value = "";
  const elevenField = byId("elevenlabsTtsKey");
  const elevenKey = elevenField ? elevenField.value.trim() : "";
  if (elevenField) elevenField.value = "";
  byId("applyStatus").textContent = "";
  const externalVoiceConsent = Boolean(byId("externalVoiceConsent")?.checked);
  if (key) {
    await api("/settings/gemini-key", {data: {key}});
    state.settings.online.gemini = true;
    state.settings.gemini_read_aloud = true;
  }
  if (groqKey) {
    await api("/settings/groq-key", {data: {key: groqKey}});
    state.settings.online.groq = true;
  }
  if (openaiKey) {
    await api("/settings/openai-key", {data: {key: openaiKey}});
    state.settings.openai_tts = true;
  }
  if (elevenKey) {
    await api("/settings/elevenlabs-key", {data: {key: elevenKey}});
    state.settings.elevenlabs_tts = true;
  }
  for (const [name, value] of [
    ["model", byId("model").value],
    ["voice:" + byId("language").value, byId("voice").value],
    ["onlineProvider", provider],
    ["readingEngine", reading],
    ["edgeVoice", byId("edgeTtsVoice")?.value || "fr-FR-VivienneMultilingualNeural"],
    ["kokoroVoice", byId("kokoroTtsVoice")?.value || "ff_siwis"],
    ["openaiVoice", byId("openaiTtsVoice")?.value || "coral"],
    ["elevenlabsVoice", byId("elevenlabsTtsVoice")?.value || ""],
    ["rememberGeminiStudy", byId("rememberGeminiStudy").checked ? "yes" : ""],
    ["rememberGeminiReading", byId("rememberGeminiReading").checked ? "yes" : ""],
    ["rememberGroqStudy", byId("rememberGroqStudy")?.checked ? "yes" : ""],
    ["rememberDeepseekStudy", byId("rememberDeepseekStudy")?.checked ? "yes" : ""]
  ]) localStorage.setItem(preference(name), value);
  state.settings.external_voice_consent = await api("/settings/voice-consent", {
    data: {consent: externalVoiceConsent, providers: ["edge", "gemini", "openai", "elevenlabs"]}
  });
  refreshSettings();
  syncConfiguredVoicePill({notify: true});
  if (avatarStyle === "auto" || avatarStyle === "cartoon" || avatarStyle === "anime") applyAvatarStyle(avatarStyle);
  byId("applyStatus").textContent = key
    ? t("Paramètres appliqués. Clé Gemini enregistrée.", "Settings applied. Gemini key saved.")
    : openaiKey
    ? t("Paramètres appliqués. Clé OpenAI TTS enregistrée.", "Settings applied. OpenAI TTS key saved.")
    : elevenKey
    ? t("Paramètres appliqués. Clé ElevenLabs enregistrée.", "Settings applied. ElevenLabs key saved.")
    : groqKey
    ? t("Paramètres appliqués. Clé Groq enregistrée.", "Settings applied. Groq key saved.")
    : t("Paramètres appliqués.", "Settings applied.");
});
byId("geminiKey").addEventListener("keydown", event => {
  if (event.key === "Enter") {
    event.preventDefault();
    byId("applySettings").click();
  }
});
byId("groqKey")?.addEventListener("keydown", event => {
  if (event.key === "Enter") {
    event.preventDefault();
    byId("applySettings").click();
  }
});

function readingOptions() {
  const onlineMode = Boolean(applied("onlineProvider"));
  const chosen = applied("readingEngine") || (state.settings.kokoro_tts ? "kokoro" : "local");
  if (chosen === "kokoro" && state.settings.kokoro_tts) {
    const defK = byId("language")?.value === "en" ? "af_heart" : "ff_siwis";
    return {engine: "kokoro", sendRemote: false, localOnly: false, remoteVoice: applied("kokoroVoice") || defK};
  }
  if (chosen === "edge" && state.settings.edge_tts) {
    const langPrefix = byId("language")?.value === "en" ? "en-US-EmmaMultilingualNeural" : "fr-FR-VivienneMultilingualNeural";
    return {engine: "edge", sendRemote: false, localOnly: false, remoteVoice: applied("edgeVoice") || langPrefix};
  }
  if (chosen === "gemini" && onlineMode && state.settings.gemini_read_aloud) {
    const allowed = applied("rememberGeminiReading") === "yes"
      || window.confirm(t("Envoyer le texte à lire à Google pour cette lecture ?",
                         "Send the text to Google for this playback?"));
    // A denied remote consent must never be bypassed by an external Edge fallback.
    return {engine: allowed ? "gemini" : "local", sendRemote: Boolean(allowed), localOnly: !allowed};
  }
  if (chosen === "openai" && state.settings.openai_tts) {
    const allowed = applied("rememberGeminiReading") === "yes"
      || window.confirm(t("Envoyer le texte à lire à OpenAI pour cette lecture ?",
                         "Send the text to OpenAI for this playback?"));
    return {engine: allowed ? "openai" : "local", sendRemote: Boolean(allowed), localOnly: !allowed,
      remoteVoice: applied("openaiVoice") || "coral"};
  }
  if (chosen === "elevenlabs" && state.settings.elevenlabs_tts) {
    const allowed = applied("rememberGeminiReading") === "yes"
      || window.confirm(t("Envoyer le texte à lire à ElevenLabs pour cette lecture ?",
                         "Send the text to ElevenLabs for this playback?"));
    return {engine: allowed ? "elevenlabs" : "local", sendRemote: Boolean(allowed), localOnly: !allowed,
      remoteVoice: applied("elevenlabsVoice") || ""};
  }
  // Explicit user choice of "local" in settings is strictly local-only; the untouched
  // default still allows the free Edge fallback when no local voice is installed.
  return {engine: "local", sendRemote: false, localOnly: applied("readingEngine") === "local"};
}

let voiceToastTimer = 0;
let lastNotifiedVoiceKey = "";

function clientLog(category, message, level = "info") {
  try {
    void fetch("/diagnostics/client-log", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({category: String(category || "CLIENT").slice(0, 40), message: String(message || "").slice(0, 500), level}),
    }).catch(() => {});
  } catch {}
}

window.addEventListener("error", event => {
  if (event?.message) clientLog("JS_ERROR", `${event.message} (${event.filename || ""}:${event.lineno || 0})`, "error");
});
window.addEventListener("unhandledrejection", event => {
  const msg = event?.reason?.message || String(event?.reason || "unhandledrejection");
  clientLog("JS_PROMISE", msg, "error");
});

function formatVoiceLabel(engine, voice) {
  if (engine === "gemini") {
    const clean = (voice || "").trim();
    return clean ? clean.slice(0, 26) : "Gemini";
  }
  const clean = (voice || "").trim();
  if (!clean) return t("Voix locale", "Local voice");
  return clean.replace(/^Microsoft\s+/i, "").replace(/\s+Desktop.*$/i, "").slice(0, 26);
}

const remoteTtsCooldownUntil = Object.create(null);

function showVoiceNotification({engine = "local", voice = "", fallback = false, fallbackReason = "", requestedEngine = "", speaking = false, forceToast = false} = {}) {
  const pill = byId("activeVoicePill");
  const pillText = byId("activeVoiceText");
  const toast = byId("voiceNoticeToast");
  const label = formatVoiceLabel(engine, voice);
  const isRemoteEngine = engine === "edge" || engine === "gemini" || engine === "openai" || engine === "elevenlabs";
  const isKokoro = engine === "kokoro";
  const isGemini = (isRemoteEngine || isKokoro) && !fallback;
  const reqLabel = requestedEngine === "gemini" ? "Gemini"
    : requestedEngine === "openai" ? "OpenAI"
    : requestedEngine === "elevenlabs" ? "ElevenLabs"
    : t("distante", "remote");

  if (pill && pillText) {
    pill.classList.toggle("is-gemini", isGemini || (fallback && (engine === "edge" || isKokoro)));
    pill.classList.toggle("is-fallback", Boolean(fallback && engine !== "edge" && !isKokoro));
    pill.classList.toggle("is-speaking", Boolean(speaking));
    pillText.textContent = fallback
      ? t("🎙️ " + label + " (auto)", "🎙️ " + label + " (auto)")
      : t("Voix · " + label, "Voice · " + label);
    pill.title = fallback
      ? t("Voix " + reqLabel + " saturée — lecture automatique avec " + label + (fallbackReason ? " (" + fallbackReason + ")" : ""),
          reqLabel + " voice busy — automatically using " + label)
      : isKokoro
      ? t("Voix active : " + label + " (neurale hors-ligne · zéro quota)", "Active voice: " + label + " (offline neural · zero quota)")
      : isRemoteEngine
      ? t("Voix active : " + label + " (lecture en ligne)", "Active voice: " + label + " (online)")
      : t("Voix active : " + label + " (voix locale)", "Active voice: " + label + " (local)");
  }

  // Owner 23 Dec 2026: when a male voice was chosen and the local fallback can only speak with a
  // woman's voice, say so instead of switching silently.
  const genderGap = engine !== "edge" && !isRemoteEngine && preferredVoiceGender() === "male"
    && !MALE_VOICE_NAME.test(String(voice || label));
  if (pill && pillText && genderGap) {
    pillText.textContent += t(" · pas de voix d'homme hors ligne", " · no offline male voice");
    pill.title = t("La voix d'homme en ligne ne répond pas, et aucune voix d'homme hors ligne n'est installée : la voix de secours est une voix de femme.",
      "The online male voice is not answering and no offline male voice is installed, so the backup voice is a woman's voice.");
  }
  const key = `${engine}|${label}|${fallback ? "fb:" + requestedEngine : "ok"}|${genderGap ? "gap" : ""}`;
  if (toast && (forceToast || key !== lastNotifiedVoiceKey)) {
    lastNotifiedVoiceKey = key;
    toast.classList.toggle("is-gemini", isGemini || (fallback && (engine === "edge" || isKokoro)));
    toast.classList.toggle("is-fallback", Boolean(fallback && engine !== "edge" && !isKokoro));
    toast.textContent = fallback
      ? t("ℹ️ Voix " + reqLabel + " saturée (quota) — lecture fluide avec " + label,
          "ℹ️ " + reqLabel + " voice busy (quota) — smoothly using " + label)
      : isKokoro
      ? t("🎙️ Voix active : " + label + " (100 % hors-ligne)", "🎙️ Active voice: " + label + " (100% offline)")
      : isRemoteEngine
      ? t("🎙️ Voix active : " + label + " (en ligne)", "🎙️ Active voice: " + label + " (online)")
      : t("🎙️ Voix active : " + label + " (locale)", "🎙️ Active voice: " + label + " (local)");
    toast.hidden = false;
    clearTimeout(voiceToastTimer);
    voiceToastTimer = setTimeout(() => { toast.hidden = true; }, fallback ? 4800 : 3500);
  }
}

function syncConfiguredVoicePill({notify = false} = {}) {
  const lang = byId("language")?.value || "fr";
  const onlineMode = Boolean(applied("onlineProvider"));
  const chosen = applied("readingEngine") || (state.settings.kokoro_tts ? "kokoro" : "local");
  let engine = "local";
  let voice = selectedVoice(lang);
  if (chosen === "kokoro" && state.settings.kokoro_tts) {
    engine = "kokoro";
    const vid = applied("kokoroVoice") || (lang === "en" ? "af_heart" : "ff_siwis");
    const found = state.settings.kokoro_voices?.find(v => v.id === vid);
    voice = found ? found.label.split("(")[0].trim() : "Kokoro · Siwis";
  } else if (chosen === "edge" && state.settings.edge_tts) {
    engine = "edge";
    const vid = applied("edgeVoice") || (lang === "en" ? "en-US-EmmaMultilingualNeural" : "fr-FR-VivienneMultilingualNeural");
    const found = state.settings.edge_voices?.find(v => v.id === vid);
    voice = found ? found.label.split("(")[0].trim() : "Edge · Vivienne";
  } else if (chosen === "gemini" && onlineMode && state.settings.gemini_read_aloud) {
    engine = "gemini";
    voice = "Gemini";
  } else if (chosen === "openai" && state.settings.openai_tts) {
    engine = "openai";
    voice = "OpenAI · " + (applied("openaiVoice") || "coral");
  } else if (chosen === "elevenlabs" && state.settings.elevenlabs_tts) {
    engine = "elevenlabs";
    voice = "ElevenLabs";
  }
  showVoiceNotification({engine, voice, speaking: false, forceToast: notify});
}

async function fetchSpeechBlob({text, language, voice, rate, engine, sendRemote, localOnly = false, signal, voiceSession = ""}) {
  // During 10-minute cooldown after a 429/503 from Gemini/OpenAI/ElevenLabs,
  // route directly to free Microsoft Edge Neural TTS (zero 503 spam & zero repeated toasts).
  if (engine !== "local" && engine !== "edge" && remoteTtsCooldownUntil[engine] > Date.now()
      && state.settings?.edge_tts?.available !== false) {
    try {
      const edgeVoice = applied("edgeVoice") || byId("edgeTtsVoice")?.value
        || (language === "en" ? "en-US-EmmaMultilingualNeural" : "fr-FR-VivienneMultilingualNeural");
      const res = await api("/speech", {
        data: {...(voiceSession ? {voice_session: String(voiceSession).slice(0, 80)} : {}), ...(preferredVoiceGender() ? {voice_gender: preferredVoiceGender()} : {}), text, language, voice: edgeVoice, rate, engine: "edge"},
        sendRemote: false,
        output: "speech",
        signal,
      });
      return {
        ...res,
        speechEngine: res.speechEngine || "edge",
        speechVoice: res.speechVoice || edgeVoice,
        fallback: true,
        requestedEngine: engine,
        fallbackReason: t("Quota " + engine + " (pause auto 10 min)", engine + " quota (10-min auto pause)"),
      };
    } catch (edgeErr) {
      if (signal?.aborted) throw edgeErr;
    }
  }
  try {
    const res = await api("/speech", {data: {...(voiceSession ? {voice_session: String(voiceSession).slice(0, 80)} : {}), ...(preferredVoiceGender() ? {voice_gender: preferredVoiceGender()} : {}), text, language, voice, rate, engine, local_only: Boolean(localOnly)}, sendRemote, output: "speech", signal});
    return {
      ...res,
      speechEngine: res.speechEngine || engine,
      speechVoice: res.speechVoice || (engine === "local" ? voice : engine),
      fallback: false,
      requestedEngine: engine,
      fallbackReason: "",
    };
  } catch (error) {
    if (engine !== "local" && !signal?.aborted) {
      if (engine !== "edge") {
        remoteTtsCooldownUntil[engine] = Date.now() + 10 * 60 * 1000;
      }
      // If Gemini / OpenAI / ElevenLabs TTS fails (e.g. 503/429), try free Microsoft Edge Neural TTS first
      // (fast studio voice with millisecond WordBoundary sync) before falling back to local Piper/Windows.
      if (engine !== "edge" && state.settings?.edge_tts?.available !== false) {
        try {
          const edgeVoice = applied("edgeVoice") || byId("edgeTtsVoice")?.value
            || (language === "en" ? "en-US-EmmaMultilingualNeural" : "fr-FR-VivienneMultilingualNeural");
          clientLog("SPEECH_FALLBACK", `requested=${engine} -> edge (${error.message || "error"})`, "warn");
          const res = await api("/speech", {
            data: {...(voiceSession ? {voice_session: String(voiceSession).slice(0, 80)} : {}), ...(preferredVoiceGender() ? {voice_gender: preferredVoiceGender()} : {}), text, language, voice: edgeVoice, rate, engine: "edge"},
            sendRemote: false,
            output: "speech",
            signal,
          });
          return {
            ...res,
            speechEngine: res.speechEngine || "edge",
            speechVoice: res.speechVoice || edgeVoice,
            fallback: true,
            requestedEngine: engine,
            fallbackReason: error.message || "",
          };
        } catch (edgeErr) {
          if (signal?.aborted) throw edgeErr;
        }
      }
      if (engine !== "kokoro" && state.settings?.kokoro_tts) {
        try {
          const kVoice = applied("kokoroVoice") || (language === "en" ? "af_heart" : "ff_siwis");
          clientLog("SPEECH_FALLBACK", `requested=${engine} -> kokoro (${error.message || "error"})`, "warn");
          const res = await api("/speech", {
            data: {...(voiceSession ? {voice_session: String(voiceSession).slice(0, 80)} : {}), ...(preferredVoiceGender() ? {voice_gender: preferredVoiceGender()} : {}), text, language, voice: kVoice, rate, engine: "kokoro"},
            sendRemote: false,
            output: "speech",
            signal,
          });
          return {
            ...res,
            speechEngine: res.speechEngine || "kokoro",
            speechVoice: res.speechVoice || kVoice,
            fallback: true,
            requestedEngine: engine,
            fallbackReason: error.message || "",
          };
        } catch (kErr) {
          if (signal?.aborted) throw kErr;
        }
      }
      clientLog("SPEECH_FALLBACK", `requested=${engine} -> local (${error.message || "error"})`, "warn");
      // A chosen man's or woman's voice lets the server pick an installed local voice of that gender.
      const localVoice = preferredVoiceGender() ? "" : selectedVoice(language);
      const res = await api("/speech", {data: {...(voiceSession ? {voice_session: String(voiceSession).slice(0, 80)} : {}), ...(preferredVoiceGender() ? {voice_gender: preferredVoiceGender()} : {}), text, language, voice: localVoice, rate, engine: "local", local_only: true}, sendRemote: false, output: "speech", signal});
      return {
        ...res,
        speechEngine: res.speechEngine || "local",
        speechVoice: res.speechVoice || localVoice,
        fallback: true,
        requestedEngine: engine,
        fallbackReason: error.message || "",
      };
    }
    throw error;
  }
}

let cachedSessionState = null;
let sessionSaveTimer = 0;

function readLocalSessionState() {
  try {
    const raw = localStorage.getItem(preference("lastSessionState"));
    const parsed = raw ? JSON.parse(raw) : null;
    if (parsed && typeof parsed === "object") {
      return {
        last_doc: String(parsed.last_doc || ""),
        last_panel: String(parsed.last_panel || ""),
        per_doc: parsed.per_doc && typeof parsed.per_doc === "object" ? parsed.per_doc : {},
        updated: String(parsed.updated || ""),
      };
    }
  } catch {}
  return {last_doc: "", last_panel: "", per_doc: {}, updated: ""};
}

function writeLocalSessionState(next) {
  try {
    localStorage.setItem(preference("lastSessionState"), JSON.stringify(next));
  } catch {}
}

function mergeSessionStates(serverState, localState) {
  const s = serverState && typeof serverState === "object" ? serverState : {};
  const l = localState && typeof localState === "object" ? localState : {};
  const sUpd = String(s.updated || "");
  const lUpd = String(l.updated || "");
  const mergedPerDoc = {...(s.per_doc || {})};
  for (const [docId, entry] of Object.entries(l.per_doc || {})) {
    const prev = mergedPerDoc[docId];
    if (!prev || String(entry?.updated || "") > String(prev.updated || "")) {
      mergedPerDoc[docId] = entry;
    }
  }
  const preferLocal = l.last_doc && (!s.last_doc || lUpd > sUpd);
  return {
    last_doc: preferLocal ? String(l.last_doc) : String(s.last_doc || l.last_doc || ""),
    last_panel: preferLocal ? String(l.last_panel || s.last_panel || "") : String(s.last_panel || l.last_panel || ""),
    per_doc: mergedPerDoc,
    updated: preferLocal ? lUpd : (sUpd || lUpd),
  };
}

async function ensureSessionStateLoaded(forceRefresh = false) {
  if (cachedSessionState && !forceRefresh) return cachedSessionState;
  const local = readLocalSessionState();
  let server = null;
  try {
    server = await api("/settings/session-state");
  } catch {}
  cachedSessionState = mergeSessionStates(server, local);
  writeLocalSessionState(cachedSessionState);
  return cachedSessionState;
}

function getSavedDocState(docId) {
  if (!docId) return {};
  const base = cachedSessionState || readLocalSessionState();
  return (base.per_doc && base.per_doc[docId]) || {};
}

function persistSessionState(patch = {}, {immediate = false} = {}) {
  const now = new Date().toISOString();
  const base = cachedSessionState || readLocalSessionState();
  const next = {
    last_doc: patch.last_doc !== undefined ? String(patch.last_doc || "") : String(base.last_doc || ""),
    last_panel: patch.last_panel !== undefined ? String(patch.last_panel || "") : String(base.last_panel || ""),
    per_doc: {...(base.per_doc || {})},
    updated: now,
  };
  if (patch.doc_id) {
    const prev = next.per_doc[patch.doc_id] || {};
    next.per_doc[patch.doc_id] = {
      ...prev,
      ...(patch.page != null ? {page: Math.max(1, Math.trunc(Number(patch.page) || 1))} : {}),
      ...(patch.chapter_index != null ? {chapter_index: Math.trunc(Number(patch.chapter_index))} : {}),
      ...(patch.session_id !== undefined ? {session_id: String(patch.session_id || "")} : {}),
      ...(patch.board_topic !== undefined ? {board_topic: String(patch.board_topic || "")} : {}),
      updated: now,
    };
  }
  cachedSessionState = next;
  writeLocalSessionState(next);

  const payload = {
    ...(patch.last_doc !== undefined ? {last_doc: next.last_doc} : {}),
    ...(patch.last_panel !== undefined ? {last_panel: next.last_panel} : {}),
    ...(patch.doc_id ? {
      doc_id: patch.doc_id,
      ...(patch.page != null ? {page: next.per_doc[patch.doc_id].page} : {}),
      ...(patch.chapter_index != null ? {chapter_index: next.per_doc[patch.doc_id].chapter_index} : {}),
      ...(next.per_doc[patch.doc_id].session_id !== undefined ? {session_id: next.per_doc[patch.doc_id].session_id} : {}),
      ...(patch.board_topic !== undefined ? {board_topic: next.per_doc[patch.doc_id].board_topic} : {}),
    } : {}),
  };
  const sendNow = () => {
    void api("/settings/session-state", {data: payload}).catch(() => {});
  };
  clearTimeout(sessionSaveTimer);
  if (immediate) sendNow();
  else sessionSaveTimer = setTimeout(sendNow, 250);
}

async function loadLibrary(preferred = state.doc) {
  const [{documents}, savedSession] = await Promise.all([
    api("/documents"),
    ensureSessionStateLoaded(!preferred),
  ]);
  byId("libraryCount").textContent = documents.length;
  const docIds = new Set(documents.map(doc => doc.id));
  const savedDocId = savedSession?.last_doc && docIds.has(savedSession.last_doc) ? savedSession.last_doc : "";
  const chosenDocId = (preferred && docIds.has(preferred))
    ? preferred
    : (savedDocId || documents[0]?.id || "");
  optionList(byId("documents"), [["", t("Choisir un support", "Select a source")],
    ...documents.map(doc => [doc.id, doc.name])], chosenDocId);
  const udemyAppend = byId("udemyAppendDoc");
  if (udemyAppend) {
    optionList(udemyAppend, [["", t("Créer un nouveau cours Udemy", "Create a new Udemy course")],
      ...documents.map(doc => [doc.id, doc.name])], udemyAppend.value);
  }
  await loadDocument();
}

let preview = null;
let pageUrl;
let pageRequest;

function readerLayout(open) {
  byId("reader").hidden = !open;
  byId("toggleReader").setAttribute("aria-pressed", String(open));
  document.querySelector("main").classList.toggle("reading-layout", open);
}

let readerHighlightState = {page: 0, text: "", caption: "", speaking: false, clips: [], activeClip: 0, activeSectionIdx: -1, timing: null};
let karaokeState = {words: [], marks: [], wordTimes: null, exact: false, duration: 0, renderedKey: "", lastWordIdx: -1};
let karaokeRaf = 0;

function spokenWordWeight(tok) {
  const clean = String(tok || "").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "");
  if (!clean) return 0.6;
  const parts = clean.split(/[-/’']/).filter(Boolean);
  if (parts.length > 1 && !/^\d+([.,/-]\d+)*$/.test(clean)) {
    return parts.reduce((sum, part) => sum + spokenWordWeight(part), 0);
  }
  // Numbers spoken aloud take more syllables than raw digit count (e.g. "365" -> ~4 syllables)
  if (/^\d+([.,/-]\d+)*$/.test(clean)) {
    const digits = clean.replace(/\D/g, "").length;
    return Math.max(1.2, digits * 1.15);
  }
  // Acronyms spelled letter-by-letter (API, HTTP, DNS, MDM, SQL, Entra ID, etc.)
  if (/^[A-Z]{2,6}\d*$/.test(clean)) {
    const letters = (clean.match(/[A-Z]/g) || []).length;
    const nums = (clean.match(/\d/g) || []).length;
    return Math.max(1.8, letters * 1.15 + nums * 1.1);
  }
  const lower = clean.toLowerCase();
  const vowelGroups = lower.match(/[aeiouyàâäéèêëîïôöùûüœæ]+/g) || [];
  let syllables = vowelGroups.length || 1;
  // Silent French final -e / -es / -ent when word has multiple vowel nuclei
  if (syllables > 1 && /(?:e|es|ent)$/.test(lower) && !/[éèêë]s?$/.test(lower)) {
    syllables -= 0.75;
  }
  const extraConsonants = Math.max(0, lower.length - syllables * 2.4) * 0.08;
  return Math.max(0.85, syllables + 0.35 + extraConsonants);
}

async function analyzeSpeechTiming(blob, clipText) {
  if (!blob || !clipText) return null;
  try {
    const buf = await blob.arrayBuffer();
    if (buf.byteLength < 44) return null;
    const view = new DataView(buf);
    let pcm = null;
    let sampleRate = 0;

    // Fast path: 16-bit PCM WAV (Piper, Windows SAPI/WinRT, Gemini WAV)
    const riff = String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3));
    const wave = String.fromCharCode(view.getUint8(8), view.getUint8(9), view.getUint8(10), view.getUint8(11));
    if (riff === "RIFF" && wave === "WAVE") {
      let offset = 12;
      let channels = 1;
      let bitsPerSample = 16;
      let audioFormat = 1;
      let dataOffset = -1;
      let dataSize = 0;
      while (offset + 8 <= buf.byteLength) {
        const id = String.fromCharCode(
          view.getUint8(offset), view.getUint8(offset + 1),
          view.getUint8(offset + 2), view.getUint8(offset + 3)
        );
        const size = view.getUint32(offset + 4, true);
        if (id === "fmt " && offset + 24 <= buf.byteLength) {
          audioFormat = view.getUint16(offset + 8, true);
          channels = Math.max(1, view.getUint16(offset + 10, true));
          sampleRate = view.getUint32(offset + 12, true);
          bitsPerSample = view.getUint16(offset + 22, true);
        } else if (id === "data") {
          dataOffset = offset + 8;
          dataSize = Math.min(size, buf.byteLength - dataOffset);
          break;
        }
        offset += 8 + size + (size % 2);
      }
      if (audioFormat === 1 && bitsPerSample === 16 && sampleRate > 0 && dataOffset > 0 && dataSize >= 4) {
        const totalSamples = Math.floor(dataSize / (2 * channels));
        const frameLen = Math.max(1, Math.round(sampleRate * 0.02)); // 20 ms frames
        const numFrames = Math.ceil(totalSamples / frameLen);
        const rms = new Float32Array(numFrames);
        let peak = 0;
        for (let f = 0; f < numFrames; f++) {
          const s0 = f * frameLen;
          const s1 = Math.min(totalSamples, s0 + frameLen);
          let sumSq = 0;
          let count = 0;
          for (let s = s0; s < s1; s++) {
            const bytePos = dataOffset + s * channels * 2;
            if (bytePos + 1 >= buf.byteLength) break;
            const sample = view.getInt16(bytePos, true) / 32768;
            sumSq += sample * sample;
            count++;
          }
          const val = count ? Math.sqrt(sumSq / count) : 0;
          rms[f] = val;
          if (val > peak) peak = val;
        }
        return buildSpeechProfile(rms, peak, 0.02, totalSamples / sampleRate);
      }
    }

    // Fallback for compressed audio (MP3/OGG): decode via Web Audio
    if (typeof AudioContext !== "undefined") {
      const ctx = new AudioContext();
      try {
        const decoded = await ctx.decodeAudioData(buf.slice(0));
        pcm = decoded.getChannelData(0);
        sampleRate = decoded.sampleRate;
      } finally {
        void ctx.close().catch(() => {});
      }
      if (pcm && sampleRate > 0) {
        const frameLen = Math.max(1, Math.round(sampleRate * 0.02));
        const numFrames = Math.ceil(pcm.length / frameLen);
        const rms = new Float32Array(numFrames);
        let peak = 0;
        for (let f = 0; f < numFrames; f++) {
          const s0 = f * frameLen;
          const s1 = Math.min(pcm.length, s0 + frameLen);
          let sumSq = 0;
          for (let s = s0; s < s1; s++) sumSq += pcm[s] * pcm[s];
          const val = s1 > s0 ? Math.sqrt(sumSq / (s1 - s0)) : 0;
          rms[f] = val;
          if (val > peak) peak = val;
        }
        return buildSpeechProfile(rms, peak, 0.02, pcm.length / sampleRate);
      }
    }
  } catch {
    return null;
  }
  return null;
}

function buildSpeechProfile(rms, peak, frameSec, duration) {
  const n = rms.length;
  if (!n || duration <= 0.05 || peak <= 0.001) return null;
  const threshold = Math.max(peak * 0.055, 0.004);
  const voiced = new Uint8Array(n);
  for (let i = 0; i < n; i++) voiced[i] = rms[i] >= threshold ? 1 : 0;
  // Close tiny 1-2 frame plosive dips (<= 40 ms) inside words
  for (let i = 1; i < n - 1; i++) {
    if (!voiced[i] && voiced[i - 1] && voiced[i + 1]) voiced[i] = 1;
  }
  let firstVoiced = 0;
  while (firstVoiced < n && !voiced[firstVoiced]) firstVoiced++;
  let lastVoiced = n - 1;
  while (lastVoiced > firstVoiced && !voiced[lastVoiced]) lastVoiced--;
  if (firstVoiced >= lastVoiced) {
    return {speechStart: 0, speechEnd: duration, duration, frameSec, gaps: [], cumVoiced: null};
  }

  // Detect real internal silence pauses >= 180 ms (9 frames)
  const gaps = [];
  let runStart = -1;
  for (let i = firstVoiced; i <= lastVoiced; i++) {
    if (!voiced[i]) {
      if (runStart < 0) runStart = i;
    } else if (runStart >= 0) {
      const len = i - runStart;
      if (len >= 9) {
        gaps.push({
          startFrame: runStart,
          endFrame: i,
          start: runStart * frameSec,
          end: i * frameSec,
          mid: ((runStart + i) * 0.5) * frameSec,
          dur: len * frameSec,
        });
      }
      runStart = -1;
    }
  }

  // Cumulative voiced activity curve (0 during silence, 1 during active speech)
  const cumVoiced = new Float32Array(n + 1);
  for (let i = 0; i < n; i++) {
    cumVoiced[i + 1] = cumVoiced[i] + (i >= firstVoiced && i <= lastVoiced && voiced[i] ? 1.0 : 0.0);
  }

  return {
    speechStart: firstVoiced * frameSec,
    speechEnd: Math.min(duration, (lastVoiced + 1) * frameSec),
    firstFrame: firstVoiced,
    lastFrame: lastVoiced,
    duration,
    frameSec,
    gaps,
    cumVoiced,
  };
}

function buildAudioWordTimings(wordTokens, profile) {
  if (!wordTokens.length || !profile) return null;
  const weights = wordTokens.map(tok => spokenWordWeight(tok));
  const totalWeight = weights.reduce((a, b) => a + b, 0) || 1;
  const cum = profile.cumVoiced;
  const fSec = profile.frameSec || 0.02;
  const f0 = profile.firstFrame ?? Math.floor(profile.speechStart / fSec);
  const f1 = profile.lastFrame ?? Math.max(f0, Math.ceil(profile.speechEnd / fSec) - 1);
  const v0 = cum ? cum[f0] : 0;
  const vTotal = cum ? (cum[f1 + 1] - v0) : 0;
  const duration = profile.duration || profile.speechEnd;

  const bisectRight = target => {
    let lo = f0, hi = f1 + 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (cum[mid] <= target) lo = mid + 1;
      else hi = mid;
    }
    return Math.max(f0, lo - 1);
  };
  const bisectLeft = target => {
    let lo = f0, hi = f1 + 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (cum[mid] < target) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  };

  const wordTimes = new Array(wordTokens.length);
  let acc = 0;
  for (let i = 0; i < wordTokens.length; i++) {
    const startTarget = v0 + (acc / totalWeight) * vTotal;
    acc += weights[i];
    const endTarget = v0 + (acc / totalWeight) * vTotal;
    if (!cum || vTotal <= 0.5) {
      const s = profile.speechStart + ((acc - weights[i]) / totalWeight) * Math.max(0.05, profile.speechEnd - profile.speechStart);
      const e = profile.speechStart + (acc / totalWeight) * Math.max(0.05, profile.speechEnd - profile.speechStart);
      wordTimes[i] = {start: s, end: Math.max(s + 0.03, e)};
    } else {
      const fStart = i === 0 ? f0 : bisectRight(startTarget);
      const fEnd = Math.max(fStart + 1, bisectLeft(endTarget));
      const s = Math.min(duration, fStart * fSec);
      const e = Math.min(duration, Math.max(s + 0.03, fEnd * fSec));
      wordTimes[i] = {start: s, end: e};
    }
  }
  return wordTimes;
}

function foldHighlightTokens(text) {
  const stop = new Set(["avec", "dans", "pour", "quel", "quelle", "comment", "cette", "comme", "plus", "sont", "mais", "nous", "vous", "leur", "etre", "faire", "page", "cours", "section", "exemple", "donc", "alors", "ainsi", "tout", "tous", "tres", "bien", "that", "this", "with", "from", "have", "your"]);
  return (String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().match(/[a-z0-9]{4,}/g) || [])
    .filter(tok => !stop.has(tok));
}

function splitSentences(text) {
  const raw = String(text || "");
  if (!raw.trim()) return [];
  try {
    const seg = new Intl.Segmenter(byId("language")?.value || "fr", {granularity: "sentence"});
    return [...seg.segment(raw)].map(item => item.segment).filter(Boolean);
  } catch {
    return raw.match(/[^.!?]+[.!?]*\s*/g) || [raw];
  }
}

let readerSelectionPopEl = null;

function ensureReaderSelectionPop() {
  if (readerSelectionPopEl && document.body.contains(readerSelectionPopEl)) return readerSelectionPopEl;
  const pop = node("div", undefined, "reader-selection-pop");
  pop.id = "readerSelectionPop";
  pop.hidden = true;
  pop.setAttribute("role", "toolbar");
  pop.setAttribute("aria-label", t("Actions sur le passage sélectionné", "Actions for selected passage"));

  const askBtn = button(t("💬 Demander au professeur", "💬 Ask the professor"), event => {
    event.preventDefault();
    event.stopPropagation();
    const excerpt = pop.dataset.excerpt || "";
    hideReaderSelectionPop();
    if (excerpt) void explainSelectedPassage(excerpt, {exampleOnly: false});
  });
  askBtn.className = "para-ask-btn primary";
  askBtn.addEventListener("mousedown", event => { event.preventDefault(); event.stopPropagation(); });

  const exBtn = button(t("💡 Exemple", "💡 Example"), event => {
    event.preventDefault();
    event.stopPropagation();
    const excerpt = pop.dataset.excerpt || "";
    hideReaderSelectionPop();
    if (excerpt) void explainSelectedPassage(excerpt, {exampleOnly: true});
  });
  exBtn.className = "para-ask-btn";
  exBtn.addEventListener("mousedown", event => { event.preventDefault(); event.stopPropagation(); });

  const noteBtn = button(t("⭐ Noter", "⭐ Save note"), event => {
    event.preventDefault();
    event.stopPropagation();
    const excerpt = pop.dataset.excerpt || "";
    hideReaderSelectionPop();
    if (excerpt) void savePassageToNotes(excerpt);
  });
  noteBtn.className = "para-ask-btn note-star";
  noteBtn.title = t("Surligner et sauvegarder ce passage dans vos Notes", "Highlight and save this passage to your Notes");
  noteBtn.addEventListener("mousedown", event => { event.preventDefault(); event.stopPropagation(); });

  pop.append(askBtn, exBtn, noteBtn);
  document.body.append(pop);
  readerSelectionPopEl = pop;
  return pop;
}

function normalizeHighlightKey(text) {
  return String(text || "").replace(/\s+/g, " ").trim().toLowerCase().slice(0, 120);
}

function highlightsStorageKey(docId = state.doc) {
  return "studyHighlights:" + (docId || "default");
}

function loadSavedHighlights(docId = state.doc) {
  try {
    const raw = localStorage.getItem(highlightsStorageKey(docId));
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveHighlightRecord(docId, page, excerpt) {
  const key = normalizeHighlightKey(excerpt);
  if (!key || !docId) return false;
  const all = loadSavedHighlights(docId);
  const pKey = String(Number(page) || 1);
  const list = Array.isArray(all[pKey]) ? all[pKey] : [];
  if (!list.includes(key)) {
    list.push(key);
    all[pKey] = list.slice(-60);
    try { localStorage.setItem(highlightsStorageKey(docId), JSON.stringify(all)); } catch {}
  }
  return true;
}

function isParagraphHighlighted(docId, page, text) {
  const key = normalizeHighlightKey(text);
  if (!key || !docId) return false;
  const all = loadSavedHighlights(docId);
  const list = all[String(Number(page) || 1)];
  return Array.isArray(list) && list.includes(key);
}

async function savePassageToNotes(excerpt, sectionEl = null) {
  const clean = String(excerpt || "").replace(/\s+/g, " ").trim().slice(0, 1400);
  if (!clean || !state.doc) return false;
  const page = selectedPage();
  saveHighlightRecord(state.doc, page, clean);
  if (sectionEl) {
    sectionEl.classList.add("is-saved-highlight");
  } else {
    const box = byId("pdfText");
    if (box) {
      const needle = normalizeHighlightKey(clean).slice(0, 48);
      for (const sec of box.querySelectorAll(".reader-section")) {
        if (normalizeHighlightKey(sec.dataset.rawText || "").includes(needle)) {
          sec.classList.add("is-saved-highlight");
          break;
        }
      }
    }
  }
  const noteTitle = t("⭐ Passages importants", "⭐ Key Highlights");
  const existing = (state.data?.notes || []).find(n =>
    String(n.title || "").trim().toLowerCase() === noteTitle.toLowerCase()
    || String(n.title || "").includes("Passages importants")
    || String(n.title || "").includes("Key Highlights")
  );
  const entryLine = `> **[Page ${page}]** ${clean}`;
  let nextContent = existing?.content ? String(existing.content).trim() : "";
  if (!nextContent.includes(clean.slice(0, 80))) {
    nextContent = nextContent ? `${nextContent}\n\n${entryLine}` : entryLine;
  }
  try {
    const saved = await api("/study/notes", {
      data: {document_id: requireDoc(), id: existing?.id || null, title: existing?.title || noteTitle, content: nextContent},
    });
    state.noteId = saved.id;
    await loadDashboard();
    notice(t(`⭐ Passage surligné et sauvegardé dans vos Notes (p. ${page}) !`, `⭐ Passage highlighted and saved to Notes (p. ${page})!`));
    return true;
  } catch (error) {
    notice(t(`⭐ Passage surligné sur la page ${page} (erreur sauvegarde note : `, `⭐ Highlighted on page ${page} (note save error: `) + (error?.message || "") + ")");
    return false;
  }
}

function escapePrintHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function openPrintableStudySheet(title, sectionsHtml) {
  const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${escapePrintHtml(title)}</title>
<style>
body{font-family:"Segoe UI",system-ui,sans-serif;color:#111827;max-width:820px;margin:2rem auto;padding:0 1.25rem;line-height:1.55;}
h1{font-size:1.5rem;border-bottom:2px solid #0ea5e9;padding-bottom:.45rem;margin-bottom:1rem;}
h2{font-size:1.1rem;color:#0f172a;margin-top:1.35rem;border-left:4px solid #0ea5e9;padding-left:.55rem;}
.score-box{padding:.85rem 1rem;border-radius:10px;background:#f0f9ff;border:1.5px solid #0284c7;font-weight:700;margin:.8rem 0;}
.score-box.pass{background:#ecfdf5;border-color:#059669;color:#065f46;}
.score-box.fail{background:#fffbeb;border-color:#d97706;color:#92400e;}
.card{border:1px solid #cbd5e1;border-radius:8px;padding:.75rem .95rem;margin:.65rem 0;page-break-inside:avoid;}
.meta{color:#475569;font-size:.86rem;margin-bottom:.75rem;}
blockquote{margin:.5rem 0;padding:.45rem .8rem;border-left:3px solid #f59e0b;background:#fffbeb;}
pre{white-space:pre-wrap;font-family:inherit;margin:0;}
@media print{body{margin:0.5cm;}}
</style></head><body><h1>${escapePrintHtml(title)}</h1>${sectionsHtml}</body></html>`;
  const w = window.open("", "_blank", "width=900,height=720");
  if (!w) {
    // Fallback: download clean HTML report if popup blocked
    download(new Blob([html], {type: "text/html;charset=utf-8"}), (title.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "bilan") + ".html");
    notice(t("📄 Bilan téléchargé (ouvrez-le pour imprimer en PDF).", "📄 Report downloaded (open it to print as PDF)."));
    return;
  }
  w.document.open();
  w.document.write(html);
  w.document.close();
  w.focus();
  setTimeout(() => { try { w.print(); } catch {} }, 250);
}

function hideReaderSelectionPop() {
  if (readerSelectionPopEl) {
    readerSelectionPopEl.hidden = true;
    readerSelectionPopEl.dataset.excerpt = "";
  }
}

let passageExplainSeq = 0;

async function explainSelectedPassage(excerpt, {exampleOnly = false, sectionEl = null, customPrompt = "", customNotice = "", fullscreenVisual = null, fullscreenZoneIdx = -1, preserveLessonSeq = false, onBoard = false} = {}) {
  const clean = String(excerpt || "").replace(/\s+/g, " ").trim().slice(0, 1200);
  if (!clean || !state.doc) return;
  const mySeq = ++passageExplainSeq;
  if (!preserveLessonSeq) {
    ++activeLessonSeq;
    activeLessonRunning = false;
    activeLessonContext = null;
  }
  stopConversationLesson();
  const page = selectedPage();
  const box = byId("pdfText");
  if (sectionEl && box) {
    box.querySelectorAll(".reader-section.is-teaching").forEach(el => el.classList.remove("is-teaching"));
    sectionEl.classList.add("is-teaching", "is-selected-para");
    readerHighlightState.activeSectionIdx = Number(sectionEl.dataset.sectionIdx) || 0;
  }
  dismissReaderQuiz();
  stopSpeaking();
  const isEn = byId("language")?.value === "en";
  const passagePrompt = customPrompt || (exampleOnly
    ? (isEn
      ? `Give a clear, concrete real-world example to illustrate this exact passage from page ${page}: "${clean}"`
      : `Donne un exemple concret et très simple de la vie réelle pour illustrer exactement ce paragraphe (page ${page}) : « ${clean} »`)
    : (isEn
      ? `Re-explain this exact paragraph from page ${page} in very simple, clear words with a concrete example so the student understands it completely: "${clean}"`
      : `Réexplique très clairement et simplement ce paragraphe précis de la page ${page}, en mots accessibles avec un exemple concret, pour que l’élève comprenne parfaitement : « ${clean} »`));

  const useBoard = !fullscreenVisual && (onBoard || !customPrompt);
  const prompt = onBoard
    ? passagePrompt + "\n\n" + t(
        "Réponds directement en deux ou trois phrases. Appuie la réponse sur le support. Propose un schéma seulement si cela aide à comprendre.",
        "Answer directly in two or three sentences. Ground the answer in the course material. Suggest a diagram if it helps explain the answer.")
    : useBoard ? lessonWithBoardPrompt(passagePrompt) : passagePrompt;
  const label = customNotice || (exampleOnly
    ? t("💡 Le professeur prépare un exemple concret pour ce paragraphe…", "💡 Professor is preparing a concrete example for this paragraph…")
    : t("💬 Le professeur réexplique le paragraphe sélectionné…", "💬 Professor is re-explaining the selected paragraph…"));
  notice(label);
  processingBar.start(label, "lesson", 8);

  const openedFsForExplain = Boolean(fullscreenVisual && byId("fullscreenVisualStage")?.hidden);
  if (openedFsForExplain) {
    await presentFullscreenVisual(fullscreenVisual, {
      isIllustration: Boolean(fullscreenVisual.image_url || fullscreenVisual.kind !== "bars"),
      language: isEn ? "en" : "fr",
      autoExplain: false,
      keepOpen: true,
      initialZoneIdx: fullscreenZoneIdx,
      initialCaption: label,
    });
  }

  let audio;
  let reply = null;
  const speakAnswer = r => {
    if (mySeq !== passageExplainSeq) return;
    const cleanReply = spokenText(r.answer || "");
    if (byId("fsVisualCaption") && !byId("fullscreenVisualStage")?.hidden) {
      byId("fsVisualCaption").textContent = cleanReply;
    }
    const cbCap = byId("cloudbenchCoachCaption");
    if (cbCap && byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden && cleanReply) {
      cbCap.textContent = "🎓 " + cleanReply;
      cbCap.hidden = false;
    }
    const language = r.language || (isEn ? "en" : "fr");
    const boardPlayback = useBoard ? window.ProfesseurBoard?.narrateLesson({
      title: exampleOnly ? t("Exemple du cours", "Course example") : t("Explication du passage", "Passage explanation"),
      answer: r.answer, visual: r.visual, language,
    }) : null;
    audio = boardPlayback ?? playTutorReply({text: r.answer, language});
  };
  try {
    try {
      reply = await sendTutor("question", prompt, [page], onBoard, false, false, undefined, false, speakAnswer, undefined, true);
    } catch {
      // Automatic fallback to local AI if online provider fails (502/503/429)
      try {
        reply = await sendTutor("question", prompt, [page], onBoard, true, false, undefined, false, speakAnswer, undefined, true);
      } catch {
        const directSpeech = isEn
          ? `Let us focus closely on this passage: ${clean}. Read each key term carefully and connect it to the main goal of this chapter.`
          : `Regardons ce passage de plus près : ${clean}. Retenez bien l’idée centrale et comment elle s’applique dans le cours.`;
        speakAnswer({answer: directSpeech, language: isEn ? "en" : "fr"});
      }
    }
    if (mySeq === passageExplainSeq) {
      processingBar.done(t("Explication prête", "Explanation ready"));
    }
    await audio;
    if (mySeq === passageExplainSeq && openedFsForExplain && !byId("fullscreenVisualStage")?.hidden) {
      await new Promise(resolve => setTimeout(resolve, 650));
      if (mySeq === passageExplainSeq) closeFullscreenVisual({stopAudio: false});
    }
    if (mySeq === passageExplainSeq && reply?.visual && byId("fullscreenVisualStage")?.hidden) {
      showReaderVisual(reply.visual, Boolean(reply.illustration || reply.visual.kind !== "bars"));
    }
  } catch (error) {
    processingBar.stop();
    if (mySeq === passageExplainSeq && openedFsForExplain) {
      closeFullscreenVisual({stopAudio: false});
    }
    notice(error?.message || t("Impossible de contacter le professeur.", "Could not reach the professor."));
  }
}

document.addEventListener("mouseup", event => {
  if (readerSelectionPopEl && readerSelectionPopEl.contains(event.target)) return;
  setTimeout(() => {
    const box = byId("pdfText");
    if (!box || box.hidden) {
      hideReaderSelectionPop();
      return;
    }
    const sel = window.getSelection?.();
    if (!sel || sel.isCollapsed || !sel.rangeCount) {
      hideReaderSelectionPop();
      return;
    }
    const range = sel.getRangeAt(0);
    if (!box.contains(range.commonAncestorContainer)) {
      hideReaderSelectionPop();
      return;
    }
    const text = sel.toString().replace(/\s+/g, " ").trim();
    if (text.length < 8) {
      hideReaderSelectionPop();
      return;
    }
    const rect = range.getBoundingClientRect();
    if (!rect || (!rect.width && !rect.height)) return;
    const pop = ensureReaderSelectionPop();
    pop.dataset.excerpt = text;
    pop.hidden = false;
    const pw = pop.offsetWidth || 280;
    const ph = pop.offsetHeight || 38;
    const left = Math.max(12, Math.min(window.innerWidth - pw - 12, rect.left + rect.width / 2 - pw / 2));
    const top = rect.top > ph + 16 ? rect.top - ph - 10 : Math.min(window.innerHeight - ph - 12, rect.bottom + 10);
    pop.style.left = Math.round(left) + "px";
    pop.style.top = Math.round(top) + "px";
  }, 10);
});

document.addEventListener("mousedown", event => {
  if (readerSelectionPopEl && !readerSelectionPopEl.hidden && !readerSelectionPopEl.contains(event.target)) {
    hideReaderSelectionPop();
  }
});

function renderReaderText(rawText) {
  const box = byId("pdfText");
  hideReaderSelectionPop();
  const blocks = String(rawText || "").split(/\n+/).map(line => line.trim()).filter(Boolean);
  if (!blocks.length) {
    box.replaceChildren();
    return;
  }
  const currentPageNum = selectedPage();
  box.replaceChildren(...blocks.map((line, index) => {
    const isSavedHl = isParagraphHighlighted(state.doc, currentPageNum, line);
    const div = node("div", undefined, "reader-section" + (index === 0 ? " reader-section-heading" : "") + (isSavedHl ? " is-saved-highlight" : ""));
    div.dataset.sectionIdx = String(index);
    div.dataset.rawText = line;
    const sentences = index === 0 ? [line] : splitSentences(line);
    sentences.forEach((sentence, sIdx) => {
      const span = node("span", sentence, "reader-sentence");
      span.dataset.sentenceIdx = String(sIdx);
      div.append(span);
    });
    if (line.length >= 16) {
      const askBar = node("div", undefined, "para-ask-bar");
      const askBtn = button(t("💬 Demander au professeur", "💬 Ask the professor"), event => {
        event.preventDefault();
        event.stopPropagation();
        void explainSelectedPassage(line, {exampleOnly: false, sectionEl: div});
      });
      askBtn.className = "para-ask-btn primary";
      askBtn.title = t("Demander au professeur de réexpliquer ce paragraphe simplement", "Ask the professor to re-explain this paragraph simply");
      const exBtn = button(t("💡 Exemple", "💡 Example"), event => {
        event.preventDefault();
        event.stopPropagation();
        void explainSelectedPassage(line, {exampleOnly: true, sectionEl: div});
      });
      exBtn.className = "para-ask-btn";
      exBtn.title = t("Demander un exemple concret pour ce paragraphe", "Ask for a concrete example for this paragraph");
      const starBtn = button(t("⭐ Noter", "⭐ Note"), event => {
        event.preventDefault();
        event.stopPropagation();
        void savePassageToNotes(line, div);
      });
      starBtn.className = "para-ask-btn note-star";
      starBtn.title = t("Surligner ce paragraphe et l’enregistrer dans vos Notes", "Highlight this paragraph and save it to your Notes");
      askBar.append(askBtn, exBtn, starBtn);
      div.append(askBar);
    }
    div.addEventListener("click", () => {
      const sel = window.getSelection?.();
      if (sel && !sel.isCollapsed && sel.toString().trim().length >= 8) return;
      box.querySelectorAll(".reader-section.is-teaching, .reader-section.is-selected-para").forEach(el => {
        el.classList.remove("is-teaching", "is-selected-para");
      });
      box.querySelectorAll(".reader-sentence.is-matching-line").forEach(el => el.classList.remove("is-matching-line"));
      div.classList.add("is-teaching", "is-selected-para");
      readerHighlightState.activeSectionIdx = index;
    });
    return div;
  }));
}

function renderTeachingTeleprompter() {
  const capEl = byId("readerTeachingCaption");
  const stepEl = byId("readerTeachingStep");
  const barEl = byId("readerSpeechProgressBar");
  if (!capEl) return;
  const clips = readerHighlightState.clips?.length
    ? readerHighlightState.clips
    : [(readerHighlightState.caption || readerHighlightState.text || "").replace(/\s+/g, " ").trim()].filter(Boolean);
  const activeIdx = Math.max(0, Math.min(clips.length - 1, Number(readerHighlightState.activeClip) || 0));
  const timing = readerHighlightState.timing || null;
  const timingSig = timing
    ? (timing.wordTimes ? `srv:${timing.wordTimes.length}:${timing.wordTimes[0]?.start || 0}` : `${(timing.duration || 0).toFixed(3)}:${(timing.speechStart || 0).toFixed(3)}`)
    : "none";
  const renderKey = clips.join("\u0001") + "|" + activeIdx + "|" + String(readerHighlightState.speaking) + "|" + timingSig;
  if (stepEl) {
    if (clips.length > 1) {
      stepEl.textContent = t("Étape " + (activeIdx + 1) + " / " + clips.length, "Step " + (activeIdx + 1) + " / " + clips.length);
      stepEl.hidden = false;
    } else if (readerHighlightState.speaking) {
      stepEl.textContent = t("Lecture en cours", "Speaking");
      stepEl.hidden = false;
    } else {
      stepEl.hidden = true;
    }
  }
  if (karaokeState.renderedKey === renderKey) return;
  karaokeState = {words: [], marks: [], wordTimes: null, exact: Boolean(timing?.exact), duration: timing?.duration || 0, renderedKey: renderKey, lastWordIdx: -1};

  const frag = document.createDocumentFragment();
  let activeClipEl = null;
  clips.forEach((clip, idx) => {
    if (idx > 0) frag.append(document.createTextNode(" "));
    const span = node("span", undefined, "spoken-clip " + (
      !readerHighlightState.speaking
        ? (idx === activeIdx ? "is-speaking-now" : "is-spoken-next")
        : idx < activeIdx ? "is-spoken-past" : idx === activeIdx ? "is-speaking-now" : "is-spoken-next"
    ));
    span.dataset.clipIdx = String(idx);
    if (idx === activeIdx && readerHighlightState.speaking) {
      activeClipEl = span;
      const tokens = clip.match(/\S+|\s+/g) || [clip];
      const wordEls = [];
      const wordTexts = [];
      const weights = [];
      for (const tok of tokens) {
        if (/^\s+$/.test(tok)) {
          span.append(document.createTextNode(tok));
          continue;
        }
        const wSpan = node("span", tok, "spoken-word");
        span.append(wSpan);
        wordEls.push(wSpan);
        wordTexts.push(tok);
        const pause = /[.!?…;:]$/.test(tok) ? 2.4 : /[,—–]$/.test(tok) ? 1.1 : 0;
        weights.push(spokenWordWeight(tok) + pause);
      }
      const totalWeight = weights.reduce((a, b) => a + b, 0) || 1;
      let acc = 0;
      karaokeState.words = wordEls;
      karaokeState.marks = weights.map(w => {
        const start = acc / totalWeight;
        acc += w;
        return start;
      });
      karaokeState.wordTimes = (timing?.wordTimes && timing.wordTimes.length === wordTexts.length)
        ? timing.wordTimes
        : (timing ? buildAudioWordTimings(wordTexts, timing) : null);
      karaokeState.duration = timing?.duration || (karaokeState.wordTimes?.length ? karaokeState.wordTimes[karaokeState.wordTimes.length - 1].end : 0);
    } else {
      span.textContent = clip;
    }
    frag.append(span);
  });
  capEl.replaceChildren(frag);
  if (barEl && clips.length) {
    barEl.style.width = Math.round((activeIdx / clips.length) * 100) + "%";
  }
  if (activeClipEl) {
    scrollInsideReader(activeClipEl, "nearest");
  }
  if (readerHighlightState.speaking && !player.paused) updateKaraokeProgress();
}

function stopKaraokeLoop() {
  if (!karaokeRaf) return;
  cancelAnimationFrame(karaokeRaf);
  karaokeRaf = 0;
}

function startKaraokeLoop() {
  if (karaokeRaf) return;
  const step = () => {
    karaokeRaf = 0;
    if (!readerHighlightState.speaking || player.paused || player.ended) return;
    updateKaraokeProgress();
    karaokeRaf = requestAnimationFrame(step);
  };
  karaokeRaf = requestAnimationFrame(step);
}

function updateKaraokeProgress() {
  if (!readerHighlightState.speaking || !karaokeState.words.length) return;
  const duration = Number(player?.duration) || karaokeState.duration || 0;
  const current = Number(player?.currentTime) || 0;
  const ratio = duration > 0 && Number.isFinite(duration) ? Math.min(1, Math.max(0, current / duration)) : 0;

  let currentWordIdx = -1;
  const wordTimes = karaokeState.wordTimes;
  if (wordTimes && wordTimes.length === karaokeState.words.length) {
    // Compensate browser audio-output buffer latency (~45 ms) so highlight lands right on the heard word instead of racing ahead
    const latencyComp = karaokeState.exact ? 0.045 : 0.06;
    const tNow = Math.max(0, current - latencyComp);
    if (tNow >= (wordTimes[0]?.start ?? 0)) {
      currentWordIdx = 0;
      let lo = 0;
      let hi = wordTimes.length - 1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (wordTimes[mid].start <= tNow) {
          currentWordIdx = mid;
          lo = mid + 1;
        } else {
          hi = mid - 1;
        }
      }
    }
  } else {
    // Fallback when waveform analysis is unavailable: trim typical 4% leading / 6% trailing TTS padding
    const adjRatio = Math.min(1, Math.max(0, (ratio - 0.04) / 0.90));
    currentWordIdx = 0;
    for (let i = 0; i < karaokeState.marks.length; i++) {
      if (karaokeState.marks[i] <= adjRatio) currentWordIdx = i;
      else break;
    }
  }

  if (currentWordIdx !== karaokeState.lastWordIdx) {
    karaokeState.lastWordIdx = currentWordIdx;
    karaokeState.words.forEach((el, idx) => {
      el.classList.toggle("is-word-spoken", currentWordIdx >= 0 && idx <= currentWordIdx);
      el.classList.toggle("is-word-current", idx === currentWordIdx);
    });
    const activeWord = currentWordIdx >= 0 ? karaokeState.words[currentWordIdx] : null;
    const container = byId("readerTeachingCaption");
    if (activeWord && container) {
      const wordTop = activeWord.offsetTop;
      const viewTop = container.scrollTop;
      const viewBottom = viewTop + container.clientHeight;
      if (wordTop < viewTop + 8 || wordTop > viewBottom - 26) {
        container.scrollTop = Math.max(0, wordTop - 24);
      }
    }
  }
  const barEl = byId("readerSpeechProgressBar");
  const total = Math.max(1, readerHighlightState.clips?.length || 1);
  const activeIdx = Math.max(0, Math.min(total - 1, Number(readerHighlightState.activeClip) || 0));
  if (barEl) {
    barEl.style.width = Math.min(100, ((activeIdx + ratio) / total) * 100).toFixed(1) + "%";
  }
}

function applyReaderHighlightToDom() {
  const banner = byId("readerTeachingBanner");
  const stage = byId("readerPageStage");
  if (!banner || !stage) return;
  if (!readerHighlightState.text && !readerHighlightState.caption) {
    banner.hidden = true;
    banner.classList.remove("is-live-popup");
    stage.classList.remove("is-teaching-pdf");
    byId("pdfText")?.querySelectorAll(".reader-section.is-teaching").forEach(el => el.classList.remove("is-teaching"));
    byId("pdfText")?.querySelectorAll(".reader-sentence.is-matching-line").forEach(el => el.classList.remove("is-matching-line"));
    karaokeState = {words: [], marks: [], wordTimes: null, exact: false, duration: 0, renderedKey: "", lastWordIdx: -1};
    return;
  }
  const current = selectedPage();
  const unitTitle = preview?.units?.[current - 1]?.title || "";
  const titleEl = byId("readerTeachingTitle");
  if (titleEl) {
    titleEl.textContent = unitTitle
      ? t("Explication en direct · ", "Live explanation · ") + unitTitle
      : t("Explication en direct · Page " + current, "Live explanation · Page " + current);
  }
  renderTeachingTeleprompter();
  if (byId("readerStopAudio")) byId("readerStopAudio").hidden = !readerHighlightState.speaking;
  const isSpeakingNow = Boolean(readerHighlightState.speaking);
  banner.classList.toggle("is-live-popup", isSpeakingNow);
  banner.hidden = false;

  if (!byId("pdfImage").hidden) {
    stage.classList.add("is-teaching-pdf");
    return;
  }
  stage.classList.remove("is-teaching-pdf");
  const sections = [...(byId("pdfText")?.querySelectorAll(".reader-section") || [])];
  if (!sections.length) return;
  const queryTokens = new Set(foldHighlightTokens(readerHighlightState.caption || readerHighlightState.text));
  let bestIdx = -1;
  let bestScore = 0;
  sections.forEach((el, idx) => {
    const raw = el.dataset.rawText || [...el.querySelectorAll(".reader-sentence")].map(s => s.textContent).join(" ") || el.textContent;
    const words = new Set(foldHighlightTokens(raw));
    if (!words.size) return;
    let hits = 0;
    for (const w of words) if (queryTokens.has(w)) hits++;
    const score = hits + (idx > 0 ? 0.25 : 0);
    if (hits >= 2 && score > bestScore) {
      bestScore = score;
      bestIdx = idx;
    }
  });
  if (bestIdx < 0) {
    // Keep existing highlighted section steady during teacher examples/questions instead of jumping randomly
    if (readerHighlightState.activeSectionIdx >= 0 && readerHighlightState.activeSectionIdx < sections.length) {
      bestIdx = readerHighlightState.activeSectionIdx;
    } else {
      return;
    }
  }
  const sectionChanged = bestIdx !== readerHighlightState.activeSectionIdx;
  readerHighlightState.activeSectionIdx = bestIdx;
  sections.forEach((el, idx) => el.classList.toggle("is-teaching", idx === bestIdx));

  // Underline the exact best-matching sentence inside the active source section
  byId("pdfText")?.querySelectorAll(".reader-sentence.is-matching-line").forEach(el => el.classList.remove("is-matching-line"));
  const sentences = [...sections[bestIdx].querySelectorAll(".reader-sentence")];
  let bestSent = null;
  let bestSentHits = 0;
  sentences.forEach(sEl => {
    const words = new Set(foldHighlightTokens(sEl.textContent));
    let hits = 0;
    for (const w of words) if (queryTokens.has(w)) hits++;
    if (hits > bestSentHits) {
      bestSentHits = hits;
      bestSent = sEl;
    }
  });
  if (bestSent && bestSentHits >= 2) bestSent.classList.add("is-matching-line");
  if (sectionChanged) {
    if (bestIdx === 0) {
      scrollReaderToTop();
    } else {
      scrollInsideReader(sections[bestIdx], "center");
    }
  }
}

// Round 10 (owner video test 2026-12-21): when the learner asked a question, the highlighted
// source section was scrolled into view with scrollIntoView, which scrolled the whole page
// down to the course text under the board. While the interactive board is open, the source
// text only scrolls inside its own scrollable box; the page (and the board) stays in place.
function boardIsOpen() {
  const board = byId("interactiveBoard");
  return Boolean(board && !board.hidden);
}

function scrollableAncestor(el) {
  for (let node = el?.parentElement; node && node !== document.body; node = node.parentElement) {
    const style = getComputedStyle(node);
    if (/(auto|scroll)/.test(style.overflowY) && node.scrollHeight > node.clientHeight + 1) return node;
  }
  return null;
}

function scrollInsideReader(el, block = "nearest") {
  if (!el) return;
  if (!boardIsOpen()) {
    el.scrollIntoView({behavior: "smooth", block});
    return;
  }
  const box = scrollableAncestor(el);
  if (!box) return;
  const boxRect = box.getBoundingClientRect();
  const rect = el.getBoundingClientRect();
  let delta = 0;
  if (block === "center") delta = rect.top - boxRect.top - (box.clientHeight - rect.height) / 2;
  else if (rect.top < boxRect.top) delta = rect.top - boxRect.top;
  else if (rect.bottom > boxRect.bottom) delta = rect.bottom - boxRect.bottom;
  if (delta) box.scrollBy({top: delta, behavior: "smooth"});
}

function highlightReaderSection(text, pageNum, {caption = "", speaking = false, clips = null, activeClip = 0, timing = null} = {}) {
  if (!preview) return;
  const pageChanged = readerHighlightState.page !== (pageNum || selectedPage());
  const nextClips = clips?.length ? clips : (pageChanged ? [] : readerHighlightState.clips);
  readerHighlightState = {
    page: pageNum || selectedPage(),
    text: text || "",
    caption: caption || spokenText(text || ""),
    speaking,
    clips: nextClips,
    activeClip: clips?.length ? activeClip : (pageChanged ? 0 : readerHighlightState.activeClip),
    activeSectionIdx: pageChanged ? -1 : readerHighlightState.activeSectionIdx,
    timing: speaking ? timing : null,
  };
  applyReaderHighlightToDom();
}

function clearReaderHighlight() {
  stopKaraokeLoop();
  readerHighlightState = {page: 0, text: "", caption: "", speaking: false, clips: [], activeClip: 0, activeSectionIdx: -1, timing: null};
  karaokeState = {words: [], marks: [], wordTimes: null, duration: 0, renderedKey: "", lastWordIdx: -1};
  applyReaderHighlightToDom();
}

let lastReaderVisual = null;
let fullscreenVisualCloser = null;

function scrollReaderToTop() {
  window.scrollTo(0, 0);
  ["reader", "readerPageStage", "pdfText"].forEach(id => {
    const el = byId(id);
    if (el) el.scrollTop = 0;
  });
}

function buildVisualNarrationSegments(visual, language = "fr") {
  if (!visual) return [];
  const title = (visual.title || "").trim();
  const items = Array.isArray(visual.items) ? visual.items.slice(0, 6) : [];
  const isChart = visual.kind === "bars";
  const segments = [];
  if (language === "en") {
    const intro = title
      ? (isChart
        ? `Let us read this chart together: it compares the key values of "${title}". Look at each bar and its value step by step.`
        : `Let us read this diagram together: it shows how "${title}" works from start to finish. Follow each highlighted zone as we trace the flow.`)
      : "Let us read this visual together step by step and follow what each highlighted element shows.";
    if (intro) segments.push({text: intro, zoneIdx: items.length ? 0 : -1, phase: "intro"});
    items.forEach((item, idx) => {
      const label = (item.label || "").trim();
      const detail = (item.detail || "").trim();
      const lead = idx === 0
        ? "First, look at"
        : idx === items.length - 1
        ? "Finally, look at"
        : "Next, follow the flow to";
      const line = label && detail ? `${lead} ${label}: here we observe ${detail}.` : (label || detail);
      if (line) segments.push({text: line, zoneIdx: idx, phase: "item"});
    });
    if (items.length >= 2) {
      segments.push({
        text: "In conclusion, trace how these elements depend on one another, and click any zone on the diagram if you want to explore what changes if that part behaves differently.",
        zoneIdx: -1,
        phase: "outro",
      });
    }
    return segments;
  }
  const intro = title
    ? (isChart
      ? `Observons ensemble ce graphique : il compare les repères clés de « ${title} ». Regardons chaque barre et sa valeur étape par étape.`
      : `Observons ensemble ce schéma : il montre comment fonctionne « ${title} » de bout en bout. Suivez chaque zone illuminée à l’écran.`)
    : "Observons ensemble ce visuel étape par étape en suivant chaque zone illuminée.";
  if (intro) segments.push({text: intro, zoneIdx: items.length ? 0 : -1, phase: "intro"});
  items.forEach((item, idx) => {
    const label = (item.label || "").trim();
    const detail = (item.detail || "").trim();
    const lead = idx === 0
      ? "Regardez d’abord"
      : idx === items.length - 1
      ? "Enfin, regardez"
      : "Suivez ensuite le trajet vers";
    const line = label && detail ? `${lead} ${label} : on y observe ${detail}.` : (label || detail);
    if (line) segments.push({text: line, zoneIdx: idx, phase: "item"});
  });
  if (items.length >= 2) {
    segments.push({
      text: "En conclusion, retenez comment ces éléments s’enchaînent — et cliquez sur n’importe quelle zone du schéma si vous voulez voir ce qui changerait si ce composant répondait autrement.",
      zoneIdx: -1,
      phase: "outro",
    });
  }
  return segments;
}

function buildVisualNarration(visual, language = "fr") {
  return buildVisualNarrationSegments(visual, language).map(s => s.text).filter(Boolean).join(" ");
}

function closeFullscreenVisual({stopAudio = false} = {}) {
  const stage = byId("fullscreenVisualStage");
  const frame = byId("fsVisualFrame");
  const body = byId("fsVisualBody");
  const cap = byId("fsVisualCaption");
  if (stopAudio) stopSpeaking();
  if (frame) frame.classList.remove("is-illuminated");
  if (stage) {
    stage.hidden = true;
    stage.style.setProperty("--voice-lvl", "0");
  }
  if (body) body.replaceChildren();
  if (cap) cap.textContent = "";
  const closer = fullscreenVisualCloser;
  fullscreenVisualCloser = null;
  closer?.();
}

function computeFallbackVisualZones(count) {
  const n = Math.max(1, Math.min(6, count || 1));
  if (n === 1) return [{x: 8, y: 14, w: 84, h: 74}];
  if (n === 2) return [
    {x: 4, y: 16, w: 44, h: 70},
    {x: 52, y: 16, w: 44, h: 70},
  ];
  if (n === 3) return [
    {x: 3, y: 18, w: 30, h: 68},
    {x: 35, y: 18, w: 30, h: 68},
    {x: 67, y: 18, w: 30, h: 68},
  ];
  if (n === 4) return [
    {x: 4, y: 15, w: 44, h: 38},
    {x: 52, y: 15, w: 44, h: 38},
    {x: 4, y: 55, w: 44, h: 36},
    {x: 52, y: 55, w: 44, h: 36},
  ];
  const cols = 3;
  const rows = Math.ceil(n / cols);
  const zones = [];
  for (let i = 0; i < n; i++) {
    const r = Math.floor(i / cols);
    const c = i % cols;
    zones.push({
      x: 3 + c * 32,
      y: rows === 1 ? 18 : (r === 0 ? 15 : 54),
      w: 30,
      h: rows === 1 ? 68 : 37,
    });
  }
  return zones;
}

function svgCumulativeTransform(el) {
  let tx = 0, ty = 0, sx = 1, sy = 1;
  const chain = [];
  let cur = el;
  while (cur && cur.tagName && cur.tagName.toLowerCase() !== "svg") {
    chain.push(cur);
    cur = cur.parentElement;
  }
  for (let i = chain.length - 1; i >= 0; i--) {
    const tf = chain[i].getAttribute("transform") || "";
    if (!tf) continue;
    const ops = tf.match(/(?:translate|scale)\([^)]*\)/gi) || [];
    for (const op of ops) {
      const mT = op.match(/^translate\(\s*([+-]?[\d.]+)(?:[\s,]+([+-]?[\d.]+))?\s*\)$/i);
      if (mT) {
        tx += (parseFloat(mT[1]) || 0) * sx;
        ty += (parseFloat(mT[2]) || 0) * sy;
        continue;
      }
      const mS = op.match(/^scale\(\s*([+-]?[\d.]+)(?:[\s,]+([+-]?[\d.]+))?\s*\)$/i);
      if (mS) {
        const nsx = parseFloat(mS[1]);
        const nsy = mS[2] !== undefined ? parseFloat(mS[2]) : nsx;
        if (Number.isFinite(nsx) && nsx > 0) sx *= nsx;
        if (Number.isFinite(nsy) && nsy > 0) sy *= nsy;
      }
    }
  }
  return {tx, ty, sx, sy};
}

function isInsideSvgDefs(el) {
  let p = el.parentElement;
  while (p && p.tagName) {
    const tag = p.tagName.toLowerCase();
    if (tag === "defs" || tag === "clippath" || tag === "mask" || tag === "pattern" || tag === "marker") return true;
    if (tag === "svg") break;
    p = p.parentElement;
  }
  return false;
}

const ZONE_STOPWORDS = new Set([
  "les", "des", "une", "pour", "avec", "dans", "par", "sur", "sous", "entre", "vers", "chez",
  "est", "sont", "plus", "tout", "tous", "cette", "cet", "qui", "que", "aux", "son", "ses",
  "the", "and", "for", "with", "from", "into", "that", "this", "are", "was", "were", "your",
]);

function extractZoneKeywords(text) {
  return (String(text || "")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .match(/[a-z0-9]{3,}/g) || [])
    .filter(w => !ZONE_STOPWORDS.has(w));
}

function scoreZoneText(haystack, labelKws, detailKws) {
  if (!haystack) return 0;
  let score = 0;
  let labelHits = 0;
  for (const kw of labelKws) {
    if (haystack.includes(kw)) {
      score += 3;
      labelHits += 1;
    } else if (kw.length >= 5 && haystack.includes(kw.slice(0, 5))) {
      score += 1.6;
      labelHits += 0.5;
    }
  }
  for (const kw of detailKws) {
    if (haystack.includes(kw)) {
      score += 1;
    } else if (kw.length >= 6 && haystack.includes(kw.slice(0, 5))) {
      score += 0.5;
    }
  }
  return {score, labelHits};
}

function rectToZonePct(r, vbX, vbY, vbW, vbH) {
  const padX = vbW * 0.0035;
  const padY = vbH * 0.004;
  const x = Math.max(0.4, Math.min(96, ((r.x - vbX - padX) / vbW) * 100));
  const y = Math.max(0.4, Math.min(96, ((r.y - vbY - padY) / vbH) * 100));
  const maxW = 99.6 - x;
  const maxH = 99.6 - y;
  const w = Math.max(8, Math.min(maxW, ((r.w + padX * 2) / vbW) * 100));
  const h = Math.max(7, Math.min(maxH, ((r.h + padY * 2) / vbH) * 100));
  return {x, y, w, h};
}

async function detectSvgZonesForItems(imageUrl, items) {
  const fallback = computeFallbackVisualZones(items.length);
  if (!imageUrl || !/\.svg(?:$|\?)/i.test(imageUrl) || !items.length) return fallback;
  try {
    const res = await fetch(imageUrl, {credentials: "same-origin"});
    if (!res.ok) return fallback;
    const xmlText = await res.text();
    const doc = new DOMParser().parseFromString(xmlText, "image/svg+xml");
    const svg = doc.querySelector("svg");
    if (!svg) return fallback;
    const vbParts = (svg.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
    const vbX = Number.isFinite(vbParts[0]) ? vbParts[0] : 0;
    const vbY = Number.isFinite(vbParts[1]) ? vbParts[1] : 0;
    const vbW = vbParts[2] > 0 ? vbParts[2] : (parseFloat(svg.getAttribute("width") || "1280") || 1280);
    const vbH = vbParts[3] > 0 ? vbParts[3] : (parseFloat(svg.getAttribute("height") || "720") || 720);

    // Priority 1: Exact explicit <g id="zone-1">, <g id="zone-2">, ... containers emitted by Studio SVG generator
    const explicitZones = items.map((_, idx) => {
      const grp = doc.getElementById("zone-" + (idx + 1));
      if (!grp) return null;
      const gRects = [...grp.querySelectorAll("rect")].filter(el => !isInsideSvgDefs(el)).map(el => {
        const rx = parseFloat(el.getAttribute("x") || "0") || 0;
        const ry = parseFloat(el.getAttribute("y") || "0") || 0;
        const rw = parseFloat(el.getAttribute("width") || "0") || 0;
        const rh = parseFloat(el.getAttribute("height") || "0") || 0;
        if (rw <= 12 || rh <= 12) return null;
        const tf = svgCumulativeTransform(el);
        return {x: tf.tx + rx * tf.sx, y: tf.ty + ry * tf.sy, w: rw * tf.sx, h: rh * tf.sy, area: rw * tf.sx * rh * tf.sy};
      }).filter(Boolean).sort((a, b) => b.area - a.area);
      return gRects[0] ? rectToZonePct(gRects[0], vbX, vbY, vbW, vbH) : null;
    });
    if (explicitZones.filter(Boolean).length >= Math.min(2, items.length)) {
      return explicitZones.map((z, i) => z || fallback[i] || fallback[0]);
    }

    const textNodes = [...doc.querySelectorAll("text")].filter(el => !isInsideSvgDefs(el)).map(el => {
      const txt = (el.textContent || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
      const rawX = parseFloat(el.getAttribute("x") || "0") || 0;
      const rawY = parseFloat(el.getAttribute("y") || "0") || 0;
      const tf = svgCumulativeTransform(el);
      return {txt, x: tf.tx + rawX * tf.sx, y: tf.ty + rawY * tf.sy};
    }).filter(n => n.txt.length >= 2 && Number.isFinite(n.x) && Number.isFinite(n.y));

    // Extract all structural card <rect> boxes (works for any course SVG layout: 2-col, 3-col, grid, rows, nested)
    const rawRects = [...doc.querySelectorAll("rect")].filter(el => !isInsideSvgDefs(el)).map(el => {
      const rx = parseFloat(el.getAttribute("x") || "0") || 0;
      const ry = parseFloat(el.getAttribute("y") || "0") || 0;
      const rw = parseFloat(el.getAttribute("width") || "0") || 0;
      const rh = parseFloat(el.getAttribute("height") || "0") || 0;
      if (rw <= 0 || rh <= 0) return null;
      const tf = svgCumulativeTransform(el);
      const x = tf.tx + rx * tf.sx;
      const y = tf.ty + ry * tf.sy;
      const w = rw * tf.sx;
      const h = rh * tf.sy;
      // Exclude full-canvas background, tiny pills/icons, and top header title pill
      if (w >= vbW * 0.94 && h >= vbH * 0.88) return null;
      if (w < vbW * 0.08 || h < vbH * 0.075) return null;
      if (y + h <= vbY + vbH * 0.145) return null;
      return {x, y, w, h, area: w * h, fullText: ""};
    }).filter(Boolean);

    // Deduplicate nearly identical overlapping rects (e.g. shadow/border duplicates)
    const rects = [];
    for (const r of rawRects) {
      const dup = rects.find(o =>
        Math.abs(o.x - r.x) < 8 && Math.abs(o.y - r.y) < 8 &&
        Math.abs(o.w - r.w) < 12 && Math.abs(o.h - r.h) < 12
      );
      if (!dup) rects.push(r);
    }

    // Attach contained <text> strings to each candidate rect
    for (const r of rects) {
      const inside = textNodes.filter(tn =>
        tn.x >= r.x - 10 && tn.x <= r.x + r.w + 10 &&
        tn.y >= r.y - 10 && tn.y <= r.y + r.h + 12
      );
      r.fullText = inside.map(tn => tn.txt).join(" ");
    }

    const textRects = rects.filter(r => r.fullText.length >= 3);
    const activeRects = textRects.length ? textRects : rects;

    // Classify primary top-level section cards vs nested sub-cards
    const primaryCards = [];
    const subCards = [];
    for (const r of activeRects) {
      const parent = activeRects.find(other =>
        other !== r &&
        other.area > r.area * 1.18 &&
        r.x >= other.x - 8 && r.y >= other.y - 8 &&
        r.x + r.w <= other.x + other.w + 8 &&
        r.y + r.h <= other.y + other.h + 8
      );
      if (parent) {
        if (r.fullText.length >= 6 && r.w >= vbW * 0.085 && r.h >= vbH * 0.085) {
          r.parentCard = parent;
          subCards.push(r);
        }
      } else {
        primaryCards.push(r);
      }
    }

    // Sort primary cards in natural reading order (vertical row band, then left-to-right)
    const sortReading = list => list.sort((a, b) => {
      const bandA = Math.round((a.y - vbY) / (vbH * 0.24));
      const bandB = Math.round((b.y - vbY) / (vbH * 0.24));
      return bandA !== bandB ? bandA - bandB : a.x - b.x;
    });
    sortReading(primaryCards);
    sortReading(subCards);

    if (primaryCards.length > 0) {
      const usedRects = new Set();
      const assigned = items.map((item, idx) => {
        const labelKws = extractZoneKeywords(item.label);
        const detailKws = extractZoneKeywords(item.detail);
        const hasUnusedPrimary = primaryCards.some(c => !usedRects.has(c));

        let bestPrimary = null;
        let bestPrimaryEff = -Infinity;
        let bestPrimaryRaw = 0;
        for (const card of primaryCards) {
          if (hasUnusedPrimary && usedRects.has(card)) continue;
          const {score} = scoreZoneText(card.fullText, labelKws, detailKws);
          if (score <= 0) continue;
          const eff = score - (usedRects.has(card) ? 100 : 0);
          if (eff > bestPrimaryEff) {
            bestPrimaryEff = eff;
            bestPrimaryRaw = score;
            bestPrimary = card;
          }
        }

        let bestSub = null;
        let bestSubEff = -Infinity;
        let bestSubLabelHits = 0;
        let bestSubRaw = 0;
        for (const sub of subCards) {
          if (usedRects.has(sub)) continue;
          const {score, labelHits} = scoreZoneText(sub.fullText, labelKws, detailKws);
          if (score <= 0) continue;
          const eff = score;
          if (eff > bestSubEff) {
            bestSubEff = eff;
            bestSubRaw = score;
            bestSubLabelHits = labelHits;
            bestSub = sub;
          }
        }

        let chosen = null;
        // Prefer a crisp sub-card when the item directly names that sub-component (or parent was already highlighted)
        if (bestSub && bestSubLabelHits >= 1 && (
          bestSubRaw >= bestPrimaryRaw ||
          (bestPrimary && usedRects.has(bestPrimary) && bestSubRaw >= 3)
        )) {
          chosen = bestSub;
        } else if (bestPrimary && bestPrimaryRaw > 0) {
          chosen = bestPrimary;
        } else {
          // No keyword overlap: snap cleanly to the next unused real SVG card in reading order!
          const unused = primaryCards.find(c => !usedRects.has(c));
          chosen = unused || primaryCards[idx % primaryCards.length];
        }
        usedRects.add(chosen);
        return rectToZonePct(chosen, vbX, vbY, vbW, vbH);
      });
      // Guarantee every item gets a distinct visual region so the spotlight always moves visibly
      return assigned.map((z, idx) => {
        const dupEarlier = assigned.slice(0, idx).some(prev =>
          Math.hypot(prev.x - z.x, prev.y - z.y) < 3 && Math.abs(prev.w - z.w) < 4
        );
        return dupEarlier ? (fallback[idx] || z) : z;
      });
    }

    // Rare SVG with zero <rect> cards (e.g. circles/paths only): fit tight cluster around matched <text>
    const bodyTexts = textNodes.filter(tn => tn.y >= vbY + vbH * 0.13);
    if (!bodyTexts.length) return fallback;
    return items.map((item, idx) => {
      const labelKws = extractZoneKeywords(item.label);
      const detailKws = extractZoneKeywords(item.detail);
      let best = null;
      let bestScore = 0;
      for (const tn of bodyTexts) {
        const {score} = scoreZoneText(tn.txt, labelKws, detailKws);
        if (score > bestScore) {
          bestScore = score;
          best = tn;
        }
      }
      if (!best) return fallback[idx] || fallback[0];
      const cluster = bodyTexts.filter(tn =>
        Math.abs(tn.x - best.x) <= vbW * 0.16 && Math.abs(tn.y - best.y) <= vbH * 0.14
      );
      const xs = cluster.map(c => c.x);
      const ys = cluster.map(c => c.y);
      const minX = Math.max(vbX + vbW * 0.02, Math.min(...xs) - vbW * 0.10);
      const maxX = Math.min(vbX + vbW * 0.98, Math.max(...xs) + vbW * 0.14);
      const minY = Math.max(vbY + vbH * 0.12, Math.min(...ys) - vbH * 0.08);
      const maxY = Math.min(vbY + vbH * 0.96, Math.max(...ys) + vbH * 0.08);
      return rectToZonePct({x: minX, y: minY, w: Math.max(vbW * 0.22, maxX - minX), h: Math.max(vbH * 0.22, maxY - minY)}, vbX, vbY, vbW, vbH);
    });
  } catch {
    return fallback;
  }
}

function mapZoneToCanvasContent(zone, contentRect) {
  const cr = contentRect || {x: 0, y: 0, w: 1, h: 1};
  const x = Math.max(0.2, Math.min(98, (cr.x + (zone.x / 100) * cr.w) * 100));
  const y = Math.max(0.2, Math.min(98, (cr.y + (zone.y / 100) * cr.h) * 100));
  const w = Math.max(4, Math.min(99.8 - x, (zone.w / 100) * cr.w * 100));
  const h = Math.max(4, Math.min(99.8 - y, (zone.h / 100) * cr.h * 100));
  return {x, y, w, h};
}

function hitTestDiagramZone(canvas, zones, clientX, clientY) {
  if (!canvas || !Array.isArray(zones) || !zones.length) return -1;
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return -1;
  const px = ((clientX - rect.left) / rect.width) * 100;
  const py = ((clientY - rect.top) / rect.height) * 100;
  const mapped = zones.map((raw, idx) => ({idx, ...mapZoneToCanvasContent(raw, canvas._contentRect)}));

  // Prefer smallest enclosing zone (lets clicks on sub-cards win over parent cards)
  let bestContain = -1;
  let bestArea = Infinity;
  for (const z of mapped) {
    if (px >= z.x && px <= z.x + z.w && py >= z.y && py <= z.y + z.h) {
      const area = z.w * z.h;
      if (area < bestArea) {
        bestArea = area;
        bestContain = z.idx;
      }
    }
  }
  if (bestContain >= 0) return bestContain;

  // Fallback: nearest zone center within 22% distance
  let nearest = -1;
  let bestDist = 22;
  for (const z of mapped) {
    const cx = z.x + z.w / 2;
    const cy = z.y + z.h / 2;
    const d = Math.hypot(px - cx, py - cy);
    if (d < bestDist) {
      bestDist = d;
      nearest = z.idx;
    }
  }
  return nearest;
}

function explainDiagramZone(visual, item, idx) {
  if (!item) return;
  const isEn = byId("language")?.value === "en";
  const label = String(item.label || t("Partie " + (idx + 1), "Part " + (idx + 1))).trim();
  const detail = String(item.detail || "").trim();
  const vTitle = String(visual?.title || t("ce schéma", "this diagram")).trim();
  const customPrompt = isEn
    ? `In the diagram "${vTitle}", the student clicked on the section "${label}"${detail ? ` (${detail})` : ""}. Re-explain ONLY this specific part of the diagram very clearly in simple words, with a concrete real-world example, and explain how it fits into the overall picture.`
    : `Dans le schéma « ${vTitle} », l’élève vient de cliquer sur la partie « ${label} »${detail ? ` (${detail})` : ""}. Réexplique très clairement uniquement cette partie du schéma avec des mots simples et un exemple concret, puis indique son rôle dans l’ensemble.`;
  const customNotice = isEn
    ? `🎯 Professor is explaining diagram section: ${label}…`
    : `🎯 Le professeur réexplique la zone du schéma : ${label}…`;
  return explainSelectedPassage(`${label}${detail ? " — " + detail : ""}`, {
    exampleOnly: false,
    customPrompt,
    customNotice,
    fullscreenVisual: visual,
    fullscreenZoneIdx: idx,
    preserveLessonSeq: true,
  });
}

async function presentFullscreenVisual(visual, {isIllustration = true, narration = "", language = byId("language")?.value || "fr", autoExplain = true, keepOpen = false, initialZoneIdx = -1, initialCaption = ""} = {}) {
  if (!visual) return false;
  const stage = byId("fullscreenVisualStage");
  const frame = byId("fsVisualFrame");
  const body = byId("fsVisualBody");
  const titleEl = byId("fsVisualTitle");
  const capEl = byId("fsVisualCaption");
  const pauseBtn = byId("fsVisualPauseBtn");
  if (!stage || !frame || !body) {
    showReaderVisual(visual, isIllustration);
    return false;
  }
  showReaderVisual(visual, isIllustration);
  const el = isIllustration ? renderIllustration(visual) : renderVisual(visual);
  el.classList.remove("lesson-visual", "lesson-illustration");
  el.classList.add("fs-rendered-visual");

  // Wrap canvas/visual in a relative stage that tightly hugs the rendered canvas pixels
  const items = Array.isArray(visual.items) ? visual.items.slice(0, 6) : [];
  const canvasEl = el.querySelector("canvas");
  let spotlightEl = null;
  let spotlightTagEl = null;
  let pillBtns = [];
  let svgZones = null;
  let currentZoneIdx = -1;

  const getActiveZones = () => {
    if (canvasEl && canvasEl._showingAiImage === false && Array.isArray(canvasEl._zoneBoxes) && canvasEl._zoneBoxes.length) {
      return canvasEl._zoneBoxes;
    }
    if (Array.isArray(svgZones) && svgZones.length) return svgZones;
    if (canvasEl && Array.isArray(canvasEl._zoneBoxes) && canvasEl._zoneBoxes.length) {
      return canvasEl._zoneBoxes;
    }
    return computeFallbackVisualZones(items.length);
  };

  if (canvasEl && items.length > 0) {
    // Unwrap inline interactive wrapper if present so fullscreen owns the single clean spotlight wrap
    const oldWrap = canvasEl.closest(".interactive-diagram-wrap");
    const stageWrap = node("div", undefined, "fs-canvas-spotlight-wrap");
    if (oldWrap) {
      oldWrap.parentNode.insertBefore(stageWrap, oldWrap);
      stageWrap.append(canvasEl);
      oldWrap.remove();
    } else {
      canvasEl.parentNode.insertBefore(stageWrap, canvasEl);
      stageWrap.append(canvasEl);
    }
    canvasEl.classList.add("is-interactive-canvas");
    canvasEl._fsInteractiveActive = true;
    const hoverEl = node("div", undefined, "visual-zone-hover");
    hoverEl.hidden = true;
    hoverEl.setAttribute("aria-hidden", "true");
    const hoverTag = node("span", "", "visual-zone-hover-tag");
    hoverEl.append(hoverTag);
    stageWrap.append(hoverEl);

    spotlightEl = node("div", undefined, "visual-zone-spotlight");
    spotlightEl.hidden = true;
    spotlightEl.setAttribute("aria-hidden", "true");
    spotlightTagEl = node("span", "", "visual-zone-tag");
    spotlightEl.append(spotlightTagEl);
    stageWrap.append(spotlightEl);

    canvasEl.addEventListener("mousemove", event => {
      const zones = getActiveZones();
      const hit = hitTestDiagramZone(canvasEl, zones, event.clientX, event.clientY);
      if (hit < 0 || !items[hit]) {
        hoverEl.hidden = true;
        return;
      }
      const z = mapZoneToCanvasContent(zones[hit], canvasEl._contentRect);
      hoverEl.hidden = false;
      hoverEl.style.left = z.x.toFixed(2) + "%";
      hoverEl.style.top = z.y.toFixed(2) + "%";
      hoverEl.style.width = z.w.toFixed(2) + "%";
      hoverEl.style.height = z.h.toFixed(2) + "%";
      hoverTag.textContent = t(`💬 Cliquer pour réexpliquer : ${(items[hit].label || "").slice(0, 34)}`, `💬 Click to explain: ${(items[hit].label || "").slice(0, 34)}`);
      hoverTag.classList.toggle("tag-inside", z.y < 8.5);
    });
    canvasEl.addEventListener("mouseleave", () => { hoverEl.hidden = true; });
    canvasEl.addEventListener("click", event => {
      const zones = getActiveZones();
      const hit = hitTestDiagramZone(canvasEl, zones, event.clientX, event.clientY);
      if (hit < 0 || !items[hit]) return;
      event.stopPropagation();
      hoverEl.hidden = true;
      focusVisualZone(hit);
      void explainDiagramZone(visual, items[hit], hit);
    });

    const pillsRow = node("div", undefined, "fs-visual-zone-pills");
    pillBtns = items.map((item, idx) => {
      const b = button(`${idx + 1}. ${(item.label || t("Point " + (idx + 1), "Point " + (idx + 1))).slice(0, 34)}`, () => {
        focusVisualZone(idx);
        void explainDiagramZone(visual, item, idx);
      });
      b.className = "fs-zone-pill";
      b.title = t("Cliquer pour illuminer et faire réexpliquer cette partie", "Click to highlight and have the professor explain this part");
      return b;
    });
    pillsRow.append(...pillBtns);
    el.append(pillsRow);
  }

  const focusVisualZone = idx => {
    const zones = getActiveZones();
    if (!spotlightEl || !zones.length) return;
    const safeIdx = Math.max(0, Math.min(zones.length - 1, idx));
    currentZoneIdx = safeIdx;
    const rawZone = zones[safeIdx];
    const z = mapZoneToCanvasContent(rawZone, canvasEl?._contentRect);
    spotlightEl.hidden = false;
    spotlightEl.classList.remove("is-complete");
    spotlightEl.style.left = z.x.toFixed(2) + "%";
    spotlightEl.style.top = z.y.toFixed(2) + "%";
    spotlightEl.style.width = z.w.toFixed(2) + "%";
    spotlightEl.style.height = z.h.toFixed(2) + "%";
    if (spotlightTagEl && items[safeIdx]) {
      spotlightTagEl.textContent = `🎯 ${safeIdx + 1}/${items.length} · ${(items[safeIdx].label || "").slice(0, 42)}`;
      spotlightTagEl.classList.toggle("tag-inside", z.y < 8.5);
    }
    pillBtns.forEach((btn, i) => btn.classList.toggle("is-active", i === safeIdx));
  };

  if (canvasEl) {
    canvasEl.addEventListener("canvascontentready", () => {
      if (currentZoneIdx >= 0) focusVisualZone(currentZoneIdx);
    });
    canvasEl.addEventListener("visualmodechange", () => {
      if (currentZoneIdx >= 0) focusVisualZone(currentZoneIdx);
    });
  }

  body.replaceChildren(el);
  if (titleEl) titleEl.textContent = visual.title || t("Illustration du cours", "Course illustration");
  const customNarration = (narration && narration.trim()) || "";
  const narrationSegments = customNarration ? null : buildVisualNarrationSegments(visual, language);
  const speakText = customNarration || narrationSegments.map(s => s.text).join(" ");
  if (capEl) capEl.textContent = initialCaption || speakText;
  if (pauseBtn) pauseBtn.textContent = t("⏸ Pause", "⏸ Pause");
  if (!autoExplain && !keepOpen) {
    return false;
  }
  stage.hidden = false;
  frame.classList.add("is-illuminated");

  // Detect exact SVG card bounding boxes asynchronously (instant on loopback)
  if (visual.image_url && /\.svg(?:$|\?)/i.test(visual.image_url)) {
    svgZones = await detectSvgZonesForItems(visual.image_url, items);
  }
  if (initialZoneIdx >= 0 && items.length) {
    focusVisualZone(initialZoneIdx);
  }

  const cards = [...body.querySelectorAll(".concept-card, .visual-items li, .bar-row")];
  let closedManually = false;
  fullscreenVisualCloser = () => { closedManually = true; };

  if (!autoExplain || !speakText) {
    if (!keepOpen) closeFullscreenVisual({stopAudio: false});
    return true;
  }

  // Precompute keyword document frequency for smart fallback when custom narration is used
  const kwFreq = new Map();
  const itemKws = items.map(it => {
    const uniq = [...new Set([...extractZoneKeywords(it.label), ...extractZoneKeywords(it.detail)])];
    uniq.forEach(kw => kwFreq.set(kw, (kwFreq.get(kw) || 0) + 1));
    return {labelKws: extractZoneKeywords(it.label), detailKws: extractZoneKeywords(it.detail)};
  });

  try {
    const audioStatus = byId("tutorAudioStatus");
    const completed = await play(
      {
        text: speakText,
        segments: narrationSegments,
        language,
        continuous: false,
        oneSentenceClips: true,
        mount: byId("tutorAudio"),
        audioStatus,
      },
      (clipText, clipIdx, totalClips, _allClips, _timing, meta) => {
        if (closedManually || stage.hidden) return;
        frame.classList.add("is-illuminated");
        if (capEl && clipText) capEl.textContent = clipText;
        let targetIdx = -1;
        if (meta && meta.phase === "outro") {
          if (spotlightEl) spotlightEl.classList.add("is-complete");
          pillBtns.forEach(btn => btn.classList.remove("is-active"));
          cards.forEach(c => c.classList.remove("is-highlighted-item"));
          return;
        }
        if (meta && Number.isInteger(meta.zoneIdx) && meta.zoneIdx >= 0 && items.length) {
          // Deterministic lockstep sync: each narration segment explicitly names its visual zone!
          targetIdx = Math.max(0, Math.min(items.length - 1, meta.zoneIdx));
        } else if (items.length) {
          // Smart fallback for custom free-text narration: distinctive keyword matching + monotonic progression
          const normClip = String(clipText || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
          let bestScore = 0;
          items.forEach((_, idx) => {
            const {labelKws, detailKws} = itemKws[idx] || {labelKws: [], detailKws: []};
            let score = 0;
            for (const kw of labelKws) {
              if (normClip.includes(kw)) score += 3 / (kwFreq.get(kw) || 1);
            }
            for (const kw of detailKws) {
              if (normClip.includes(kw)) score += 1 / (kwFreq.get(kw) || 1);
            }
            if (score > 0 && idx >= Math.max(0, currentZoneIdx)) score += 0.25;
            if (score > bestScore) {
              bestScore = score;
              targetIdx = idx;
            }
          });
          if (targetIdx < 0) {
            targetIdx = Math.min(items.length - 1, Math.floor((clipIdx / Math.max(1, totalClips)) * items.length));
          }
        }
        if (targetIdx >= 0) {
          focusVisualZone(targetIdx);
          if (cards.length) {
            const cardIdx = Math.max(0, Math.min(cards.length - 1, targetIdx));
            cards.forEach((c, i) => c.classList.toggle("is-highlighted-item", i === cardIdx));
          }
        }
      }
    );
    if (spotlightEl) spotlightEl.classList.add("is-complete");
    if (!closedManually && !stage.hidden) {
      await new Promise(resolve => setTimeout(resolve, completed ? 900 : 120));
      closeFullscreenVisual({stopAudio: false});
    }
    return completed;
  } finally {
    if (!closedManually && !stage.hidden) {
      closeFullscreenVisual({stopAudio: false});
    }
  }
}

function showReaderVisual(visual, isIllustration = false) {
  const dock = byId("readerVisualDock");
  const body = byId("readerVisualBody");
  if (!dock || !body) return;
  if (!visual) {
    lastReaderVisual = null;
    dock.hidden = true;
    body.replaceChildren();
    return;
  }
  lastReaderVisual = {visual, isIllustration};
  // Owner remark (23 Dec, 04:07-04:09 UTC): during a lesson the illustration also stayed in
  // this dock, BELOW the board, after its explanation. While the board is open, the
  // illustration is shown on the board's stage only and goes away when it is explained.
  const board = byId("interactiveBoard");
  if (board && !board.hidden) {
    dock.hidden = true;
    body.replaceChildren();
    return;
  }
  if (byId("readerVisualTitle")) {
    byId("readerVisualTitle").textContent = visual.title || t("Illustration de la section expliquée", "Visual explanation of this section");
  }
  const el = isIllustration ? renderIllustration(visual) : renderVisual(visual);
  el.classList.remove("lesson-visual", "lesson-illustration");
  el.classList.add("reader-dock-visual");
  if (isIllustration) el.classList.add("reader-dock-illustration");
  body.replaceChildren(el);
  dock.classList.add("is-animated-visual");
  dock.hidden = false;
  if (!readerHighlightState.speaking) {
    dock.scrollIntoView({behavior: "smooth", block: "nearest"});
  }
}

async function displayPage(page, {fromRestore = false} = {}) {
  chapterQuestions?.abort();
  pageRequest?.abort();
  if (pageUrl) URL.revokeObjectURL(pageUrl);
  pageUrl = undefined;
  showReaderVisual(null);
  byId("pdfImage").hidden = true;
  byId("pdfText").hidden = true;
  const unitSelector = byId("learnUnits");
  const unitSource = byId("learnSource");
  unitSelector.hidden = unitSource.hidden = !preview?.units?.length;
  unitSource.removeAttribute("href");
  if (!preview) return;
  const controller = new AbortController();
  pageRequest = controller;
  const current = Math.min(preview.pages, Math.max(1, Math.trunc(Number(page)) || 1));
  const prevPageNum = Number(byId("pageNumber").value) || 0;
  if (prevPageNum && prevPageNum !== current) {
    dismissReaderQuiz();
  }
  byId("pageNumber").value = current;
  let activeOutlineIdx = -1;
  if (courseOutlineChapters.length && !guidedLesson) {
    activeOutlineIdx = Math.max(0, courseOutlineChapters.findIndex(ch => current >= ch.start && current <= ch.end));
    renderCourseRoadmap(courseOutlineChapters, activeOutlineIdx);
  }
  if (state.doc && !fromRestore) {
    persistSessionState({
      last_doc: state.doc,
      doc_id: state.doc,
      page: current,
      ...(activeOutlineIdx >= 0 ? {chapter_index: activeOutlineIdx} : {}),
    }, {immediate: true});
  }
  const unit = preview.units?.[current - 1];
  if (unit) {
    unitSelector.value = current;
    unitSelector.title = unit.title ? `${unit.title} (p. ${current})` : t("Page ", "Page ") + current;
    unitSource.href = unit.url;
    const srcText = (unit.url || "").includes("learn.microsoft.com")
      ? t("Ouvrir dans Microsoft Learn", "Open in Microsoft Learn")
      : t("Ouvrir la source officielle", "Open official source");
    const srcLbl = unitSource.querySelector(".rm-lbl");
    if (srcLbl) srcLbl.textContent = srcText;
    else unitSource.textContent = srcText;
    unitSource.title = srcText;
  }
  byId("pagePrev").disabled = current === 1;
  byId("pageNext").disabled = current === preview.pages;
  byId("readerStatus").textContent = t("Chargement de la page…", "Loading page…");
  const base = "/documents/" + state.doc;
  try {
    if (preview.original) {
      const image = await api(base + "/preview/" + current, {output: "blob", signal: controller.signal});
      if (controller.signal.aborted) return;
      pageUrl = URL.createObjectURL(image);
      byId("pdfImage").src = pageUrl;
      byId("pdfImage").alt = t("Page ", "Page ") + current;
      byId("pdfImage").hidden = false;
    } else {
      const result = await api(base + "/pages/" + current, {signal: controller.signal});
      if (controller.signal.aborted) return;
      renderReaderText(result.text);
      if (isKnowledgeCheckUnit(current, unit?.title)) {
        const kcCallout = node("div", undefined, "exam-mode-banner");
        kcCallout.append(
          node("p", t(
            "📝 Cette page est une vérification des connaissances interactive : cliquez ci-dessous pour répondre directement aux vraies questions officielles dans Professeur IA (avec correction et débriefing Avatar).",
            "📝 This page is an interactive knowledge check: click below to answer the real official questions directly inside Professeur IA (with grading and Avatar debrief)."
          )),
          (() => {
            const btn = button(t("📝 Lancer les vraies questions interactives", "📝 Start Real Interactive Questions"), () => {
              void run(() => launchInteractiveKnowledgeCheck(current, unit?.title, {announce: true}));
            });
            btn.classList.add("primary");
            return btn;
          })()
        );
        byId("pdfText").append(kcCallout);
      }
      byId("pdfText").hidden = false;
    }
    if (readerHighlightState.text || readerHighlightState.caption) {
      readerHighlightState.page = current;
      applyReaderHighlightToDom();
    } else {
      scrollReaderToTop();
    }
    byId("readerStatus").textContent = unit
      ? (String(unit.language || "").startsWith("en") && byId("language").value === "fr"
        ? "Unité en anglais. Le tuteur peut l’expliquer en français." : "")
      : preview.original ? "" :
      t("Texte enregistré. Réimportez le PDF pour afficher sa mise en page.",
        "Saved text. Reimport the PDF to view its original layout.");
  } catch (error) {
    if (!controller.signal.aborted) byId("readerStatus").textContent = error.message;
  }
}

// Same rule as learning._INTRO_TITLE: an introduction (course objectives) has no quiz.
const INTRO_CHAPTER_TITLE = /^\W*(?:#+\s*)?(?:(?:chapitre|unit[ée]|module|chapter|unit)\s*\d*\s*[:.\-–]?\s*)?(?:\d+[.)]?\s*)?(?:introduction|intro\b|pr[ée]sentation\s+(?:du\s+cours|g[ée]n[ée]rale|du\s+module)|aper[çc]u\s+du\s+cours|course\s+(?:introduction|overview)|overview\b|welcome\b|bienvenue\b)/i;
function isIntroChapterTitle(title) {
  return INTRO_CHAPTER_TITLE.test(String(title || "").trim());
}

function offerChapterQuestions(chapterSpec, sequence, standalone = false, intro = false) {
  chapterQuestions?.abort();
  const box = byId("boardUnderstanding");
  const question = byId("boardOwnAnswer");
  const ask = byId("boardCheckAnswer");
  const next = byId("boardNextScene");
  const answer = byId("boardCheckReference");
  if (!box || !window.ProfesseurBoard) return Promise.resolve(true);
  const pending = new AbortController();
  chapterQuestions = pending;
  const quizChoice = byId("boardQuizChoice");
  // Owner (23 Dec 06:17 UTC): at the end of a chapter the professor offers the quiz, the
  // learner chooses; "on continue, j'ai pas de questions" goes on to the next chapter.
  const offerQuiz = Boolean(guidedLesson && !standalone && !intro && quizChoice);
  const prompt = offerQuiz
    ? t("As-tu des questions sur le chapitre ? Si tu veux vérifier que tu as bien compris, appuie sur « Faire le quiz ». Sinon, on passe au chapitre suivant.",
        "Do you have any questions about the chapter? If you want to check that you understood, press \"Take the quiz\". Otherwise, we move on to the next chapter.")
    : t("As-tu des questions sur le chapitre ?", "Do you have any questions about the chapter?");
  byId("boardCheckQuestion").textContent = prompt;
  question.value = "";
  answer.hidden = true;
  ask.disabled = false;
  window.ProfesseurBoard.openBoard();
  box.hidden = false;
  box.scrollIntoView({block: "nearest"});
  const oldLabel=next.textContent;
  if (standalone) next.textContent=t("Fermer","Close");
  else void playTutorReply({text: prompt, language: byId("language").value});
  // Owner (23 Dec 04:08 UTC): after an introduction the course goes on to the next chapter.
  if (intro && !standalone && guidedLesson) next.textContent = t("Chapitre suivant ▶", "Next chapter ▶");
  if (offerQuiz) {
    next.textContent = t("Chapitre suivant ▶", "Next chapter ▶");
    quizChoice.hidden = false;
  }
  return new Promise(resolve => {
    if (offerQuiz) {
      quizChoice.addEventListener("click", () => {
        resolve(true);
        pending.abort();
        stopSpeaking();
      }, {once: true, signal: pending.signal});
    }
    next.addEventListener("click", () => {
      if ((intro || offerQuiz) && !standalone && guidedLesson) { void continueToNextChapter(next); return; }
      resolve(true);
      pending.abort();
      stopSpeaking();
    }, {once: true, signal: pending.signal});
    byId("boardStopBtn")?.addEventListener("click", () => pending.abort(), {once: true, signal: pending.signal});
    ask.addEventListener("click", async () => {
      const text = question.value.trim();
      if (!text || pending.signal.aborted) return;
      if (offerQuiz && wantsQuiz(text)) { quizChoice.click(); return; }
      if (wantsToMoveOn(text)) { await continueToNextChapter(next); return; }
      ask.disabled = true;
      try {
        const result = await api("/study/tutor", {
          data: {...context(), mode: "question", source_mode: "source", chapter: chapterSpec, question: text,
            session: state.session || null},
          signal: pending.signal, sendRemote: remote(),
        });
        if (pending.signal.aborted || sequence !== activeLessonSeq) return;
        state.session = result.session;
        persistSessionState({doc_id:state.doc, session_id:state.session},{immediate:true});
        answer.textContent = result.answer;
        answer.hidden = false;
        void playTutorReply({text: result.answer, language: result.language});
      } catch (error) {
        if (!pending.signal.aborted) notice(error.message);
      } finally {
        if (!pending.signal.aborted) ask.disabled = false;
      }
    }, {signal: pending.signal});
    pending.signal.addEventListener("abort", () => {
      box.hidden = true;
      if (quizChoice) quizChoice.hidden = true;
      next.textContent=oldLabel;
      if (chapterQuestions === pending) chapterQuestions = null;
      resolve(false);
    }, {once: true});
  });
}

async function launchEndOfChapterQuiz(chapterSpec, pageTitle, myLessonSeq, guide = null, preparedQuizId = null) {
  if (!state.doc || myLessonSeq !== activeLessonSeq) return false;
  if (guide && guide !== guidedLesson) return false;
  const rawPageText = (byId("pdfText")?.textContent || "").trim();
  const isBareTocOnly = preview && preview.pages > 2
    && Number(chapterSpec?.start) === 1
    && rawPageText.length < 140
    && /^(?:\d+[.\s)-]+)?(?:sommaire|table\s+des\s+mati|table\s+of\s+contents)\b/i.test(String(pageTitle || ""));
  if (isBareTocOnly) {
    notice(t("Sommaire parcouru. Cliquez sur « Continuer le cours ▶ » pour démarrer le premier chapitre.", "Table of contents reviewed. Click \"Continue course ▶\" to begin the first chapter."));
    return false;
  }
  if (activeLessonContext && activeLessonContext.seq === myLessonSeq) {
    activeLessonContext.quizLaunched = true;
  }
  const introChapter = isIntroChapterTitle(chapterSpec?.title) || isIntroChapterTitle(pageTitle);
  if (!await offerChapterQuestions(chapterSpec, myLessonSeq, false, introChapter)) return false;
  if (myLessonSeq !== activeLessonSeq || (guide && guide !== guidedLesson)) return false;
  notice(t("Préparation du quiz du chapitre…", "Preparing the chapter quiz…"));
  processingBar.start(t("📝 Préparation du quiz du chapitre…", "📝 Preparing chapter quiz…"), "quiz", 9);
  try {
    dismissedReaderQuizId = "";
    let result = preparedQuizId ? {id: preparedQuizId} : null;
    try {
      if (!result) result = await api("/study/quizzes", {data: {...context(), count: 3, chapter: chapterSpec}, sendRemote: remote()});
    } catch (remoteErr) {
      if (myLessonSeq !== activeLessonSeq) return false;
      if (remote()) {
        // Automatic fallback to local/extractive quiz generation when online AI hits quota/429/502
        result = await api("/study/quizzes", {data: {...context(), count: 3, chapter: chapterSpec}, sendRemote: false});
      } else {
        throw remoteErr;
      }
    }
    if (myLessonSeq !== activeLessonSeq || (guide && guide !== guidedLesson)) return false;
    state.quiz = result.id;
    if (guide) guide.quiz = result.id;
    await loadDashboard();
    if (myLessonSeq !== activeLessonSeq || (guide && guide !== guidedLesson)) return false;
    const createdQuiz = state.data?.quizzes.find(q => q.id === result.id) || result;
    if (createdQuiz) showChapterQuizOnBoard(createdQuiz, pageTitle || chapterSpec?.title);
    processingBar.done(t("Mini-quiz prêt", "Mini quiz ready"));
    notice(t("Mini-quiz · ", "Mini quiz · ") + (pageTitle || chapterSpec?.title || ""));
    maybeOfferCloudbenchLabForCurrentCourse({title: pageTitle || chapterSpec?.title || ""});
    if (createdQuiz) announceQuizStart(createdQuiz);
    return true;
  } catch (error) {
    processingBar.stop();
    if (myLessonSeq === activeLessonSeq) {
      notice(t("Quiz du chapitre indisponible. Tu peux passer à la suite. ", "Chapter quiz unavailable. You can continue. ") + (error?.message || ""));
    }
    return false;
  }
}

function chapterBoardSource(start, end = start) {
  const documentId = state.doc;
  if (!documentId || !preview || !start) return null;
  return {
    start,
    end: Math.min(end, preview.pages),
    loadPage: (page, signal) => api(`/documents/${documentId}/pages/${page}`, {signal}),
  };
}

function savedBoardLesson() {
  try {
    const key = preference("board-resume:" + state.doc);
    const resume = JSON.parse(sessionStorage.getItem(key) || localStorage.getItem(key) || "null");
    return resume?.documentId === state.doc ? resume : null;
  } catch {
    return null;
  }
}

function renderBoardSourceFigures(guide, chapter) {
  const disclosure = byId("boardSourceFigures");
  const list = byId("boardSourceFiguresList");
  const documentId = state.doc;
  const figures = (guide?.sourceFigures || []).filter(figure =>
    figure.page >= chapter.start && figure.page <= chapter.end);
  disclosure.open = false;
  disclosure.hidden = !figures.length;
  list.replaceChildren();
  for (const figure of figures) {
    const details = node("details");
    details.append(node("summary", `p. ${figure.page} · ${figure.caption}`));
    details.addEventListener("toggle", async () => {
      if (!details.open || details.querySelector("img") || details.dataset.loading) return;
      details.dataset.loading = "true";
      try {
        const blob = await api(`/documents/${documentId}/figures/${figure.index}`, {output: "blob"});
        if (!details.isConnected || documentId !== state.doc) return;
        const url = URL.createObjectURL(blob);
        const image = node("img");
        image.alt = figure.caption;
        image.addEventListener("load", () => URL.revokeObjectURL(url), {once: true});
        image.addEventListener("error", () => URL.revokeObjectURL(url), {once: true});
        image.src = url;
        details.append(image);
      } catch {
        notice(t("La figure du support est indisponible.", "The source figure is unavailable."));
      } finally {
        delete details.dataset.loading;
      }
    });
    list.append(details);
  }
}

function renderBoardSourceTables(guide, chapter) {
  const disclosure = byId("boardSourceTables");
  const list = byId("boardSourceTablesList");
  const tables = (guide?.sourceTables || []).filter(table =>
    table.page >= chapter.start && table.page <= chapter.end);
  disclosure.open = false;
  disclosure.hidden = !tables.length;
  list.replaceChildren();
  for (const {rows, page} of tables) {
    const table = node("table");
    table.append(node("caption", t("Tableau du support", "Source table") + " · p. " + page));
    const head = node("thead");
    const headings = node("tr");
    for (const label of rows[0]) {
      const cell = node("th", label);
      cell.scope = "col";
      headings.append(cell);
    }
    head.append(headings);
    const body = node("tbody");
    for (const values of rows.slice(1)) {
      const row = node("tr");
      row.append(...values.map(value => node("td", value)));
      body.append(row);
    }
    table.append(head, body);
    const frame = node("div", undefined, "board-source-table-scroll");
    frame.append(table);
    list.append(frame);
  }
}

function sourceFigureReferences(text) {
  return [...String(text || "").matchAll(/\b(?:figure|fig\.?|schéma|diagram)\s+(\d+(?:[-–.]\d+)*)\b/giu)]
    .map(match => match[1].replace(/[.–]/g, "-"));
}

function activateNarrationFigures(answer, figures, documentId) {
  const panel = byId("interactiveBoard");
  const frame = byId("boardNarrationFigure");
  const image = byId("boardNarrationFigureImage");
  const caption = byId("boardNarrationFigureCaption");
  const references = new Map();
  for (const figure of figures) {
    const [reference] = sourceFigureReferences(figure.caption);
    if (!reference || !Number.isInteger(figure.index)) continue;
    const candidates = references.get(reference) || [];
    candidates.push(figure);
    references.set(reference, candidates);
  }
  const resolve = text => sourceFigureReferences(text)
    .map(reference => references.get(reference))
    .find(candidates => candidates?.length === 1)?.[0];
  const pending = new AbortController();
  const resources = new Map();
  let activeFigure = null;
  const load = figure => {
    if (!resources.has(figure.index)) {
      resources.set(figure.index, api(`/documents/${documentId}/figures/${figure.index}`, {
        output: "blob", signal: pending.signal,
      }).then(blob => pending.signal.aborted ? null : URL.createObjectURL(blob)).catch(() => null));
    }
    return resources.get(figure.index);
  };
  frame.hidden = true;
  for (const reference of new Set(sourceFigureReferences(answer))) {
    const candidates = references.get(reference);
    if (candidates?.length === 1) void load(candidates[0]);
  }
  panel.addEventListener("board-narration-clip", async ({detail}) => {
    const figure = resolve(detail?.text);
    if (!figure || activeFigure === figure.index) return;
    activeFigure = figure.index;
    const url = await load(figure);
    if (!url || pending.signal.aborted || state.doc !== documentId || activeFigure !== figure.index) return;
    image.alt = figure.caption;
    image.src = url;
    caption.textContent = `${figure.caption} · p. ${figure.page}`;
    frame.hidden = false;
  }, {signal: pending.signal});
  return () => {
    pending.abort();
    frame.hidden = true;
    image.removeAttribute("src");
    for (const resource of resources.values()) {
      void resource.then(url => { if (url) URL.revokeObjectURL(url); });
    }
  };
}

let disposeNarrationFigures = null;
let activeBoardCheckpoint = null;

function playBoardLesson(options, page, endPage = page, startScene = 0, startStep = 0) {
  const board = window.ProfesseurBoard;
  if (!board) return null;
  const key = preference("board-resume:" + state.doc);
  const saved = {title: options.title, answer: options.answer, visual: options.visual, composition: options.composition, language: options.language,
    page, endPage, scene: startScene, step: startStep, documentId: state.doc,
    lessonSegments: options.lessonSegments || [],
    preparedQuizId: options.preparedQuizId || null,
    sourceFigures: options.sourceFigures || [], id: crypto.randomUUID()};
  const persist = () => {
    try {
      localStorage.setItem(key, JSON.stringify(saved));
      sessionStorage.removeItem(key);
    } catch { try { sessionStorage.setItem(key, JSON.stringify(saved)); } catch {} }
  };
  persist();
  activeBoardCheckpoint = saved;
  const listener = new AbortController();
  byId("interactiveBoard").addEventListener("board-narration-clip", ({detail}) => {
    if (activeBoardCheckpoint !== saved || !Number.isInteger(detail?.step) || detail.step < 0) return;
    if (saved.step !== detail.step) {
      saved.step = detail.step;
      persist();
    }
  }, {signal: listener.signal});
  disposeNarrationFigures?.();
  const dispose = activateNarrationFigures(saved.answer, saved.sourceFigures, state.doc);
  disposeNarrationFigures = dispose;
  const playback = board.narrateCourse({
    ...options, source: chapterBoardSource(page, endPage), startScene, startStep,
    onScene: scene => {
      if (saved.scene !== scene) saved.step = 0;
      saved.scene = scene;
      persist();
    },
  });
  const disposeIfCurrent = () => {
    listener.abort();
    if (activeBoardCheckpoint === saved) activeBoardCheckpoint = null;
    if (disposeNarrationFigures === dispose) {
      dispose();
      disposeNarrationFigures = null;
    }
  };
  if (playback == null) {
    disposeIfCurrent();
    return playback;
  }
  return Promise.resolve(playback).then(completed => {
    if (completed) {
      try {
        for (const cache of [sessionStorage,localStorage]) {
          if (JSON.parse(cache.getItem(key) || "null")?.id === saved.id) cache.removeItem(key);
        }
      } catch {}
    }
    return completed;
  }).finally(disposeIfCurrent);
}

function lessonWithBoardPrompt(prompt) {
  return prompt + "\n\n" + t(
    "Enseigne en t’appuyant sur le tableau. Couvre dans leur ordre les notions et les exemples importants du passage demandé. Consacre un court paragraphe à chaque notion avec son intitulé en gras. Dans un processus, indique le trajet des éléments entre chaque acteur dans l’ordre. Dans une comparaison, donne un cas concret de chaque côté. Introduis les exemples par « Par exemple » et raconte le cas lui-même. Reste fidèle au support.",
    "Teach using the board. Cover the important concepts and examples from the requested passage in order. Give each concept a short paragraph with a bold heading. In a process, describe what moves between each actor in order. In a comparison, give one concrete case on each side. Introduce examples with “For example” and describe what actually happens. Stay faithful to the source."
  );
}

async function teachPageNow(targetPage, myLessonSeq) {
  if (!preview || !state.doc || myLessonSeq !== activeLessonSeq) return;
  activeLessonRunning = true;
  try {
    const chapters = guidedLesson?.chapters?.length ? guidedLesson.chapters : courseOutlineChapters;
    const matchedIdx = chapters.findIndex(ch => targetPage >= ch.start && targetPage <= ch.end);
    const matchedCh = matchedIdx >= 0 ? chapters[matchedIdx] : null;
    if (guidedLesson) {
      const targetIdx = matchedIdx >= 0 ? matchedIdx : lessonStart(guidedLesson.chapters, targetPage).index;
      guidedLesson.index = Math.max(0, Math.min(guidedLesson.chapters.length - 1, targetIdx));
      guidedLesson.firstPage = targetPage;
      guidedLesson.quiz = "";
      renderCourseRoadmap(guidedLesson.chapters, guidedLesson.index);
    }
    const pageTitle = preview.units?.[targetPage - 1]?.title
      || matchedCh?.title
      || t("Page " + targetPage, "Page " + targetPage);
    scrollReaderToTop();

    // If the newly navigated page is an interactive Knowledge Check, launch the real official questions!
    if (isKnowledgeCheckUnit(targetPage, pageTitle)) {
      await launchInteractiveKnowledgeCheck(targetPage, pageTitle, {announce: true, guide: guidedLesson || null});
      return;
    }

    const lang = byId("language")?.value || "fr";
    const transitionBrief = buildChapterTransitionBriefing(pageTitle, targetPage, lang);
    const label = t(
      `📖 Page ${targetPage} — le professeur explique « ${pageTitle} »…`,
      `📖 Page ${targetPage} — professor is explaining "${pageTitle}"…`
    );
    notice(label);
    processingBar.start(label, "lesson", 10);

    const chapterSpec = {start: targetPage, end: targetPage, title: pageTitle};
    activeLessonContext = {
      seq: myLessonSeq,
      chapterSpec,
      page: targetPage,
      title: pageTitle,
      language: lang,
      guide: guidedLesson || null,
      visual: null,
      isIllustration: false,
      fullSpoken: "",
      quizLaunched: false,
    };
    const prompt = lessonWithBoardPrompt(t(
      "Explique uniquement cette page du cours en mots simples, avec un exemple concret : ",
      "Explain only this page of the course in plain language, with a concrete example: "
    ) + pageTitle);

    let audio;
    let boardPlayback;
    let lessonReply = null;
    const onReply = reply => {
      if (myLessonSeq !== activeLessonSeq) return;
      const fullSpoken = transitionBrief ? `${transitionBrief}\n\n${reply.answer}` : reply.answer;
      if (activeLessonContext && activeLessonContext.seq === myLessonSeq) {
        activeLessonContext.fullSpoken = fullSpoken;
        activeLessonContext.language = reply.language || lang;
      }
      boardPlayback = playBoardLesson({
        title: pageTitle, answer: reply.answer, visual: reply.visual, composition: reply.composition, lessonSegments: reply.lesson_segments, prefix: transitionBrief, language: reply.language || lang,
      }, targetPage);
      audio = boardPlayback ?? playTutorReply({text: fullSpoken, language: reply.language || lang});
    };

    try {
      lessonReply = await sendTutor("lesson", prompt, [targetPage], false, false, false, undefined, false, onReply, chapterSpec, true);
    } catch {
      if (myLessonSeq !== activeLessonSeq) return;
      // Automatic fallback to local AI if online provider fails (502/503/429)
      lessonReply = await sendTutor("lesson", prompt, [targetPage], false, true, false, undefined, false, onReply, chapterSpec, true);
    }
    if (myLessonSeq !== activeLessonSeq) return;
    if (activeLessonContext && activeLessonContext.seq === myLessonSeq && lessonReply?.visual) {
      activeLessonContext.visual = lessonReply.visual;
      activeLessonContext.isIllustration = Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars");
    }
    processingBar.done(t("Leçon prête", "Lesson ready"));

    const completedText = await audio;
    if (boardPlayback && completedText !== true) return;
    if (myLessonSeq !== activeLessonSeq) return;
    rememberExplainedChapter(pageTitle, targetPage, lessonReply);

    if (!boardPlayback && lessonReply?.visual) {
      showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
      if (completedText) {
        await presentFullscreenVisual(lessonReply.visual, {
          isIllustration: Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"),
          language: lessonReply.language || lang,
          autoExplain: true,
        });
        if (myLessonSeq !== activeLessonSeq) return;
        showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
      }
    }

    await launchEndOfChapterQuiz(chapterSpec, pageTitle, myLessonSeq, guidedLesson || null);
  } catch (error) {
    processingBar.stop();
    if (myLessonSeq === activeLessonSeq) {
      notice(error?.message || t("Impossible de lancer l’explication de cette page.", "Could not start explaining this page."));
    }
  } finally {
    if (myLessonSeq === activeLessonSeq) {
      activeLessonRunning = false;
      if (activeLessonContext?.seq === myLessonSeq) activeLessonContext = null;
    }
  }
}

async function navigateReaderPage(targetPage, {forceTeach = false} = {}) {
  if (!preview) return;
  const nextP = Math.min(preview.pages, Math.max(1, Math.trunc(Number(targetPage)) || 1));
  const wasTeaching = Boolean(
    forceTeach
    || activeLessonRunning
    || conversationLesson
    || state.speech
    || (player && !player.paused && !player.ended)
    || readerHighlightState.speaking
    || !byId("fullscreenVisualStage")?.hidden
    || guidedLesson
  );
  const mySeq = ++activeLessonSeq;
  ++passageExplainSeq;
  activeLessonRunning = false;
  stopConversationLesson();
  stopSpeaking();
  closeFullscreenVisual({stopAudio: false});
  dismissReaderQuiz();
  clearReaderHighlight();
  showReaderVisual(null);
  await displayPage(nextP);
  if (mySeq !== activeLessonSeq) return;
  if (wasTeaching) {
    await teachPageNow(nextP, mySeq);
  }
}

byId("toggleReader").addEventListener("click", () => {
  // Owner 27 Dec 2026: from the wide studios (Fiches, Résumé, Audio, Notes), « Vue document »
  // brings back the main view: the teacher with the document beside it.
  if (document.querySelector("main")?.classList.contains("studio-layout")) {
    showPanel("tutor");
    if (preview) readerLayout(true);
    return;
  }
  if (preview) readerLayout(byId("reader").hidden);
});
byId("pagePrev").addEventListener("click", () => void navigateReaderPage(Number(byId("pageNumber").value) - 1));
byId("pageNext").addEventListener("click", () => void navigateReaderPage(Number(byId("pageNumber").value) + 1));
byId("pageNumber").addEventListener("change", () => void navigateReaderPage(byId("pageNumber").value));
byId("pdfZoom").addEventListener("change", () => {
  const zoom = byId("pdfZoom").value;
  byId("pdfImage").dataset.zoom = zoom === "fit" ? "" : zoom.split(" ")[0];
});
let timerStarted = null;
let timerInterval;
byId("studyTimer").addEventListener("click", () => {
  const timer = byId("studyTimer");
  const timerLbl = timer.querySelector(".rm-lbl");
  const elapsed = byId("studyElapsed");
  if (timerStarted !== null) {
    clearInterval(timerInterval);
    timerStarted = null;
    const label = t("Démarrer le minuteur", "Start timer");
    if (timerLbl) timerLbl.textContent = label; else timer.textContent = label;
    timer.title = label;
    return;
  }
  timerStarted = performance.now();
  const updateTimer = () => {
    const seconds = Math.floor((performance.now() - timerStarted) / 1000);
    elapsed.textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  };
  updateTimer();
  elapsed.hidden = false;
  const stopLabel = t("Arrêter le minuteur", "Stop timer");
  if (timerLbl) timerLbl.textContent = stopLabel; else timer.textContent = stopLabel;
  timer.title = stopLabel;
  timerInterval = setInterval(updateTimer, 250);
});
bind("readerFind", async () => {
  const field = byId("readerQuery");
  const matches = byId("readerMatches");
  const {pages} = await api("/documents/" + requireDoc() + "/find?q=" + encodeURIComponent(field.value.trim()));
  matches.replaceChildren(...pages.map(page => new Option(t("Page ", "Page ") + page, page)));
  matches.hidden = !pages.length;
  if (pages.length) await displayPage(pages[0]);
  else byId("readerStatus").textContent = t("Aucun résultat.", "No matches.");
}, "submit");
byId("readerMatches").addEventListener("change", () => displayPage(byId("readerMatches").value));
byId("pdfDownload").addEventListener("click", () => run(async () => {
  const name = byId("documents").selectedOptions[0].textContent;
  download(await api("/documents/" + requireDoc() + "/pdf", {output: "blob"}), name);
}));
async function loadDocument() {
  ++activeLessonSeq;
  activeLessonRunning = false;
  guidedLesson = null;
  quizChapters = [];
  loadingQuizChapters = undefined;
  chapterQuizIds.clear();
  renderQuizChapters();
  endVoiceConversation();
  stopSpeaking();
  state.doc = byId("documents").value;
  window.ProfesseurBoard?.refreshContext();
  state.session = "";
  state.quiz = "";
  state.noteId = "";
  state.figuresDoc = "";
  state.figures = [];
  clearReaderHighlight();
  showReaderVisual(null);
  dismissReaderQuiz();
  dismissedReaderQuizId = "";
  lastExplainedChapter = null;
  if (byId("pdfFiguresBox")) byId("pdfFiguresBox").hidden = true;
  if (byId("pdfFiguresGrid")) byId("pdfFiguresGrid").replaceChildren();
  byId("sourceMeta").textContent = state.doc ? byId("documents").selectedOptions[0].textContent :
    t("Importez un support pour commencer.", "Import a source to get started.");
  byId("question").value = "";
  preview = null;
  byId("readerFind").reset();
  byId("readerMatches").hidden = true;
  void displayPage(1);
  readerLayout(false);
  byId("toggleReader").hidden = !state.doc;
  await loadDashboard();
  if (state.doc) {
    const docSaved = getSavedDocState(state.doc);
    if (docSaved.session_id && (state.data?.sessions || []).some(s => s.id === docSaved.session_id)) {
      state.session = docSaved.session_id;
      optionList(byId("sessions"), [["", t("Nouvelle conversation", "New conversation")],
        ...(state.data.sessions || []).map(s => [s.id, s.turns[0].question.slice(0, 60)])], state.session);
      showConversation(state.data.sessions.find(s => s.id === state.session)?.turns || []);
    }
    preview = await api("/documents/" + state.doc + "/preview");
    byId("pageNumber").max = preview.pages;
    byId("pageTotal").textContent = "/ " + preview.pages;
    const restoredPage = Math.min(preview.pages, Math.max(1, Math.trunc(Number(docSaved.page) || 1)));
    optionList(byId("learnUnits"), (preview.units || []).map((unit, index) =>
      [String(index + 1), unit.title]), String(restoredPage));
    byId("pdfDownload").hidden = !preview.original;
    byId("pdfZoom").disabled = !preview.original;
    readerLayout(true);
    persistSessionState({last_doc: state.doc, doc_id: state.doc, page: restoredPage}, {immediate: true});
    void displayPage(restoredPage, {fromRestore: true});
    const savedLesson=savedBoardLesson();
    if (savedLesson?.answer && !savedLesson.closed && savedLesson.page===restoredPage && savedLesson.step>=0 && savedLesson.documentId===state.doc && !activeLessonRunning) {
      window.ProfesseurBoard?.narrateCourse({...savedLesson,autoplay:false,startScene:savedLesson.scene,startStep:savedLesson.step});
      window.ProfesseurBoard?.applyProgress(savedLesson.step,1);
    }
    void loadCourseOutlineSommaire();
    void loadQuizChapters();
    if (!byId("cards").hidden) void loadPdfFigures();
  }
}

async function loadDashboard() {
  state.data = state.doc ? await api("/study/" + state.doc) : null;
  const {sessions = [], quizzes = [], cards = [], podcasts = [], notes = [], progress} = state.data || {};
  optionList(byId("sessions"), [["", t("Nouvelle conversation", "New conversation")],
    ...sessions.map(s => [s.id, s.turns[0].question.slice(0, 60)])], state.session);
  optionList(byId("quizHistory"), [["", t("Historique des quiz", "Quiz history")],
    ...quizzes.map(q => [q.id, (q.exam ? t("Examen", "Exam") : "Quiz") + " · " +
      new Date(q.date).toLocaleString(document.documentElement.lang)])], state.quiz);
  showConversation(sessions.find(s => s.id === state.session)?.turns || []);
  showQuiz(quizzes.find(q => q.id === state.quiz));
  showCards(cards);
  showPodcasts(podcasts);
  showNotes(notes, cards);
  showProgress(progress);
  showStudyAids(sessions);
}

function renderMindmap(visual, expanded = false, {onDelete = null} = {}) {
  const frame = node("div", undefined, "mindmap-frame");
  const toolbar = node("div", undefined, "mindmap-tools");
  const viewport = node("div", undefined, "mindmap-viewport");
  viewport.tabIndex = 0;
  viewport.setAttribute("aria-label", t("Zone de défilement de la carte", "Mind map scroll area"));
  const tree = node("div", undefined, "mindmap-tree");
  const root = node("h3", undefined, "mindmap-root");
  const constellation = node("span", undefined, "mindmap-constellation");
  constellation.setAttribute("aria-hidden", "true");
  for (const _ of visual.items) constellation.append(node("span", undefined, "mindmap-orbit-node"));
  root.append(constellation, node("span", visual.title));
  const left = node("ul", undefined, "mindmap-branches mindmap-left");
  const right = node("ul", undefined, "mindmap-branches mindmap-right");
  const sizes = [50, 60, 75, 100, 125, 150, 200, 250];
  const zoomValue = node("output");
  zoomValue.setAttribute("aria-label", t("Niveau de zoom", "Zoom level"));
  let zoom = sizes.indexOf(100);
  const smaller = button("−", () => setZoom(zoom - 1));
  const larger = button("+", () => setZoom(zoom + 1));
  smaller.setAttribute("aria-label", t("Réduire le zoom", "Zoom out"));
  larger.setAttribute("aria-label", t("Augmenter le zoom", "Zoom in"));

  let zoomCanvas = null;  // set once the drawing exists (declared later in this function)
  function setZoom(index) {
    zoom = Math.min(sizes.length - 1, Math.max(0, index));
    tree.dataset.zoom = sizes[zoom];
    // Owner (23 Dec 07:00 UTC): "augmente un peu la police" — zoom enlarges the drawing too.
    if (zoomCanvas) zoomCanvas.style.width = sizes[zoom] + "%";
    zoomValue.textContent = sizes[zoom] + " %";
    smaller.disabled = zoom === 0;
    larger.disabled = zoom === sizes.length - 1;
  }
  setZoom(zoom);
  toolbar.append(smaller, zoomValue, larger);
  if (!expanded) {
    const expand = button(t("Agrandir", "Expand"), () => {
      const dialogDelete = onDelete
        ? async () => {
            const deleted = await onDelete();
            if (deleted) byId("mindmapDialog")?.close();
            return deleted;
          }
        : null;
      byId("mindmapDialogBody").replaceChildren(renderMindmap(visual, true, {onDelete: dialogDelete}));
      byId("mindmapDialog").showModal();
    });
    expand.classList.add("mindmap-window", "mindmap-maximize");
    toolbar.append(expand);
  }
  const branchDetails = [];
  // Owner (27 Dec): the old left/right tree under the drawing was squeezed and hard to read.
  // The drawing above already shows the map, so below it each step is a readable card, in order.
  const stepCards = node("ul", undefined, "mindmap-branches mindmap-step-cards");
  const symbols = [
    [/stockage|storage|blob|disque|disk/, "storage"],
    [/permission|identit|security|sécurit|rôle|role/, "security"],
    [/réseau|network|connexion|subnet/, "network"],
    [/virtual|serveur|server|calcul|compute/, "compute"],
    [/base de données|database|sql/, "database"],
  ];
  visual.items.forEach((item, index) => {
    const branch = node("li");
    const detail = node("details");
    const heading = node("summary");
    const icon = node("span", undefined, "mindmap-node-icon");
    const label = item.label.toLowerCase();
    icon.dataset.icon = symbols.find(([pattern]) => pattern.test(label))?.[1] || "topic";
    icon.setAttribute("aria-hidden", "true");
    if (item.step) {
      const badge = node("span", t("Étape ", "Step ") + item.step, "mindmap-step-badge");
      heading.append(badge);
    }
    heading.append(icon, node("span", item.label, "mindmap-node-label"));
    detail.append(heading, node("p", item.detail));
    if ((item.children || []).length) {
      const list = node("ul", undefined, "mindmap-notions");
      for (const child of item.children) {
        const li = node("li");
        li.append(node("strong", child.label));
        if (child.detail) li.append(document.createTextNode(" — " + child.detail));
        list.append(li);
      }
      detail.append(list);
    }
    if (item.example) {
      const example = node("p", undefined, "mindmap-example");
      example.append(node("strong", t("Exemple du cours : ", "Course example: ")), document.createTextNode(item.example));
      detail.append(example);
    }
    if ((item.keywords || []).length) {
      const chips = node("p", undefined, "mindmap-keywords");
      for (const word of item.keywords) chips.append(node("span", word));
      detail.append(chips);
    }
    detail.append(sourceButtons([item.page || visual.page]));
    branch.append(detail);
    stepCards.append(branch);
    branchDetails.push(detail);
  });
  const toggleAll = button(t("Tout déplier", "Expand all"), () => {
    const expand = branchDetails.some(detail => !detail.open);
    branchDetails.forEach(detail => { detail.open = expand; });
    updateToggle();
  });
  function updateToggle() {
    toggleAll.textContent = branchDetails.every(detail => detail.open) ?
      t("Tout replier", "Collapse all") : t("Tout déplier", "Expand all");
  }
  branchDetails.forEach(detail => detail.addEventListener("toggle", updateToggle));
  toolbar.append(toggleAll);
  if (typeof onDelete === "function") {
    const delBtn = button(t("Supprimer", "Delete"), () => {
      void run(async () => { await onDelete(); });
    });
    delBtn.className = "danger mindmap-delete-btn";
    delBtn.title = t("Supprimer cette carte mentale", "Delete this mind map");
    toolbar.append(delBtn);
  }
  const visualCanvas = node("canvas", undefined, "mindmap-visual-canvas");
  visualCanvas.setAttribute("role", "img");
  visualCanvas.setAttribute("aria-label", visual.title);
  drawIllustratedMindmap(visualCanvas, visual);
  const saveMapPng = button(t("Télécharger la carte PNG", "Download map PNG"), () => {
    visualCanvas.toBlob(blob => {
      if (blob) download(blob, "carte-mentale-professeur.png");
    }, "image/png");
  });
  toolbar.append(saveMapPng);
  const visualStage = node("div", undefined, "mindmap-visual-stage");
  visualStage.append(visualCanvas);
  zoomCanvas = visualCanvas;
  visualCanvas.style.width = sizes[zoom] + "%";
  if (!expanded) {
    // In the narrow column the drawing is a preview: a click opens it large.
    visualCanvas.title = t("Cliquer pour agrandir la carte", "Click to enlarge the map");
    visualCanvas.classList.add("mindmap-canvas-preview");
    visualCanvas.addEventListener("click", () => toolbar.querySelector(".mindmap-maximize")?.click());
  }
  tree.classList.add("mindmap-tree--cards");
  tree.append(
    node("h4", t("Détail de chaque étape : clique sur une étape pour l’ouvrir", "Each step in detail: click a step to open it"), "mindmap-steps-title"),
    stepCards,
  );
  let drag;
  viewport.addEventListener("pointerdown", event => {
    if (event.pointerType !== "mouse" || event.button !== 0 || event.target.closest("details,button")) return;
    drag = {x: event.clientX, y: event.clientY, left: viewport.scrollLeft, top: viewport.scrollTop};
    viewport.setPointerCapture(event.pointerId);
  });
  viewport.addEventListener("pointermove", event => {
    if (!drag) return;
    viewport.scrollLeft = drag.left + drag.x - event.clientX;
    viewport.scrollTop = drag.top + drag.y - event.clientY;
  });
  viewport.addEventListener("lostpointercapture", () => { drag = null; });
  viewport.addEventListener("wheel", event => {
    if (!event.ctrlKey) return;
    event.preventDefault();
    setZoom(zoom + (event.deltaY < 0 ? 1 : -1));
  }, {passive: false});
  viewport.append(tree);
  frame.append(toolbar, visualStage, viewport);
  if (visual.layout === "study_map") {
    // Owner (23 Dec): a study plan to follow step by step, with the links between notions.
    const path = node("ol", undefined, "mindmap-study-path");
    path.setAttribute("aria-label", t("Parcours d'étude", "Study path"));
    for (const item of visual.items) path.append(node("li", item.label));
    const pathBox = node("div", undefined, "mindmap-study-box");
    pathBox.append(node("h4", t("Ton parcours d'étude, dans l'ordre", "Your study path, in order")), path);
    if ((visual.connections || []).length) {
      const links = node("ul", undefined, "mindmap-connections");
      for (const link of visual.connections) {
        const li = node("li");
        li.append(node("strong", link.a + " ↔ " + link.b));
        if (link.detail) li.append(document.createTextNode(" — " + link.detail));
        links.append(li);
      }
      pathBox.append(node("h4", t("Comment les notions sont liées", "How the notions connect")), links);
    }
    frame.insertBefore(pathBox, viewport);
  }
  return frame;
}

byId("closeMindmap").addEventListener("click", () => byId("mindmapDialog").close());
function appendCitedText(container, text) {
  const regex = /\[\s*(?:page|p\.)\s*(\d+)\s*\]/gi;
  let last = 0;
  let match;
  while ((match = regex.exec(text)) !== null) {
    if (match.index > last) container.append(document.createTextNode(text.slice(last, match.index)));
    const pageNum = Number(match[1]);
    const pill = button(String(pageNum), () => run(async () => {
      const section = await api("/documents/" + requireDoc() + "/pages/" + pageNum);
      byId("sourceText").textContent = section.text;
      byId("sourceDialog").showModal();
    }));
    pill.className = "cite-pill";
    pill.title = t("Ouvrir la page " + pageNum, "Open page " + pageNum);
    container.append(pill);
    last = match.index + match[0].length;
  }
  if (last < text.length) container.append(document.createTextNode(text.slice(last)));
}

let activeSummaryIndex = 0;
function showStudyAids(sessions) {
  const turns = sessions.flatMap(session => session.turns).reverse();
  const summaries = turns.filter(turn => turn.mode === "summary");
  const summaryBox = byId("summaryResults");
  if (!summaries.length) {
    summaryBox.replaceChildren();
  } else {
    activeSummaryIndex = Math.min(activeSummaryIndex, summaries.length - 1);
    const turn = summaries[activeSummaryIndex];
    const article = node("article", undefined, "study-item");

    if (summaries.length > 1) {
      const historyBar = node("div", undefined, "summary-history-bar");
      const prevBtn = button(t("◀ Résumés précédents", "◀ Previous summaries"), () => {
        activeSummaryIndex = (activeSummaryIndex + 1) % summaries.length;
        showStudyAids(sessions);
      });
      historyBar.append(prevBtn, node("small", t("Résumé " + (activeSummaryIndex + 1) + " / " + summaries.length,
        "Summary " + (activeSummaryIndex + 1) + " / " + summaries.length)));
      article.append(historyBar);
    }

    const tools = node("div", undefined, "actions summary-audio");
    const audioStatus = node("p", "", "summary-audio-status");
    audioStatus.setAttribute("role", "status");
    const mount = node("div", undefined, "summary-player");
    const read = button(t("Lire le résumé", "Read summary aloud"), async () => {
      endVoiceConversation();
      const text = turn.answer.replace(/\[(?:page|p\.)\s*\d+\]/gi, "");
      read.disabled = true;
      audioStatus.textContent = t("Préparation de la voix…", "Preparing audio…");
      try {
        await play({text, language: turn.language || byId("language").value, continuous: true,
          rate: 0.9, mount, audioStatus});
      } finally {
        read.disabled = false;
        if (audioStatus.textContent === t("Préparation de la voix…", "Preparing audio…")) {
          audioStatus.textContent = "";
        }
      }
    });
    tools.append(read, button(t("Arrêter la lecture", "Stop audio"), () => {
      stopSpeaking();
      audioStatus.textContent = "";
    }));
    const plainSummary = () => {
      const secs = Array.isArray(turn.sections) && turn.sections.length > 1 ? turn.sections : [];
      return secs.length ? secs.map(sec => "## " + sec.title + "\n" + sec.content).join("\n\n") : String(turn.answer || "");
    };
    tools.append(
      button(t("📝 Ajouter à mes notes", "📝 Add to my notes"), () => run(async () => {
        const title = t("Résumé · ", "Summary · ") + new Date().toLocaleDateString(byId("language").value === "en" ? "en-CA" : "fr-CA");
        await api("/study/notes", {data: {document_id: requireDoc(), id: null, title, content: plainSummary()}});
        await loadDashboard();
        notice(t("Résumé ajouté à vos notes.", "Summary added to your notes."));
      })),
      button(t("📋 Copier", "📋 Copy"), () => run(async () => {
        await navigator.clipboard.writeText(plainSummary());
        notice(t("Résumé copié.", "Summary copied."));
      })),
    );
    const words = String(turn.answer || "").split(/\s+/).filter(Boolean).length;
    article.classList.add("summary-article");
    article.prepend(node("p", t(`📖 Lecture d’environ ${Math.max(1, Math.round(words / 200))} min · ${words} mots`,
      `📖 About ${Math.max(1, Math.round(words / 200))} min read · ${words} words`), "summary-meta"));

    const sections = Array.isArray(turn.sections) && turn.sections.length > 1 ? turn.sections : [];
    const viewSwitch = node("div", undefined, "segmented-switch");
    const tocBtn = button(t("Table des matières", "Table of contents"), () => {
      tocBtn.classList.add("is-active"); tocBtn.setAttribute("aria-pressed", "true");
      detailBtn.classList.remove("is-active"); detailBtn.setAttribute("aria-pressed", "false");
      accordion.hidden = false;
      detailBlock.hidden = true;
    });
    tocBtn.className = "seg-btn is-active";
    tocBtn.setAttribute("aria-pressed", "true");
    const detailBtn = button(t("Résumé détaillé", "Detailed summary"), () => {
      detailBtn.classList.add("is-active"); detailBtn.setAttribute("aria-pressed", "true");
      tocBtn.classList.remove("is-active"); tocBtn.setAttribute("aria-pressed", "false");
      accordion.hidden = true;
      detailBlock.hidden = false;
    });
    detailBtn.className = "seg-btn";
    detailBtn.setAttribute("aria-pressed", "false");
    viewSwitch.append(tocBtn, detailBtn);

    const accordion = node("div", undefined, "summary-accordion");
    if (sections.length) {
      sections.forEach((sec, idx) => {
        const det = node("details");
        if (idx === 0) det.open = true;
        det.append(node("summary", sec.title));
        const p = node("p", undefined, "summary-section-body");
        appendCitedText(p, sec.content);
        det.append(p);
        if (sec.pages?.length) det.append(sourceButtons(sec.pages));
        accordion.append(det);
      });
    } else {
      accordion.hidden = true;
    }

    const detailBlock = node("div", undefined, "script");
    appendCitedText(detailBlock, turn.answer);
    if (sections.length) detailBlock.hidden = true;

    article.append(tools, audioStatus, mount);
    if (sections.length) article.append(viewSwitch, accordion);
    article.append(detailBlock, sourceButtons(turn.sources));
    if (turn.visual) article.append(turn.illustration ? renderIllustration(turn.visual) : renderVisual(turn.visual));
    summaryBox.replaceChildren(article);
  }
  const mindmapEntries = sessions
    .flatMap(session => (session.turns || []).map((turn, turnIndex) => ({sessionId: session.id, turnIndex, turn})))
    .reverse()
    .filter(entry => entry.turn.mode === "mindmap" && entry.turn.visual);
  // Owner (23 Dec 07:00 UTC): "Ils sont tous en anglais." Maps made in the other language
  // (English test maps) are not shown in a French session, and the reverse.
  const mapLanguage = byId("language")?.value || "fr";
  const shownMindmaps = mindmapEntries.filter(entry => !entry.turn.language || entry.turn.language === mapLanguage);
  const hiddenMindmaps = mindmapEntries.length - shownMindmaps.length;
  byId("mindmapResults").replaceChildren(...(hiddenMindmaps ? [node("p",
    t(`${hiddenMindmaps} carte(s) mentale(s) en anglais masquée(s) : passe la langue en anglais pour les voir.`,
      `${hiddenMindmaps} French mind map(s) hidden: switch the language to French to see them.`), "mindmap-hidden-note")] : []),
    ...shownMindmaps.map(entry => renderMindmap(entry.turn.visual, false, {
    onDelete: async () => {
      const title = entry.turn.visual?.title || t("cette carte mentale", "this mind map");
      if (!window.confirm(t(`Supprimer définitivement la carte mentale « ${title} » ?`, `Permanently delete mind map "${title}"?`))) {
        return false;
      }
      await api(`/study/${requireDoc()}/sessions/${entry.sessionId}/turns/${entry.turnIndex}`, {method: "DELETE"});
      await loadDashboard();
      notice(t("🗑️ Carte mentale supprimée.", "🗑️ Mind map deleted."));
      return true;
    },
  })));
}

function setSummaryProgressStep(step) {
  const box = byId("summaryProgress");
  if (!box) return;
  const meta = byId("summaryProgressMeta");
  const pct = Math.min(95, step * 24);
  if (meta) meta.textContent = t("Résumé · Étape " + step + " sur 4 · " + pct + " %",
    "Summary · Step " + step + " of 4 · " + pct + "%");
  box.querySelectorAll(".summary-steps li").forEach(li => {
    const n = Number(li.dataset.step);
    li.classList.toggle("is-done", n < step);
    li.classList.toggle("is-active", n === step);
  });
}

async function generateStudyAid(mode) {
  const illustration = mode === "summary" && byId("summaryIllustration").checked;
  const scope = selectedScopeInfo(mode === "summary" ? "summaryScopeList" : "mindmapScopeList");
  const scopeLabel = scope.titles.length ? ` (${scope.titles.slice(0, 3).join(", ")}${scope.titles.length > 3 ? "…" : ""})` : "";
  const question = mode === "summary" ?
    t("Résume les idées principales de ce document" + scopeLabel + ".", "Summarize this source’s main ideas" + scopeLabel + ".") :
    t("Organise les idées principales de ce document" + scopeLabel + " en carte mentale.", "Organize this source’s main ideas" + scopeLabel + " into a mind map.");
  let stepTimer;
  if (mode === "summary" && byId("summaryProgress")) {
    let step = 1;
    byId("summaryProgress").hidden = false;
    setSummaryProgressStep(step);
    stepTimer = setInterval(() => {
      if (step < 4) setSummaryProgressStep(++step);
    }, 1100);
  }
  try {
    const payload = {...context(), mode, question, illustration};
    if (scope.pages.length) payload.pages = scope.pages;
    if (mode === "summary") Object.assign(payload, summaryChoice());
    const result = await api("/study/tutor", {data: payload, sendRemote: remote()});
    activeSummaryIndex = 0;
    await loadDashboard();
    if (mode === "mindmap" && result.visual) {
      // The new map opens large: the side column is too narrow to read it.
      byId("mindmapResults")?.querySelector(".mindmap-maximize")?.click();
    }
    if (illustration && !result.visual) notice(t("Résumé disponible. Aucune illustration adaptée trouvée.",
      "Summary ready. No suitable illustration was found."));
  } finally {
    if (stepTimer) clearInterval(stepTimer);
    if (byId("summaryProgress")) byId("summaryProgress").hidden = true;
  }
}
const VISUAL_PALETTES = [
  {main: "#38bdf8", soft: "rgba(56,189,248,0.18)", glow: "rgba(56,189,248,0.45)", edge: "#7dd3fc"},
  {main: "#a78bfa", soft: "rgba(167,139,250,0.18)", glow: "rgba(167,139,250,0.45)", edge: "#c4b5fd"},
  {main: "#34d399", soft: "rgba(52,211,153,0.18)", glow: "rgba(52,211,153,0.45)", edge: "#6ee7b7"},
  {main: "#fbbf24", soft: "rgba(251,191,36,0.18)", glow: "rgba(251,191,36,0.42)", edge: "#fde68a"},
  {main: "#f472b6", soft: "rgba(244,114,182,0.18)", glow: "rgba(244,114,182,0.45)", edge: "#f9a8d4"},
  {main: "#22d3ee", soft: "rgba(34,211,238,0.18)", glow: "rgba(34,211,238,0.45)", edge: "#67e8f9"},
];

function conceptIcon(item) {
  const title = (item.label + " " + (item.detail || "")).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  if (/\b(authentifi\w*|authenticat\w*|connexion securisee|sign[ -]?in|log[ -]?in|identite|identity|cle\w*|key vault|chiffr\w*|encrypt\w*)\b/.test(title)) return "lock";
  if (/\b(securite|security|protection|pare-feu|firewall|secure boot)\b/.test(title)) return "security";
  if (/\b(cloud|nuage|azure)\b/.test(title) && !/\b(shell|cli|terminal|powershell|stockage|base|reseau|machine|vm)\b/.test(title)) return "cloud";
  if (/\b(flexibil\w*|souplesse|adaptabil\w*|polyvalen\w*|versatil\w*|etape\w*|processus|workflow|deploiement)\b/.test(title)) return "flexibility";
  if (/\b(ligne de commande|command[ -]line|cli|terminal|powershell|cloud shell|bash|code|script)\b/.test(title)) return "terminal";
  if (/\b(stockage|storage|base\w* de donnees|database|sql|disque|blob|fichier)\b/.test(title)) return "storage";
  if (/\b(reseau\w*|network\w*|internet|web|dns|routeur|connexion)\b/.test(title)) return "network";
  if (/\b(utilisateur|client|etudiant|personne|humain|equipe|navigateur|browser)\b/.test(title)) return "person";
  if (/\b(serveur|server|machine\w* virtuelle\w*|vm\b|calcul|compute|processeur|cpu|conteneur|docker)\b/.test(title)) return "compute";
  return item.icon || "concept";
}

function wrapCanvasText(ctx, value, x, y, max, font, color, lineHeight, maxLines = 3, align = "left") {
  ctx.save();
  ctx.font = font;
  ctx.fillStyle = color;
  ctx.textAlign = align;
  const rows = [""];
  for (const word of String(value || "").trim().split(/\s+/)) {
    const last = rows.length - 1;
    const next = rows[last] ? rows[last] + " " + word : word;
    if (rows[last] && ctx.measureText(next).width > max) rows.push(word);
    else rows[last] = next;
  }
  const drawn = rows.slice(0, maxLines);
  drawn.forEach((row, index) => {
    const suffix = index === maxLines - 1 && rows.length > maxLines ? "…" : "";
    ctx.fillText(row + suffix, x, y + index * lineHeight, max);
  });
  ctx.restore();
  return drawn.length;
}

function drawSpaceCanvasBg(ctx, w, h) {
  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, "#050918");
  bg.addColorStop(0.5, "#0b1430");
  bg.addColorStop(1, "#071326");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);
  for (const [cx, cy, r, col] of [
    [w * 0.16, h * 0.18, w * 0.36, "rgba(109,40,217,0.22)"],
    [w * 0.85, h * 0.24, w * 0.34, "rgba(6,182,212,0.20)"],
    [w * 0.50, h * 0.88, w * 0.40, "rgba(59,130,246,0.16)"],
  ]) {
    const rad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    rad.addColorStop(0, col);
    rad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, w, h);
  }
  ctx.fillStyle = "rgba(165,200,255,0.12)";
  for (let x = 28; x < w; x += 36) {
    for (let y = 24; y < h; y += 36) ctx.fillRect(x, y, 2, 2);
  }
}

function drawRichArtwork(ctx, type, cx, cy, radius, palette) {
  ctx.save();
  // Luminous circular medallion backdrop
  const halo = ctx.createRadialGradient(cx, cy, radius * 0.15, cx, cy, radius * 1.25);
  halo.addColorStop(0, palette.glow);
  halo.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = halo;
  ctx.beginPath();
  ctx.arc(cx, cy, radius * 1.25, 0, Math.PI * 2);
  ctx.fill();

  const disc = ctx.createLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius);
  disc.addColorStop(0, "rgba(22,38,78,0.96)");
  disc.addColorStop(1, "rgba(10,18,40,0.98)");
  ctx.fillStyle = disc;
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = palette.edge;
  ctx.lineWidth = 2;
  ctx.stroke();

  const s = radius / 28;
  ctx.translate(cx - 24 * s, cy - 24 * s);
  ctx.scale(s, s);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  if (type === "cloud") {
    const cg = ctx.createLinearGradient(8, 12, 40, 36);
    cg.addColorStop(0, "#e0f2fe");
    cg.addColorStop(0.5, palette.main);
    cg.addColorStop(1, "#2563eb");
    ctx.fillStyle = cg;
    ctx.beginPath();
    ctx.arc(17, 27, 8, Math.PI * 0.5, Math.PI * 1.5);
    ctx.arc(24, 19, 9.5, Math.PI * 1.05, Math.PI * 1.95);
    ctx.arc(33, 25, 7.5, Math.PI * 1.5, Math.PI * 0.5);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.65)";
    ctx.lineWidth = 1.6;
    ctx.stroke();
    // Rising data rays
    ctx.strokeStyle = palette.edge;
    ctx.lineWidth = 2;
    for (const rx of [18, 24, 30]) {
      ctx.beginPath(); ctx.moveTo(rx, 37); ctx.lineTo(rx, 41); ctx.stroke();
    }
  } else if (type === "storage" || type === "database") {
    const dg = ctx.createLinearGradient(10, 12, 38, 38);
    dg.addColorStop(0, palette.edge);
    dg.addColorStop(1, "#1d4ed8");
    ctx.fillStyle = dg;
    ctx.beginPath();
    ctx.roundRect(11, 14, 26, 22, 6);
    ctx.fill();
    ctx.fillStyle = "#e0f2fe";
    ctx.beginPath();
    ctx.ellipse(24, 15, 13, 4.5, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#081229";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.ellipse(24, 23, 13, 4, 0, 0.1, Math.PI - 0.1);
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(24, 30, 13, 4, 0, 0.1, Math.PI - 0.1);
    ctx.stroke();
  } else if (type === "security" || type === "lock") {
    const sg = ctx.createLinearGradient(12, 8, 36, 40);
    sg.addColorStop(0, "#fef08a");
    sg.addColorStop(0.5, palette.main);
    sg.addColorStop(1, "#0f766e");
    ctx.fillStyle = sg;
    ctx.beginPath();
    ctx.moveTo(24, 8); ctx.lineTo(38, 13);
    ctx.quadraticCurveTo(38, 31, 24, 40);
    ctx.quadraticCurveTo(10, 31, 10, 13);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.75)";
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.fillStyle = "#071024";
    ctx.beginPath(); ctx.roundRect(18, 22, 12, 9, 2.5); ctx.fill();
    ctx.strokeStyle = "#071024"; ctx.lineWidth = 2.4;
    ctx.beginPath(); ctx.arc(24, 22, 4, Math.PI, 0); ctx.stroke();
  } else if (type === "terminal") {
    ctx.fillStyle = "#091227";
    ctx.strokeStyle = palette.edge;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(8, 11, 32, 26, 5); ctx.fill(); ctx.stroke();
    for (const [dx, col] of [[13, "#fb7185"], [18, "#fbbf24"], [23, "#34d399"]]) {
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(dx, 16, 1.8, 0, Math.PI * 2); ctx.fill();
    }
    ctx.strokeStyle = palette.main; ctx.lineWidth = 2.4;
    ctx.beginPath(); ctx.moveTo(14, 23); ctx.lineTo(19, 27); ctx.lineTo(14, 31); ctx.stroke();
    ctx.strokeStyle = "#e0f2fe";
    ctx.beginPath(); ctx.moveTo(23, 31); ctx.lineTo(33, 31); ctx.stroke();
  } else if (type === "network") {
    ctx.strokeStyle = palette.edge; ctx.lineWidth = 2;
    const pts = [[24, 11], [12, 23], [36, 23], [16, 36], [32, 36]];
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        ctx.beginPath(); ctx.moveTo(pts[i][0], pts[i][1]); ctx.lineTo(pts[j][0], pts[j][1]); ctx.stroke();
      }
    }
    for (const [px, py] of pts) {
      ctx.fillStyle = palette.main;
      ctx.beginPath(); ctx.arc(px, py, 4.2, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.beginPath(); ctx.arc(px - 1, py - 1, 1.3, 0, Math.PI * 2); ctx.fill();
    }
  } else if (type === "person") {
    const pg = ctx.createLinearGradient(14, 10, 34, 38);
    pg.addColorStop(0, "#fff"); pg.addColorStop(1, palette.main);
    ctx.fillStyle = pg;
    ctx.beginPath(); ctx.arc(24, 17, 7, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath();
    ctx.moveTo(11, 38); ctx.quadraticCurveTo(11, 26, 24, 26); ctx.quadraticCurveTo(37, 26, 37, 38);
    ctx.closePath(); ctx.fill();
  } else if (type === "flexibility" || type === "workflow") {
    ctx.strokeStyle = palette.main; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(9, 24); ctx.lineTo(20, 24);
    ctx.quadraticCurveTo(25, 24, 29, 15); ctx.lineTo(37, 15); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(20, 24);
    ctx.quadraticCurveTo(25, 24, 29, 33); ctx.lineTo(37, 33); ctx.stroke();
    for (const [nx, ny, col] of [[11, 24, "#fff"], [37, 15, palette.edge], [37, 33, "#fde68a"]]) {
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(nx, ny, 4, 0, Math.PI * 2); ctx.fill();
    }
  } else if (type === "compute") {
    ctx.fillStyle = "#12244a"; ctx.strokeStyle = palette.edge; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(10, 10, 28, 12, 3); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.roundRect(10, 26, 28, 12, 3); ctx.fill(); ctx.stroke();
    for (const [lx, ly, col] of [[15, 16, "#34d399"], [20, 16, palette.main], [15, 32, "#fbbf24"], [20, 32, "#34d399"]]) {
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(lx, ly, 2, 0, Math.PI * 2); ctx.fill();
    }
    ctx.strokeStyle = "rgba(255,255,255,0.45)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(27, 16); ctx.lineTo(34, 16); ctx.moveTo(27, 32); ctx.lineTo(34, 32); ctx.stroke();
  } else {
    // Radiant Neural Spark / Knowledge Concept
    const kg = ctx.createRadialGradient(24, 22, 2, 24, 24, 15);
    kg.addColorStop(0, "#fff"); kg.addColorStop(0.5, palette.main); kg.addColorStop(1, "rgba(99,102,241,0.2)");
    ctx.fillStyle = kg;
    ctx.beginPath(); ctx.arc(24, 24, 13, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = palette.edge; ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.ellipse(24, 24, 17, 7, Math.PI / 5, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(24, 24, 17, 7, -Math.PI / 5, 0, Math.PI * 2); ctx.stroke();
  }
  ctx.restore();
}

function drawGlowingCurve(ctx, x1, y1, cx1, cy1, cx2, cy2, x2, y2, color, arrow = true) {
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.bezierCurveTo(cx1, cy1, cx2, cy2, x2, y2);
  ctx.strokeStyle = color;
  ctx.globalAlpha = 0.28;
  ctx.lineWidth = 9;
  ctx.stroke();
  ctx.globalAlpha = 0.95;
  ctx.lineWidth = 2.8;
  ctx.stroke();
  if (arrow) {
    const angle = Math.atan2(y2 - cy2, x2 - cx2);
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - 13 * Math.cos(angle - 0.38), y2 - 13 * Math.sin(angle - 0.38));
    ctx.lineTo(x2 - 13 * Math.cos(angle + 0.38), y2 - 13 * Math.sin(angle + 0.38));
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

function drawStudyMap(canvas, visual) {
  // Owner (23 Dec): « comme une cervelle » — a central idea, numbered steps around it joined
  // by the study route, each step with its sketch, key idea and notions, and the links
  // between notions. Every text comes from the course (illustration_plan.study_map).
  const items = visual.items || [];
  const n = items.length;
  // Seven or eight steps: a wider ring, rotated half a step, so that no two cards overlap.
  const many = n > 6;
  canvas.width = many ? 1960 : 1800;
  canvas.height = many ? 1900 : 1500;
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  drawSpaceCanvasBg(ctx, w, h);
  wrapCanvasText(ctx, t("CARTE MENTALE · PLAN D'ÉTUDE ÉTAPE PAR ÉTAPE", "MIND MAP · STEP-BY-STEP STUDY PLAN"),
    w / 2, 46, 1300, "700 22px system-ui", "#38bdf8", 26, 1, "center");
  const cx = w / 2, cy = h / 2 + 10;
  // Owner (23 Dec 07:00 UTC): "augmente un peu la police" — larger cards and text.
  const rx = many ? 690 : w / 2 - 300, ry = many ? 680 : h / 2 - 260;
  const cardW = 500, cardH = 360;
  const spots = items.map((item, index) => {
    const angle = -Math.PI / 2 + (many ? Math.PI / n : 0) + (index * 2 * Math.PI) / Math.max(n, 1);
    const x = cx + rx * Math.cos(angle) - cardW / 2;
    const y = cy + ry * Math.sin(angle) - cardH / 2;
    return {item, x: Math.max(20, Math.min(w - cardW - 20, x)), y: Math.max(64, Math.min(h - cardH - 20, y)),
            palette: VISUAL_PALETTES[index % VISUAL_PALETTES.length]};
  });
  // Neural branches from the core to each step, then the study route between steps.
  spots.forEach(({x, y, palette}) => {
    const ex = x + cardW / 2, ey = y + cardH / 2;
    drawGlowingCurve(ctx, cx, cy, (cx + ex) / 2, cy, (cx + ex) / 2, ey, ex, ey, palette.main, false);
  });
  ctx.save();
  ctx.setLineDash([10, 9]);
  ctx.strokeStyle = "rgba(250,204,21,0.75)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  spots.forEach(({x, y}, index) => {
    const px = x + cardW / 2, py = y + cardH / 2;
    if (index === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  });
  ctx.stroke();
  ctx.restore();
  // Core
  ctx.save();
  for (const [r, alpha] of [[170, 0.18], [148, 0.4]]) {
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(125,211,252,${alpha})`; ctx.lineWidth = 2; ctx.stroke();
  }
  const core = ctx.createRadialGradient(cx, cy, 10, cx, cy, 130);
  core.addColorStop(0, "rgba(168,85,247,0.95)");
  core.addColorStop(1, "rgba(15,23,60,0.98)");
  ctx.fillStyle = core;
  ctx.beginPath(); ctx.arc(cx, cy, 132, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = "#a5f3fc"; ctx.lineWidth = 2.5; ctx.stroke();
  ctx.restore();
  wrapCanvasText(ctx, visual.title, cx, cy - 40, 230, "800 24px system-ui", "#ffffff", 29, 4, "center");
  wrapCanvasText(ctx, t(n + " étapes", n + " steps"), cx, cy + 96, 180, "700 18px system-ui", "#fde68a", 22, 1, "center");
  // Step cards
  spots.forEach(({item, x, y, palette}) => {
    ctx.save();
    const g = ctx.createLinearGradient(x, y, x + cardW, y + cardH);
    g.addColorStop(0, "rgba(18,30,66,0.96)"); g.addColorStop(1, "rgba(10,18,40,0.97)");
    ctx.beginPath(); ctx.roundRect(x, y, cardW, cardH, 18);
    ctx.fillStyle = g; ctx.fill();
    ctx.strokeStyle = palette.edge; ctx.lineWidth = 2; ctx.stroke();
    // Step number
    ctx.beginPath(); ctx.arc(x + 4, y + 4, 26, 0, Math.PI * 2);
    ctx.fillStyle = "#facc15"; ctx.fill();
    ctx.restore();
    wrapCanvasText(ctx, String(item.step || ""), x + 4, y + 13, 44, "800 24px system-ui", "#111827", 24, 1, "center");
    drawRichArtwork(ctx, conceptIcon(item), x + 50, y + 58, 30, palette);
    wrapCanvasText(ctx, item.label, x + 96, y + 44, cardW - 112, "700 23px system-ui", "#ffffff", 27, 2);
    let top = y + 112;
    top += 23 * wrapCanvasText(ctx, item.detail, x + 22, top, cardW - 44, "18px system-ui", "#dbe4ff", 23, 3) + 8;
    for (const child of (item.children || []).slice(0, 3)) {
      if (top > y + cardH - 48) break;
      wrapCanvasText(ctx, "• " + child.label, x + 26, top, cardW - 52, "700 17px system-ui", palette.edge, 21, 1);
      top += 24;
    }
    if (item.example && top <= y + cardH - 30) {
      wrapCanvasText(ctx, "💡 " + item.example, x + 22, top, cardW - 44, "italic 16px system-ui", "#fde68a", 20, 1);
    }
    if (item.page) wrapCanvasText(ctx, "p. " + item.page, x + cardW - 16, y + cardH - 14, 80, "700 15px system-ui", palette.edge, 18, 1, "right");
  });
  const links = (visual.connections || []).slice(0, 4).map(link => link.a + " ↔ " + link.b).join("   ·   ");
  if (links) wrapCanvasText(ctx, t("Liens : ", "Links: ") + links, w / 2, h - 26, w - 120, "600 20px system-ui", "#93c5fd", 24, 1, "center");
}

function drawIllustratedMindmap(canvas, visual) {
  if (visual.layout === "study_map") return drawStudyMap(canvas, visual);
  const items = visual.items || [];
  const leftItems = items.filter((_, i) => i % 2 === 0);
  const rightItems = items.filter((_, i) => i % 2 === 1);
  const maxSide = Math.max(2, leftItems.length, rightItems.length);
  canvas.width = 1400;
  canvas.height = Math.max(760, 230 + maxSide * 205);
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  drawSpaceCanvasBg(ctx, w, h);

  // Subtle top label
  wrapCanvasText(ctx, t("CARTE MENTALE ILLUSTRÉE · NEURAL STUDIO", "ILLUSTRATED MIND MAP · NEURAL STUDIO"),
    w / 2, 42, 900, "700 14px system-ui", "#38bdf8", 20, 1, "center");

  const cx = w / 2, cy = h / 2 + 12;

  // Draw curved organic glowing branches first
  const placeSide = (list, isLeft) => list.map((item, idx) => {
    const step = (h - 190) / Math.max(1, list.length);
    const cardW = 420, cardH = 152;
    const x = isLeft ? 48 : w - 48 - cardW;
    const y = 96 + step * idx + (step - cardH) / 2;
    return {item, x, y, w: cardW, h: cardH, isLeft, palette: VISUAL_PALETTES[(isLeft ? idx * 2 : idx * 2 + 1) % VISUAL_PALETTES.length]};
  });
  const nodes = [...placeSide(leftItems, true), ...placeSide(rightItems, false)];

  nodes.forEach(({x, y, w: cw, h: ch, isLeft, palette}) => {
    const startX = isLeft ? cx - 122 : cx + 122;
    const endX = isLeft ? x + cw : x;
    const endY = y + ch / 2;
    const midX = (startX + endX) / 2;
    drawGlowingCurve(ctx, startX, cy, midX, cy, midX, endY, endX, endY, palette.main, false);
    ctx.fillStyle = palette.edge;
    ctx.beginPath(); ctx.arc(endX, endY, 5, 0, Math.PI * 2); ctx.fill();
  });

  // Central glowing topic core
  ctx.save();
  for (const [r, alpha, dash] of [[156, 0.22, [8, 8]], [134, 0.42, []]]) {
    ctx.beginPath(); ctx.setLineDash(dash);
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(125,211,252,${alpha})`;
    ctx.lineWidth = 1.8; ctx.stroke();
  }
  ctx.setLineDash([]);
  const coreGlow = ctx.createRadialGradient(cx, cy, 10, cx, cy, 138);
  coreGlow.addColorStop(0, "rgba(139,92,246,0.92)");
  coreGlow.addColorStop(0.65, "rgba(30,58,138,0.96)");
  coreGlow.addColorStop(1, "rgba(15,23,60,0.98)");
  ctx.fillStyle = coreGlow;
  ctx.beginPath(); ctx.arc(cx, cy, 118, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = "#a5f3fc"; ctx.lineWidth = 2.5; ctx.stroke();
  wrapCanvasText(ctx, visual.title, cx, cy - 16, 190, "800 22px system-ui", "#ffffff", 28, 3, "center");
  wrapCanvasText(ctx, t("Source · p. ", "Source · p. ") + visual.page, cx, cy + 72, 160, "600 13px system-ui", "#bae6fd", 18, 1, "center");
  ctx.restore();

  // Draw richly illustrated branch cards
  nodes.forEach(({item, x, y, w: cw, h: ch, palette}) => {
    ctx.save();
    const cg = ctx.createLinearGradient(x, y, x + cw, y + ch);
    cg.addColorStop(0, "rgba(18,30,66,0.94)");
    cg.addColorStop(1, "rgba(10,18,40,0.96)");
    ctx.beginPath(); ctx.roundRect(x, y, cw, ch, 18);
    ctx.fillStyle = cg; ctx.fill();
    ctx.strokeStyle = palette.edge; ctx.lineWidth = 1.8; ctx.stroke();
    // Accent bar
    ctx.fillStyle = palette.main;
    ctx.beginPath(); ctx.roundRect(x, y + 18, 5, ch - 36, 4); ctx.fill();
    ctx.restore();

    drawRichArtwork(ctx, conceptIcon(item), x + 50, y + 54, 30, palette);
    wrapCanvasText(ctx, item.label, x + 94, y + 40, cw - 112, "700 20px system-ui", "#ffffff", 24, 2);
    wrapCanvasText(ctx, item.detail, x + 94, y + 86, cw - 112, "15px system-ui", "#cbd5f5", 21, 3);
    if (item.page) {
      wrapCanvasText(ctx, "p. " + item.page, x + cw - 18, y + ch - 14, 70, "700 12px system-ui", palette.edge, 16, 1, "right");
    }
  });
}

function drawArchitecture(canvas, visual) {
  const items = visual.items || [];
  const rows = Math.ceil(items.length / 2);
  canvas.width = 1400;
  canvas.height = Math.max(760, 270 + rows * 245);
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  drawSpaceCanvasBg(ctx, w, h);

  // Futuristic luminous title header
  ctx.save();
  const hg = ctx.createLinearGradient(44, 26, w - 44, 134);
  hg.addColorStop(0, "rgba(49,46,129,0.88)");
  hg.addColorStop(0.55, "rgba(22,36,82,0.92)");
  hg.addColorStop(1, "rgba(14,74,98,0.88)");
  ctx.beginPath(); ctx.roundRect(44, 26, w - 88, 112, 22);
  ctx.fillStyle = hg; ctx.fill();
  ctx.strokeStyle = "rgba(125,211,252,0.52)"; ctx.lineWidth = 2; ctx.stroke();
  ctx.restore();
  wrapCanvasText(ctx, t("CARTE VISUELLE PÉDAGOGIQUE · NEURAL STUDIO", "VISUAL CONCEPT MAP · NEURAL STUDIO"),
    78, 56, 700, "700 13px system-ui", "#38bdf8", 18, 1);
  wrapCanvasText(ctx, visual.title, 78, 98, w - 160, "800 32px system-ui", "#ffffff", 36, 2);

  // Compute balanced visual card positions
  const cards = items.map((_, index) => {
    const isLastOdd = items.length % 2 === 1 && index === items.length - 1;
    const cardW = 500, cardH = 186;
    const x = isLastOdd ? (w - cardW) / 2 : (index % 2 === 0 ? 58 : w - 58 - cardW);
    const y = 178 + Math.floor(index / 2) * 245;
    return {x, y, w: cardW, h: cardH, palette: VISUAL_PALETTES[index % VISUAL_PALETTES.length]};
  });
  canvas._contentRect = {x: 0, y: 0, w: 1, h: 1};
  canvas._zoneBoxes = cards.map(c => ({
    x: (c.x / w) * 100,
    y: (c.y / h) * 100,
    w: (c.w / w) * 100,
    h: (c.h / h) * 100,
  }));

  // Draw glowing curved connectors (explicit links OR gentle narrative flow between concepts!)
  const rawLinks = (visual.links && visual.links.length)
    ? visual.links
    : items.slice(0, -1).map((_, idx) => ({from: idx + 1, to: idx + 2, label: ""}));
  const linkLabels = [];
  rawLinks.forEach((link, idx) => {
    const a = cards[link.from - 1];
    const b = cards[link.to - 1];
    if (!a || !b || a === b) return;
    const pal = a.palette;
    const sameRow = Math.abs(a.y - b.y) < 30;
    let x1, y1, x2, y2, cx1, cy1, cx2, cy2;
    if (sameRow) {
      const ltr = a.x < b.x;
      x1 = ltr ? a.x + a.w : a.x;
      x2 = ltr ? b.x : b.x + b.w;
      y1 = a.y + a.h / 2 + (idx % 2 === 0 ? -16 : 16);
      y2 = b.y + b.h / 2 + (idx % 2 === 0 ? -16 : 16);
      cx1 = (x1 + x2) / 2; cy1 = y1;
      cx2 = (x1 + x2) / 2; cy2 = y2;
    } else {
      x1 = a.x + a.w / 2;
      y1 = a.y < b.y ? a.y + a.h : a.y;
      x2 = b.x + b.w / 2;
      y2 = a.y < b.y ? b.y : b.y + b.h;
      const midY = (y1 + y2) / 2;
      cx1 = x1; cy1 = midY;
      cx2 = x2; cy2 = midY;
    }
    drawGlowingCurve(ctx, x1, y1, cx1, cy1, cx2, cy2, x2, y2, pal.main, true);
    if (link.label) {
      const mx = 0.125 * x1 + 0.375 * cx1 + 0.375 * cx2 + 0.125 * x2;
      const my = 0.125 * y1 + 0.375 * cy1 + 0.375 * cy2 + 0.125 * y2;
      ctx.font = "700 14px system-ui";
      const lw = Math.min(250, ctx.measureText(link.label).width + 26);
      linkLabels.push({label: link.label, x: mx - lw / 2, y: my - 14, w: lw, color: pal.edge});
    }
  });

  // Draw richly illustrated concept cards
  items.forEach((item, index) => {
    const {x, y, w: cw, h: ch, palette} = cards[index];
    ctx.save();
    const cg = ctx.createLinearGradient(x, y, x + cw, y + ch);
    cg.addColorStop(0, "rgba(20,34,74,0.95)");
    cg.addColorStop(1, "rgba(11,20,46,0.97)");
    ctx.beginPath(); ctx.roundRect(x, y, cw, ch, 20);
    ctx.fillStyle = cg; ctx.fill();
    ctx.strokeStyle = palette.edge; ctx.lineWidth = 2; ctx.stroke();
    // Top specular accent line
    ctx.fillStyle = palette.main;
    ctx.beginPath(); ctx.roundRect(x + 24, y, cw - 48, 4, 3); ctx.fill();
    // Step badge
    ctx.fillStyle = palette.soft;
    ctx.beginPath(); ctx.roundRect(x + cw - 52, y + 16, 36, 26, 999); ctx.fill();
    ctx.restore();
    wrapCanvasText(ctx, String(index + 1).padStart(2, "0"), x + cw - 34, y + 34, 36, "800 13px system-ui", palette.edge, 16, 1, "center");

    drawRichArtwork(ctx, conceptIcon(item), x + 56, y + 72, 36, palette);
    wrapCanvasText(ctx, item.label, x + 108, y + 48, cw - 170, "700 22px system-ui", "#ffffff", 26, 2);
    wrapCanvasText(ctx, item.detail, x + 108, y + 104, cw - 128, "16.5px system-ui", "#cbd5f5", 23, 3);
  });

  // Draw link pills on top so they stay 100% crisp
  linkLabels.forEach(({label, x, y, w: lw, color}) => {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(x, y, lw, 28, 999);
    ctx.fillStyle = "rgba(8,15,36,0.94)"; ctx.fill();
    ctx.strokeStyle = color; ctx.lineWidth = 1.6; ctx.stroke();
    ctx.restore();
    wrapCanvasText(ctx, label, x + lw / 2, y + 19, lw - 18, "700 13.5px system-ui", "#f8fafc", 16, 1, "center");
  });

  wrapCanvasText(ctx, t("Source · page ou unité ", "Source · page or unit ") + visual.page,
    58, h - 24, 800, "600 16px system-ui", "#94a3b8", 20, 1);
}

function drawAiImageOnCanvas(canvas, visual, onDone) {
  canvas.width = 1400;
  canvas.height = 788;
  canvas._contentRect = {x: 0, y: 0, w: 1, h: 1};
  canvas._zoneBoxes = null;
  const ctx = canvas.getContext("2d");
  drawSpaceCanvasBg(ctx, canvas.width, canvas.height);
  wrapCanvasText(ctx, visual.title || t("Image contextuelle IA", "Contextual AI image"), 60, 78, canvas.width - 120, "800 32px system-ui", "#f8fafc", 38, 2);
  wrapCanvasText(ctx, t("Chargement de l’illustration IA…", "Loading AI illustration…"), 60, 128, canvas.width - 120, "600 18px system-ui", "#7dd3fc", 24, 1);

  const img = new Image();
  img.onload = () => {
    const nw = img.naturalWidth || 1280;
    const nh = img.naturalHeight || 720;
    const targetH = Math.max(520, Math.min(1100, Math.round(1400 * (nh / nw))));
    if (Math.abs(canvas.height - targetH) > 2) {
      canvas.height = targetH;
    }
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    drawSpaceCanvasBg(ctx, canvas.width, canvas.height);
    const scale = Math.min(canvas.width / nw, canvas.height / nh);
    const dw = Math.round(nw * scale);
    const dh = Math.round(nh * scale);
    const dx = Math.round((canvas.width - dw) / 2);
    const dy = Math.round((canvas.height - dh) / 2);
    ctx.drawImage(img, dx, dy, dw, dh);
    canvas._contentRect = {
      x: dx / canvas.width,
      y: dy / canvas.height,
      w: dw / canvas.width,
      h: dh / canvas.height,
    };
    canvas.dispatchEvent(new CustomEvent("canvascontentready"));
    onDone?.(true);
  };
  img.onerror = () => {
    canvas._showingAiImage = false;
    if (visual.kind === "diagram") drawArchitecture(canvas, visual);
    else drawChartIllustration(canvas, visual);
    canvas.dispatchEvent(new CustomEvent("visualmodechange"));
    onDone?.(false);
  };
  img.src = visual.image_url;
}

function renderIllustration(visual) {
  const figure = node("figure", undefined, "lesson-visual lesson-illustration");
  const canvas = node("canvas");
  const items = Array.isArray(visual.items) && visual.items.length ? visual.items : [{label: visual.title || "Illustration", detail: ""}];
  const safeVisual = {...visual, items};
  canvas.width = 1400;
  canvas.height = safeVisual.image_url ? 788 : (145 + items.length * 140);
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", [safeVisual.title, ...items.map(item =>
    item.label + ". " + item.detail)].join(". "));

  let showingAiImage = Boolean(safeVisual.image_url);
  const drawCurrent = () => {
    canvas._showingAiImage = Boolean(showingAiImage && safeVisual.image_url);
    if (showingAiImage && safeVisual.image_url) {
      drawAiImageOnCanvas(canvas, safeVisual);
    } else if (safeVisual.kind === "diagram") {
      drawArchitecture(canvas, safeVisual);
    } else {
      drawChartIllustration(canvas, safeVisual);
    }
    canvas.dispatchEvent(new CustomEvent("visualmodechange"));
  };
  drawCurrent();

  if (safeVisual.image_url) {
    const metaBar = node("div", undefined, "ai-image-meta-bar");
    const badge = node("span", "✨ " + t("Image contextuelle IA", "Contextual AI image") + (safeVisual.image_engine ? " · " + safeVisual.image_engine : ""), "ai-image-badge");
    const metaActions = node("div", undefined, "ai-image-meta-actions");
    const modeToggle = button(t("📊 Voir schéma", "📊 View diagram"), () => {
      showingAiImage = !showingAiImage;
      modeToggle.textContent = showingAiImage ? t("📊 Voir schéma", "📊 View diagram") : t("🎨 Voir image IA", "🎨 View AI image");
      drawCurrent();
    });
    const regenBtn = button(t("🔄 Régénérer", "🔄 Regenerate"), async () => {
      if (!state.doc) return;
      regenBtn.disabled = true;
      regenBtn.textContent = t("⏳ Génération…", "⏳ Generating…");
      try {
        const res = await api("/study/images/generate", {
          data: {
            document_id: state.doc,
            language: byId("language")?.value || "fr",
            level: byId("level")?.value || "beginner",
            prompt: safeVisual.title || "",
            page: Number(safeVisual.page) || selectedPage(),
            style: "editorial",
            force_refresh: true,
          },
          sendRemote: remote(),
        });
        if (res?.image_url) {
          safeVisual.image_url = res.image_url + "?t=" + Date.now();
          safeVisual.image_engine = res.image_engine || safeVisual.image_engine;
          if (Array.isArray(res.items) && res.items.length) {
            safeVisual.items = res.items;
            visual.items = res.items;
          }
          visual.image_url = safeVisual.image_url;
          visual.image_engine = safeVisual.image_engine;
          badge.textContent = "✨ " + t("Image contextuelle IA", "Contextual AI image") + (safeVisual.image_engine ? " · " + safeVisual.image_engine : "");
          showingAiImage = true;
          modeToggle.textContent = t("📊 Voir schéma", "📊 View diagram");
          drawCurrent();
          canvas.dispatchEvent(new CustomEvent("svgurlupdated"));
        }
      } catch (err) {
        notice(t("Impossible de régénérer l’image : ", "Could not regenerate image: ") + (err?.message || ""));
      } finally {
        regenBtn.disabled = false;
        regenBtn.textContent = t("🔄 Régénérer", "🔄 Regenerate");
      }
    });
    metaActions.append(modeToggle, regenBtn);
    metaBar.append(badge, metaActions);
    figure.append(metaBar);
  }
  return illustrationControls(figure, canvas, safeVisual);
}

function drawChartIllustration(canvas, visual) {
  canvas.width = 1400;
  canvas.height = Math.max(540, 210 + visual.items.length * 148);
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  drawSpaceCanvasBg(ctx, w, h);
  wrapCanvasText(ctx, visual.title, 60, 74, w - 120, "800 34px system-ui", "#ffffff", 40, 2);
  const isBar = visual.kind === "bars";
  const max = isBar ? Math.max(1, ...visual.items.map(item => Number(item.detail.replace(",", ".")))) : 1;
  canvas._contentRect = {x: 0, y: 0, w: 1, h: 1};
  canvas._zoneBoxes = visual.items.map((_, index) => {
    const bx = isBar ? 58 : 148;
    const bw = isBar ? w - 116 : w - 206;
    return {
      x: (bx / w) * 100,
      y: ((128 + index * 142) / h) * 100,
      w: (bw / w) * 100,
      h: (122 / h) * 100,
    };
  });

  if (!isBar) {
    // Visual timeline vertical glowing spine
    ctx.save();
    ctx.strokeStyle = "rgba(56,189,248,0.45)";
    ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(100, 145); ctx.lineTo(100, h - 75); ctx.stroke();
    ctx.restore();
  }

  visual.items.forEach((item, index) => {
    const pal = VISUAL_PALETTES[index % VISUAL_PALETTES.length];
    const y = 128 + index * 142;
    const x = isBar ? 58 : 148;
    const cw = isBar ? w - 116 : w - 206;
    ctx.save();
    ctx.beginPath(); ctx.roundRect(x, y, cw, 122, 18);
    ctx.fillStyle = "rgba(18,30,66,0.92)"; ctx.fill();
    ctx.strokeStyle = pal.edge; ctx.lineWidth = 1.6; ctx.stroke();
    ctx.fillStyle = pal.main;
    ctx.beginPath(); ctx.roundRect(x, y + 16, 6, 90, 4); ctx.fill();
    ctx.restore();

    if (!isBar) {
      drawRichArtwork(ctx, conceptIcon(item), 100, y + 61, 26, pal);
    }
    wrapCanvasText(ctx, item.label, x + 28, y + 40, cw - 56, "700 23px system-ui", "#ffffff", 28, 1);
    if (isBar) {
      const value = Number(item.detail.replace(",", "."));
      const barW = Math.max(16, (cw - 240) * value / max);
      const bgGrad = ctx.createLinearGradient(x + 28, 0, x + 28 + barW, 0);
      bgGrad.addColorStop(0, pal.main); bgGrad.addColorStop(1, pal.edge);
      ctx.fillStyle = "rgba(255,255,255,0.08)";
      ctx.beginPath(); ctx.roundRect(x + 28, y + 68, cw - 240, 22, 999); ctx.fill();
      ctx.fillStyle = bgGrad;
      ctx.beginPath(); ctx.roundRect(x + 28, y + 68, barW, 22, 999); ctx.fill();
      wrapCanvasText(ctx, item.detail, x + cw - 30, y + 86, 170, "800 22px system-ui", pal.edge, 24, 1, "right");
    } else {
      wrapCanvasText(ctx, item.detail, x + 28, y + 78, cw - 56, "18px system-ui", "#cbd5f5", 24, 2);
    }
  });
  wrapCanvasText(ctx, t("Source · page ", "Source · page ") + visual.page, 60, h - 24, w - 120, "600 17px system-ui", "#94a3b8", 20, 1);
}

function illustrationControls(figure, canvas, visual) {
  const items = Array.isArray(visual?.items) ? visual.items.slice(0, 6) : [];
  let canvasMount = canvas;
  if (items.length > 0) {
    const wrap = node("div", undefined, "interactive-diagram-wrap");
    canvas.classList.add("is-interactive-canvas");
    const hoverEl = node("div", undefined, "visual-zone-hover");
    hoverEl.hidden = true;
    hoverEl.setAttribute("aria-hidden", "true");
    const hoverTag = node("span", "", "visual-zone-hover-tag");
    hoverEl.append(hoverTag);

    const spotEl = node("div", undefined, "visual-zone-spotlight");
    spotEl.hidden = true;
    spotEl.setAttribute("aria-hidden", "true");
    const spotTag = node("span", "", "visual-zone-tag");
    spotEl.append(spotTag);

    wrap.append(canvas, hoverEl, spotEl);
    canvasMount = wrap;

    let inlineSvgZones = null;
    const refreshInlineSvgZones = () => {
      const curItems = Array.isArray(visual?.items) ? visual.items.slice(0, 6) : items;
      if (visual.image_url && /\.svg(?:$|\?)/i.test(visual.image_url)) {
        void detectSvgZonesForItems(visual.image_url, curItems).then(z => { inlineSvgZones = z; });
      }
    };
    refreshInlineSvgZones();
    canvas.addEventListener("svgurlupdated", refreshInlineSvgZones);
    const getInlineZones = () => {
      if (canvas._showingAiImage === false && Array.isArray(canvas._zoneBoxes) && canvas._zoneBoxes.length) return canvas._zoneBoxes;
      if (Array.isArray(inlineSvgZones) && inlineSvgZones.length) return inlineSvgZones;
      if (Array.isArray(canvas._zoneBoxes) && canvas._zoneBoxes.length) return canvas._zoneBoxes;
      return computeFallbackVisualZones(items.length);
    };
    const highlightInlineZone = hit => {
      const zones = getInlineZones();
      if (hit < 0 || !items[hit] || !zones[hit]) return;
      const z = mapZoneToCanvasContent(zones[hit], canvas._contentRect);
      spotEl.hidden = false;
      spotEl.classList.remove("is-complete");
      spotEl.style.left = z.x.toFixed(2) + "%";
      spotEl.style.top = z.y.toFixed(2) + "%";
      spotEl.style.width = z.w.toFixed(2) + "%";
      spotEl.style.height = z.h.toFixed(2) + "%";
      spotTag.textContent = `🎯 ${hit + 1}/${items.length} · ${(items[hit].label || "").slice(0, 38)}`;
      spotTag.classList.toggle("tag-inside", z.y < 8.5);
    };

    canvas.addEventListener("mousemove", event => {
      if (canvas._fsInteractiveActive) return;
      const zones = getInlineZones();
      const hit = hitTestDiagramZone(canvas, zones, event.clientX, event.clientY);
      if (hit < 0 || !items[hit]) {
        hoverEl.hidden = true;
        return;
      }
      const z = mapZoneToCanvasContent(zones[hit], canvas._contentRect);
      hoverEl.hidden = false;
      hoverEl.style.left = z.x.toFixed(2) + "%";
      hoverEl.style.top = z.y.toFixed(2) + "%";
      hoverEl.style.width = z.w.toFixed(2) + "%";
      hoverEl.style.height = z.h.toFixed(2) + "%";
      hoverTag.textContent = t(`💬 Cliquer pour réexpliquer : ${(items[hit].label || "").slice(0, 32)}`, `💬 Click to explain: ${(items[hit].label || "").slice(0, 32)}`);
      hoverTag.classList.toggle("tag-inside", z.y < 8.5);
    });
    canvas.addEventListener("mouseleave", () => { hoverEl.hidden = true; });
    canvas.addEventListener("click", event => {
      if (canvas._fsInteractiveActive) return;
      const zones = getInlineZones();
      const hit = hitTestDiagramZone(canvas, zones, event.clientX, event.clientY);
      if (hit < 0 || !items[hit]) return;
      event.stopPropagation();
      hoverEl.hidden = true;
      highlightInlineZone(hit);
      void explainDiagramZone(visual, items[hit], hit);
    });
  }

  const inlinePillsRow = items.length > 0 ? node("div", undefined, "fs-visual-zone-pills inline-visual-zone-pills") : null;
  if (inlinePillsRow) {
    items.forEach((item, idx) => {
      const b = button(`${idx + 1}. ${(item.label || t("Zone " + (idx + 1), "Zone " + (idx + 1))).slice(0, 34)}`, () => {
        void explainDiagramZone(visual, item, idx);
      });
      b.className = "fs-zone-pill";
      b.title = t("Cliquer pour faire expliquer cette zone par le professeur", "Click to have the professor explain this zone");
      inlinePillsRow.append(b);
    });
  }

  const enlarge = button(t("Agrandir l’illustration", "Enlarge illustration"), () => {
    void presentFullscreenVisual(visual, {
      isIllustration: true,
      language: byId("language")?.value || "fr",
      autoExplain: false,
      keepOpen: true,
    });
  });
  enlarge.classList.add("mindmap-window", "mindmap-maximize");
  const tools = node("div", undefined, "actions");
  tools.append(enlarge, button(t("Télécharger l’illustration", "Download illustration"), () => {
    canvas.toBlob(blob => {
      if (blob) download(blob, "illustration-professeur.png");
    }, "image/png");
  }));
  const hint = items.length
    ? node("p", t("🖱️ Schéma interactif : cliquez directement sur une zone de l’image ou sur un bouton numéroté pour que le professeur l’explique.", "🖱️ Interactive diagram: click directly on any zone or numbered button below to have the professor explain it."), "interactive-diagram-hint")
    : null;
  if (hint && inlinePillsRow) figure.append(canvasMount, inlinePillsRow, hint, tools, sourceButtons([visual.page]));
  else if (hint) figure.append(canvasMount, hint, tools, sourceButtons([visual.page]));
  else figure.append(canvasMount, tools, sourceButtons([visual.page]));
  return figure;
}
byId("closeIllustration").addEventListener("click", () => byId("illustrationDialog").close());
byId("illustrationDialog").addEventListener("close", () => byId("illustrationDialogBody").replaceChildren());
const courseIconRules = [
  [/\b(?:authentifi\w*|authenticat\w*|identite|identity)\b/, "lock"],
  [/\b(?:securite|security|protection|firewall)\b/, "shield"],
  [/\b(?:flexibil\w*|souplesse|adaptabil\w*)\b/, "git-fork"],
  [/\b(?:ligne de commande|command[ -]line|cli|terminal|powershell|cloud shell|bash)\b/, "terminal"],
  [/\b(?:bases? de donnees|databases?|sql)\b/, "database"],
  [/\b(?:stockage|storage)\b/, "hard-drive"],
  [/\b(?:cloud|nuage)\b/, "cloud"],
  [/\b(?:reseaux?|networks?|routing)\b/, "network"],
  [/\b(?:serveurs?|servers?|machines? virtuelles?|virtual machines?)\b/, "server"],
  [/\b(?:conteneurs?|containers?|docker|kubernetes)\b/, "container"],
  [/\b(?:mobile|smartphone|telephone)\b/, "smartphone"],
  [/\b(?:processeurs?|processors?|cpu)\b/, "cpu"],
  [/\b(?:code|programmation|programming|algorithme\w*)\b/, "code-xml"],
  [/\b(?:cles?|keys?|chiffrement|encryption)\b/, "key"],
  [/\b(?:fonctionnement|processus|workflow|etapes?)\b/, "workflow"],
  [/\b(?:statistiques?|statistics|graphiques?)\b/, "chart-bar"],
  [/\b(?:arithmetique|arithmetic|calculs?)\b/, "calculator"],
  [/\b(?:geometrie|geometry|polygone\w*)\b/, "shapes"],
  [/\b(?:atomes?|atoms?|atomique|atomic)\b/, "atom"],
  [/\b(?:chimie|chemistry|reaction\w*)\b/, "flask-conical"],
  [/\b(?:microscopes?|cellules?|cells?)\b/, "microscope"],
  [/\b(?:adn|dna|genetique|genetics)\b/, "dna"],
  [/\b(?:aimants?|magnets?|magnetisme)\b/, "magnet"],
  [/\b(?:energie|energy|electricite|electricity)\b/, "zap"],
  [/\b(?:ondes?|waves?|frequences?)\b/, "waves"],
  [/\b(?:orbites?|planetes?|planets?)\b/, "orbit"],
  [/\b(?:astronomie|astronomy|etoiles?|stars?)\b/, "telescope"],
  [/\b(?:photosynthese|photosynthesis|plantes?|plants?)\b/, "leaf"],
  [/\b(?:forets?|forests?|ecosystem\w*)\b/, "trees"],
  [/\b(?:eau|water|hydrolog\w*)\b/, "droplets"],
  [/\b(?:vent|wind|atmosphere)\b/, "wind"],
  [/\b(?:temperature\w*|thermometre\w*)\b/, "thermometer"],
  [/\b(?:montagnes?|mountains?|geologie|geology)\b/, "mountain"],
  [/\b(?:terre|earth|geographie|geography|climat\w*)\b/, "globe"],
  [/\b(?:cartographie|cartography|territoires?)\b/, "map"],
  [/\b(?:coeur|heart|circulation)\b/, "heart-pulse"],
  [/\b(?:cerveau|brain|neurones?|neurons?)\b/, "brain"],
  [/\b(?:os|ossature|squelette|skeleton|bones?)\b/, "bone"],
  [/\b(?:vision|optique|optics|yeux|eyes?)\b/, "eye"],
  [/\b(?:ouie|audition|hearing|oreilles?)\b/, "ear"],
  [/\b(?:lecture|reading|litterature|literature)\b/, "book-open"],
  [/\b(?:langues?|languages?|traduction|translation)\b/, "languages"],
  [/\b(?:ecriture|writing|redaction)\b/, "pen-line"],
  [/\b(?:gouvernement|government|institutions?)\b/, "landmark"],
  [/\b(?:histoire|history|archives?)\b/, "scroll-text"],
  [/\b(?:justice|droit|laws?|equite)\b/, "scale"],
  [/\b(?:monnaie|currency|finance\w*|prix|prices?|couts?)\b/, "coins"],
  [/\b(?:travail|emploi|entreprise|business)\b/, "briefcase-business"],
  [/\b(?:commerce|achats?|shopping)\b/, "shopping-cart"],
  [/\b(?:musique|music|melodie)\b/, "music"],
  [/\b(?:art|arts|peinture|painting|couleurs?)\b/, "palette"],
  [/\b(?:trains?|ferroviaire|rail)\b/, "train-front"],
  [/\b(?:avions?|planes?|aviation)\b/, "plane"],
  [/\b(?:utilisateurs?|users?|equipes?|teams?)\b/, "users"],
  [/\b(?:idees?|ideas?|innovation)\b/, "lightbulb"],
  [/\b(?:temps|time|durees?)\b/, "timer"],
  [/\b(?:ordinateurs?|computers?|informatique|computing)\b/, "monitor"],
];

const modelIcons = {compute:"monitor", storage:"database", network:"network", security:"shield", person:"users"};

function courseIcon(item) {
  const title = item.label.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  return courseIconRules.find(([pattern]) => pattern.test(title))?.[1]
    || (Object.hasOwn(modelIcons, item.icon) ? modelIcons[item.icon] : "diamond");
}

function courseIconImage(item) {
  const ns = "http://www.w3.org/2000/svg";
  const icon = document.createElementNS(ns, "svg");
  icon.classList.add("concept-icon");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS(ns, "use");
  shape.setAttribute("href", "/assets/course-icons.svg#" + courseIcon(item));
  icon.append(shape);
  return icon;
}

function renderConceptCards(visual, expanded = false, initial = 0) {
  const figure = node("figure", undefined, "lesson-visual concept-visual");
  const cards = node("div", undefined, "concept-cards");
  const panel = node("section", undefined, "concept-explanation");
  panel.setAttribute("aria-live", "polite");
  const title = node("h3");
  const explanation = node("p");
  const askRow = node("div", undefined, "actions concept-ask-row");
  const askProfBtn = button(t("💬 Faire réexpliquer cette partie par le professeur", "💬 Ask the professor to explain this part"), () => {
    const item = visual.items[selected];
    if (item) void explainDiagramZone(visual, item, selected);
  });
  askProfBtn.className = "para-ask-btn primary";
  askRow.append(askProfBtn);
  const references = node("div");
  panel.append(title, explanation, askRow, references);
  const buttons = visual.items.map((item, index) => {
    const control = button("", () => select(index));
    control.classList.add("concept-card");
    control.title = t("Cliquer pour inspecter · Double-cliquer pour faire expliquer par le professeur", "Click to inspect · Double-click to ask the professor");
    control.addEventListener("dblclick", () => void explainDiagramZone(visual, item, index));
    const icon = courseIconImage(item);
    control.append(icon, node("span", item.label));
    return control;
  });
  let selected = initial;
  function select(index) {
    selected = index;
    const item = visual.items[index];
    buttons.forEach((control, i) => control.setAttribute("aria-pressed", String(i === index)));
    title.textContent = item.label;
    explanation.textContent = item.detail;
    references.replaceChildren(sourceButtons([item.page || visual.page]));
  }
  cards.append(...buttons);
  const relationships = (visual.links || []).flatMap(link => {
    const source = visual.items[link.from - 1];
    const target = visual.items[link.to - 1];
    if (!source || !target) return [];
    return [node("li", source.label + " → " + link.label + " → " + target.label)];
  });
  figure.append(node("figcaption", visual.title), cards, panel);
  if (relationships.length) {
    const list = node("ul", undefined, "concept-relationships");
    list.append(...relationships);
    figure.append(list);
  }
  if (!expanded) {
    const enlarge = button(t("Agrandir le visuel", "Enlarge visual"), () => {
      byId("illustrationDialogTitle").textContent = visual.title;
      byId("illustrationDialogBody").replaceChildren(renderConceptCards(visual, true, selected));
      byId("illustrationDialog").showModal();
    });
    enlarge.classList.add("mindmap-window", "mindmap-maximize");
    figure.insertBefore(enlarge, cards);
  }
  select(initial);
  return figure;
}

function renderVisual(visual) {
  if (visual.kind !== "bars") return renderConceptCards(visual);
  const figure = node("figure", undefined, "lesson-visual");
  figure.append(node("figcaption", visual.title));
  const list = node("ul", undefined, "visual-items bars");
  const maximum = Math.max(1, ...visual.items.map(item => Number(item.detail.replace(",", "."))));
  visual.items.forEach((item, index) => {
    const row = node("li", undefined, "is-interactive-bar");
    row.setAttribute("role", "button");
    row.tabIndex = 0;
    row.title = t("Cliquer pour que le professeur explique cette donnée", "Click to have the professor explain this item");
    const bar = node("meter");
    bar.max = maximum;
    bar.value = Number(item.detail.replace(",", "."));
    bar.setAttribute("aria-label", item.label);
    const askBadge = node("span", "💬", "bar-ask-ico");
    askBadge.setAttribute("aria-hidden", "true");
    row.append(node("span", item.label), bar, node("strong", item.detail), askBadge);
    const trigger = () => {
      list.querySelectorAll("li.is-active-bar").forEach(el => el.classList.remove("is-active-bar"));
      row.classList.add("is-active-bar");
      void explainDiagramZone(visual, item, index);
    };
    row.addEventListener("click", trigger);
    row.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); trigger(); } });
    list.append(row);
  });
  figure.append(
    list,
    node("p", t("🖱️ Graphique interactif : cliquez sur une barre pour que le professeur explique cette valeur.", "🖱️ Interactive chart: click any bar to have the professor explain that value."), "interactive-diagram-hint"),
    sourceButtons([visual.page])
  );
  return figure;
}

function followLatestTurn(container, previousCount) {
  if (container.closest("[hidden]") || container.children.length <= previousCount) return;
  if (document.querySelector("main")?.classList.contains("right-collapsed")) {
    if (container.id === "voiceTranscript") {
      container.lastElementChild?.scrollIntoView({block: "nearest", inline: "nearest"});
    }
    return;
  }
  container.scrollTop = container.scrollHeight;
}

function webSourceBadges(webSources) {
  if (!webSources?.length) return null;
  const list = node("div", undefined, "actions citations web-citations");
  list.append(node("small", t("Sources Web (Wikipédia)", "Web sources (Wikipedia)")));
  webSources.forEach(item => {
    const link = node("a", item.title, "web-source-chip");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    list.append(link);
  });
  return list;
}

const turnView = {
  conversation: {index: -1, showAll: false},
  voiceTranscript: {index: -1, showAll: false},
};

function renderTurnPager(containerId, pagerId, jumpToLatest = false) {
  const container = byId(containerId);
  const pager = byId(pagerId);
  if (!container || !pager) return;
  const items = [...container.children];
  const total = items.length;
  const view = turnView[containerId];
  if (total <= 1) {
    items.forEach(item => item.classList.remove("turn-archived"));
    pager.hidden = true;
    view.index = total - 1;
    return;
  }
  if (jumpToLatest || view.index < 0 || view.index >= total) {
    view.index = total - 1;
  }
  items.forEach((item, idx) => {
    item.classList.toggle("turn-archived", !view.showAll && idx !== view.index);
  });
  pager.hidden = false;
  const nav = node("div", undefined, "turn-pager-nav");
  const prev = button(t("◀ Précédent", "◀ Previous"), () => {
    view.showAll = false;
    view.index = Math.max(0, view.index - 1);
    renderTurnPager(containerId, pagerId, false);
  });
  prev.disabled = !view.showAll && view.index <= 0;
  const info = node("span",
    view.showAll
      ? t("Tous les échanges (" + total + ")", "All turns (" + total + ")")
      : t("Échange " + (view.index + 1) + " / " + total, "Turn " + (view.index + 1) + " / " + total),
    "turn-pager-info");
  const next = button(t("Suivant ▶", "Next ▶"), () => {
    view.showAll = false;
    view.index = Math.min(total - 1, view.index + 1);
    renderTurnPager(containerId, pagerId, false);
  });
  next.disabled = !view.showAll && view.index >= total - 1;
  nav.append(prev, info, next);
  const toggle = button(
    view.showAll ? t("1 par 1", "Focused view") : t("Tout voir", "Show all"),
    () => {
      view.showAll = !view.showAll;
      renderTurnPager(containerId, pagerId, false);
    }
  );
  pager.replaceChildren(nav, toggle);
}

function showConversation(turns) {
  const previousTutorCount = byId("conversation").children.length;
  const previousVoiceCount = byId("voiceTranscript").children.length;
  state.lastSpeech = turns.length ? {text: turns.at(-1).answer, language: turns.at(-1).language || byId("language").value} : null;
  byId("conversation").replaceChildren(...turns.map(turn => {
    const block = node("article", undefined, "turn");
    block.append(node("p", String(turn.question || "").split(/\n\n(?:Enseigne en t’appuyant sur le tableau\.|Teach using the board\.)/)[0], "learner"), node("div", turn.answer, "answer"),
      sourceButtons(turn.sources));
    const webLinks = webSourceBadges(turn.web_sources);
    if (webLinks) block.append(webLinks);
    if (turn.visual) block.append(turn.illustration ? renderIllustration(turn.visual) : renderVisual(turn.visual));
    return block;
  }));
  byId("voiceTranscript").replaceChildren(...turns.filter(turn => turn.conversational).map(turn => {
    const block = node("article", undefined, "turn");
    block.append(node("p", String(turn.question || "").split(/\n\n(?:Enseigne en t’appuyant sur le tableau\.|Teach using the board\.)/)[0], "learner"), node("div", turn.answer, "answer"),
      sourceButtons(turn.sources));
    const webLinks = webSourceBadges(turn.web_sources);
    if (webLinks) block.append(webLinks);
    return block;
  }));
  renderTurnPager("conversation", "tutorPager", true);
  renderTurnPager("voiceTranscript", "voicePager", true);
  followLatestTurn(byId("conversation"), previousTutorCount);
  followLatestTurn(byId("voiceTranscript"), previousVoiceCount);
}

async function sendTutor(mode, question, pages = [], visual = false, automatic = false, illustration = false, signal, conversational = Boolean(signal), onReply, chapter, deferVisual = false, generateImage = false, prepareQuiz = false, preparedSourceId = null, preparedLessonId = null) {
  if (mode === "question" && !automatic) window.showStudyAnswer?.();
  const requestId = newTutorRequestId();
  const epoch = nextTutorEpoch();
  const web_fallback = Boolean(byId("allowWebFallback")?.checked);
  const source_mode = mode === "question" && !conversational ? state.sourceMode : "source";
  let result;
  try {
    result = await api("/study/tutor", {data: {...context(), mode, source_mode, question, pages, visual, illustration, generate_image: Boolean(generateImage), conversational, web_fallback, chapter, prepare_quiz: prepareQuiz, prepared_source_id: preparedSourceId, prepared_lesson_id: preparedLessonId,
      request_id: requestId, session: state.session || null,
      ...(mode === "question" ? {pending_heard: lessonPendingHeard()} : {})}, signal, sendRemote: (!automatic || conversational) && remote()});
  } catch (error) {
    if (epoch !== tutorUiEpoch || signal?.aborted) return null;
    throw error;
  }
  if (epoch !== tutorUiEpoch || signal?.aborted) return result;
  if (result && typeof updateProfessorProviderStatus === "function") updateProfessorProviderStatus(result);
  if (visual && !result.visual) notice(t("Aucun visuel fiable trouvé pour ce passage.", "No reliable visual was available for this passage."));
  state.session = result.session;
  persistSessionState({doc_id:state.doc, session_id:state.session},{immediate:true});
  byId("question").value = "";
  if (!signal?.aborted) onReply?.(result);
  await loadDashboard();
  let explainedVisualFullscreen = false;
  if (!deferVisual) {
    if (visual && result.visual && !document.querySelector("main")?.classList.contains("right-collapsed")) {
      byId("conversation").lastElementChild?.querySelector(".lesson-visual")?.scrollIntoView({block: "nearest"});
    }
    if (result.visual) {
      const isIllus = Boolean(result.illustration || result.visual.kind !== "bars");
      showReaderVisual(result.visual, isIllus);
      if ((visual || result.illustration) && !voiceSession && !conversational && !onReply && (!navigator.webdriver || window.__testAllowFullscreenVisual)) {
        explainedVisualFullscreen = true;
        await presentFullscreenVisual(result.visual, {
          isIllustration: isIllus,
          narration: spokenText(result.answer || "") || buildVisualNarration(result.visual, result.language || byId("language")?.value || "fr"),
          language: result.language || byId("language")?.value || "fr",
          autoExplain: true,
        });
      }
    }
  }
  if (result.answer && preview && !onReply) {
    const citedPage = result.sources?.[0] || selectedPage();
    const spoken = spokenText(result.answer);
    highlightReaderSection(result.answer, citedPage, {
      caption: spoken,
      speaking: false,
      clips: speechClips(spoken, result.language || byId("language").value),
      activeClip: 0,
    });
  }
  if (byId("autoRead").checked && !voiceSession && !conversational && !onReply && !deferVisual && !explainedVisualFullscreen) playTutorReply(state.lastSpeech);
  return result;
}

let readerQuizForced = false;

function buildQuizDebrief(quiz) {
  const res = quiz?.result;
  if (!res || !Array.isArray(res.details)) return null;
  const isEn = byId("language")?.value === "en";
  const isExam = Boolean(quiz.exam);
  const total = Math.max(1, Number(res.total) || res.details.length);
  const correct = Number(res.correct) || 0;
  const pct = Math.round((correct / total) * 100);
  const answers = Array.isArray(res.answers) ? res.answers : [];

  const unitTitleForPage = page => {
    const p = Number(page) || 1;
    const ch = courseOutlineChapters.find(c => p >= c.start && p <= c.end);
    return ch?.title ? String(ch.title).trim() : "";
  };

  const strengths = [];
  const weaknesses = [];
  const weakPageMap = new Map();

  res.details.forEach((row, index) => {
    const userIdx = answers[index];
    const ok = quizRowOk(row, userIdx);
    const page = Number(row.page) || 1;
    const unitTitle = unitTitleForPage(page);
    const entry = {
      index: index + 1,
      question: String(row.question || "").replace(/\s+/g, " ").trim(),
      chosen: quizChosenText(row, userIdx),
      expected: quizExpectedText(row),
      explanation: String(row.explanation || "").replace(/\s+/g, " ").trim(),
      page,
      unitTitle,
    };
    if (ok) {
      strengths.push(entry);
    } else {
      weaknesses.push(entry);
      if (!weakPageMap.has(page)) weakPageMap.set(page, unitTitle);
    }
  });

  const weakPages = [...weakPageMap.entries()].sort((a, b) => a[0] - b[0]);
  const scaledScore = Math.round((correct / total) * 1000);
  const passingScore = 700;
  const passed = scaledScore >= passingScore;
  const tier = pct >= 80 ? "is-high" : pct >= 50 ? "is-mid" : "is-low";

  let verdict = "";
  let planSteps = [];
  if (weaknesses.length === 0) {
    verdict = isEn
      ? `Excellent work! You scored ${correct}/${total} (${pct}%) with zero errors — you have mastered this material.`
      : `Excellent travail ! Vous obtenez ${correct} sur ${total} (${pct} %) sans aucune erreur : les notions testées sont bien maîtrisées.`;
    planSteps = [
      isEn ? "Move on to the next chapter or try a more advanced difficulty level."
           : "Vous pouvez passer au chapitre suivant ou augmenter le niveau de difficulté.",
    ];
  } else if (pct >= 75) {
    verdict = isEn
      ? `Solid score (${correct}/${total}, ${pct}%). Only ${weaknesses.length} point(s) need quick clarification.`
      : `Bon résultat (${correct}/${total}, ${pct} %). Il reste seulement ${weaknesses.length} point(s) précis à consolider.`;
    planSteps = [
      isEn ? "Review the missed explanation(s) below and open the cited page(s) to lock in the distinction."
           : "Relisez les explications ciblées ci-dessous et vérifiez les pages citées pour ancrer la différence.",
      isEn ? "Retake a quick exam once reviewed to hit 100%."
           : "Refaites un examen rapide juste après pour viser les 100 %.",
    ];
  } else if (pct >= 50) {
    verdict = isEn
      ? `Encouraging progress (${correct}/${total}, ${pct}%), but ${weaknesses.length} concept(s) were misunderstood and need reinforcement.`
      : `Progression encourageante (${correct}/${total}, ${pct} %), mais ${weaknesses.length} notion(s) restent fragiles et méritent d’être reprises.`;
    planSteps = [
      isEn ? "Re-read the weak sections listed below with your AI professor."
           : "Reprenez les sections faibles listées ci-dessous avec votre professeur IA.",
      isEn ? "Pay close attention to why your chosen answer differed from the expected one."
           : "Comparez bien votre choix avec la bonne réponse pour éviter de reproduire la confusion.",
      isEn ? "Launch a fresh Exam Mode run to validate your improvement."
           : "Relancez ensuite un Mode Examen pour valider vos progrès.",
    ];
  } else {
    verdict = isEn
      ? `You scored ${correct}/${total} (${pct}%). Several core concepts are not yet solid — let’s review each mistake together step by step.`
      : `Vous obtenez ${correct}/${total} (${pct} %). Plusieurs notions clés ne sont pas encore acquises : reprenons chaque erreur ensemble étape par étape.`;
    planSteps = [
      isEn ? "Start by revisiting the first weak page below using the guided course narration."
           : "Commencez par revoir la première page faible ci-dessous avec la lecture guidée du cours.",
      isEn ? "Ask the professor in Live Voice or Tutor mode to re-explain any concept that still feels unclear."
           : "Demandez au professeur (en mode Tuteur ou Voix) de réexpliquer avec un exemple concret les points flous.",
      isEn ? "Redo the exam after reviewing to measure your progress."
           : "Refaites l’examen après cette révision pour mesurer votre progression.",
    ];
  }

  // Natural conversational script spoken by the AI Avatar (Nova / Atlas)
  const parts = [];
  if (isEn) {
    parts.push(isExam
      ? `Your certification exam is complete! You scored ${correct} out of ${total}, which is ${scaledScore} out of 1000 — ${passed ? "above the 700 passing threshold, congratulations!" : "below the 700 passing score, so let us strengthen the weak points."}`
      : `Your quiz is complete! You scored ${correct} out of ${total}, which is ${pct} percent.`);
    if (weaknesses.length === 0) {
      parts.push("Congratulations! You answered every single question correctly. You have a strong grasp of this topic and are ready to move on to the next lesson.");
    } else {
      if (strengths.length > 0) {
        parts.push(`You already have a good handle on ${strengths.length} question${strengths.length > 1 ? "s" : ""}. Now let us look closely at what you missed so you understand it completely.`);
      } else {
        parts.push("Do not worry, mistakes are the fastest way to learn. Let us walk through each missed question together.");
      }
      weaknesses.slice(0, 6).forEach(w => {
        const cleanQ = w.question.replace(/____/g, "the blank").slice(0, 140);
        const why = w.explanation ? ` Here is why: ${w.explanation.slice(0, 220)}` : "";
        parts.push(`On question ${w.index}, about ${cleanQ}, you selected ${w.chosen}, whereas the correct answer is ${w.expected}.${why}`);
      });
      if (weaknesses.length > 6) {
        parts.push(`There are ${weaknesses.length - 6} additional missed questions listed on screen for your review.`);
      }
      const pageList = weakPages.slice(0, 5).map(([p, title]) => title ? `page ${p} (${title})` : `page ${p}`).join(", ");
      parts.push(`Your main areas to strengthen are on ${pageList}. I recommend reviewing those pages carefully, then retaking the exam to confirm your mastery.`);
    }
  } else {
    parts.push(isExam
      ? `Votre examen de certification est terminé ! Vous obtenez ${correct} sur ${total}, soit un score de ${scaledScore} sur 1000 — ${passed ? "au-dessus du seuil de réussite de 700, bravo !" : "en dessous du seuil de réussite de 700, reprenons ensemble vos points faibles."}`
      : `Votre quiz est terminé ! Vous obtenez ${correct} sur ${total}, soit ${pct} pour cent.`);
    if (weaknesses.length === 0) {
      parts.push("Félicitations ! Vous avez répondu juste à toutes les questions. Ces notions sont parfaitement maîtrisées, vous pouvez avancer vers la suite du cours.");
    } else {
      if (strengths.length > 0) {
        parts.push(`Vous maîtrisez déjà ${strengths.length} point${strengths.length > 1 ? "s" : ""}. Analysons maintenant vos erreurs pour comprendre exactement ce qui a bloqué.`);
      } else {
        parts.push("Ne vous découragez pas : chaque erreur est l’occasion de progresser rapidement. Reprenons ensemble ce que vous n’avez pas encore assimilé.");
      }
      weaknesses.slice(0, 6).forEach(w => {
        const cleanQ = w.question.replace(/____/g, "le passage manquant").slice(0, 140);
        const why = w.explanation ? ` Voici pourquoi : ${w.explanation.slice(0, 220)}` : "";
        parts.push(`À la question ${w.index}, concernant ${cleanQ}, vous avez répondu « ${w.chosen} », alors que la bonne réponse était « ${w.expected} ».${why}`);
      });
      if (weaknesses.length > 6) {
        parts.push(`Vous retrouverez également les ${weaknesses.length - 6} autres erreurs détaillées juste sous vos yeux.`);
      }
      const pageList = weakPages.slice(0, 5).map(([p, title]) => title ? `page ${p} (${title})` : `page ${p}`).join(", ");
      parts.push(`Vos principales faiblesses à retravailler se trouvent à la ${pageList}. Je vous conseille de revoir ces passages, puis de refaire un examen pour valider vos acquis !`);
    }
  }

  return {
    correct, total, pct, scaledScore, passingScore, passed, isExam, tier, verdict, strengths, weaknesses, weakPages, planSteps,
    spokenScript: parts.join(" "),
  };
}

let lastAnnouncedQuizId = "";

function announceQuizStart(quiz) {
  if (!quiz || quiz.result) return;
  if (quiz.id && quiz.id === lastAnnouncedQuizId) return;
  lastAnnouncedQuizId = quiz.id || "";
  if (navigator.webdriver && !window.__testAllowAutoQuizVoice) return;
  const lang = byId("language")?.value || "fr";
  const qCount = Array.isArray(quiz.questions) ? quiz.questions.length : 0;
  const isExam = Boolean(quiz.exam);
  const isOfficial = Boolean(quiz.official_knowledge_check);
  let script;
  if (lang === "en") {
    script = isExam
      ? `Here is your exam with ${qCount} questions. Answer every question on screen, then click "Submit answers" at the bottom. As soon as I receive your answers, I will automatically debrief your results and explain any mistakes.`
      : isOfficial
      ? `Here is the official interactive knowledge check with ${qCount} questions. Answer each question carefully, then click "Submit answers" at the end so I can immediately debrief your answers.`
      : `Here is your quiz with ${qCount} questions. Answer the questions on screen, then click "Submit answers" at the end so I can automatically review and debrief your results.`;
  } else {
    script = isExam
      ? `Voici votre examen de ${qCount} questions. Prenez le temps de répondre à toutes les questions à l’écran, puis cliquez sur « Remettre mes réponses » en bas pour envoyer vos réponses. Dès réception, je vous ferai automatiquement le débriefing complet.`
      : isOfficial
      ? `Voici la vérification des connaissances officielle avec ${qCount} questions interactives. Répondez calmement à chaque question, puis cliquez sur « Remettre mes réponses » à la fin pour envoyer vos réponses : je lancerai immédiatement votre débriefing.`
      : `Voici le quiz de ${qCount} questions ! Répondez aux questions affichées à l’écran, puis cliquez sur « Remettre mes réponses » à la fin pour envoyer vos réponses. Dès que je les reçois, je vous ferai automatiquement le débriefing.`;
  }
  notice(t(
    "🎙️ Le professeur présente le quiz — répondez puis cliquez sur « Remettre mes réponses ».",
    "🎙️ Professor is presenting the quiz — answer and click \"Submit answers\"."
  ));
  void play({
    text: script,
    language: lang,
    continuous: false,
    mount: byId("tutorAudio"),
    audioStatus: byId("tutorAudioStatus"),
  });
}

async function speakQuizDebrief(quiz) {
  const debrief = buildQuizDebrief(quiz);
  if (!debrief?.spokenScript) return false;
  const language = byId("language")?.value || "fr";
  notice(t(
    "🎓 Votre professeur Avatar analyse vos réponses et explique vos erreurs…",
    "🎓 Your Avatar professor is reviewing your answers and explaining each mistake…"
  ));
  return play({
    text: debrief.spokenScript,
    language,
    continuous: false,
    mount: byId("tutorAudio"),
    audioStatus: byId("tutorAudioStatus"),
  });
}

function renderQuizDebriefCard(quiz) {
  const debrief = buildQuizDebrief(quiz);
  if (!debrief) return null;
  const card = node("section", undefined, "quiz-debrief-card " + debrief.tier);
  const head = node("div", undefined, "debrief-head");
  const titleWrap = node("div", undefined, "debrief-title-wrap");
  titleWrap.append(
    node("span", debrief.isExam
      ? t("🎓 Débriefing d’examen · Professeur Avatar", "🎓 Exam Debrief · Avatar Professor")
      : t("💡 Analyse des réponses · Professeur Avatar", "💡 Answer Analysis · Avatar Professor"),
      "debrief-badge"),
    node("h3", debrief.weaknesses.length === 0
      ? t("Maîtrise confirmée !", "Mastery Confirmed!")
      : t("Bilan personnalisé, erreurs et faiblesses", "Personalized Review, Mistakes & Weaknesses"))
  );
  const scorePill = node("span",
    debrief.isExam ? `${debrief.scaledScore} / 1000 · ${debrief.pct} %` : `${debrief.correct} / ${debrief.total} · ${debrief.pct} %`,
    "debrief-score-pill " + debrief.tier);
  head.append(titleWrap, scorePill);
  card.append(head);
  if (debrief.isExam) {
    const certBanner = node("div", undefined, "cert-score-banner " + (debrief.passed ? "is-pass" : "is-fail"));
    certBanner.append(
      node("span", debrief.passed
        ? t(`🏆 RÉUSSI · ${debrief.scaledScore} / 1000 (Seuil officiel : ${debrief.passingScore})`, `🏆 PASSED · ${debrief.scaledScore} / 1000 (Passing score: ${debrief.passingScore})`)
        : t(`⚠️ NON ATTEINT · ${debrief.scaledScore} / 1000 (Seuil officiel : ${debrief.passingScore})`, `⚠️ NOT PASSED · ${debrief.scaledScore} / 1000 (Passing score: ${debrief.passingScore})`)),
      node("span", t(`${debrief.correct}/${debrief.total} bonnes réponses`, `${debrief.correct}/${debrief.total} correct`))
    );
    card.append(certBanner);
  }
  card.append(node("p", debrief.verdict, "debrief-verdict"));

  // Strengths summary
  const strengthsBox = node("div", undefined, "debrief-section debrief-strengths");
  strengthsBox.append(
    node("h4", t(`✅ Points maîtrisés (${debrief.strengths.length}/${debrief.total})`, `✅ Mastered Concepts (${debrief.strengths.length}/${debrief.total})`)),
    node("p", debrief.strengths.length
      ? debrief.strengths.slice(0, 4).map(s => `Q${s.index} (p. ${s.page})`).join(" · ") + (debrief.strengths.length > 4 ? " …" : "")
      : t("Aucune notion encore validée sur cette série — reprenons les bases ensemble.", "No concepts validated yet on this run — let’s rebuild the foundations together."))
  );
  card.append(strengthsBox);

  // Weaknesses & per-mistake breakdown
  if (debrief.weaknesses.length > 0) {
    const weakBox = node("div", undefined, "debrief-section debrief-weaknesses");
    weakBox.append(node("h4", t(
      `⚠️ Ce qui n’a pas été compris (${debrief.weaknesses.length} erreur${debrief.weaknesses.length > 1 ? "s" : ""})`,
      `⚠️ What Needs Work (${debrief.weaknesses.length} mistake${debrief.weaknesses.length > 1 ? "s" : ""})`
    )));
    const list = node("div", undefined, "debrief-mistake-list");
    debrief.weaknesses.forEach(w => {
      const item = node("div", undefined, "debrief-mistake-item");
      const qHead = node("strong", `Q${w.index}. ${w.question}`);
      const diff = node("p",
        t(`❌ Votre réponse : ${w.chosen}  →  ✅ Bonne réponse : ${w.expected}`,
          `❌ Your answer: ${w.chosen}  →  ✅ Right answer: ${w.expected}`),
        "debrief-diff");
      const exp = node("p", w.explanation || t("Revoyez ce passage dans le support.", "Review this passage in the course."), "debrief-why");
      item.append(qHead, diff, exp, sourceButtons([w.page]));
      list.append(item);
    });
    weakBox.append(list);
    card.append(weakBox);
  }

  // Action plan & weak pages
  const planBox = node("div", undefined, "debrief-section debrief-plan");
  planBox.append(node("h4", t("🎯 Plan de révision & ce qu’il faut refaire", "🎯 Revision Plan & What to Redo")));
  if (debrief.weakPages.length > 0) {
    const pagesSummary = debrief.weakPages.map(([p, title]) => title ? `p. ${p} (${title})` : `p. ${p}`).join(" · ");
    planBox.append(node("p", t("Passages faibles détectés : ", "Detected weak sections: ") + pagesSummary, "debrief-weak-pages"));
  }
  const ul = node("ul", undefined, "debrief-plan-list");
  debrief.planSteps.forEach(step => ul.append(node("li", step)));
  planBox.append(ul);
  card.append(planBox);

  // Avatar speech & retry controls
  const actions = node("div", undefined, "actions debrief-actions");
  const listenBtn = button(t("🔊 Écouter le débriefing (Avatar)", "🔊 Listen to Avatar Debrief"), () => {
    void speakQuizDebrief(quiz);
  });
  listenBtn.classList.add("primary");
  const stopBtn = button(t("⏹ Stop", "⏹ Stop"), () => stopSpeaking());
  actions.append(listenBtn, stopBtn);
  if (debrief.weaknesses.length > 0) {
    const firstWeak = debrief.weaknesses[0];
    const reviewBtn = button(
      t(`🎓 Refaire le cours sur ma 1re faiblesse (p. ${firstWeak.page})`, `🎓 Re-teach 1st Weakness (p. ${firstWeak.page})`),
      () => void run(() => reteachWeakness(firstWeak))
    );
    reviewBtn.classList.add("exam-launch-btn");
    actions.append(reviewBtn);

    const sm2Btn = button(
      t(`📅 Réviser mes faiblesses (SM-2)`, `📅 Review Weaknesses (SM-2)`),
      () => {
        showPanel("cards");
        const mainEl = document.querySelector("main");
        if (mainEl?.classList.contains("right-collapsed")) {
          mainEl.classList.remove("right-collapsed");
          byId("toggleRightPanel")?.setAttribute("aria-pressed", "false");
        }
        byId("cardView")?.scrollIntoView({behavior: "smooth", block: "start"});
      }
    );
    actions.append(sm2Btn);
  }
  const printReportBtn = button(t("🖨️ Bilan PDF", "🖨️ Print PDF Report"), () => {
    const docName = byId("documents")?.selectedOptions?.[0]?.textContent || "Cours";
    const scoreLine = debrief.isExam
      ? `${debrief.scaledScore} / 1000 (${debrief.passed ? t("RÉUSSI", "PASSED") : t("NON ATTEINT", "NOT PASSED")} · ${t("Seuil", "Passing")} ${debrief.passingScore}) — ${debrief.correct}/${debrief.total} (${debrief.pct} %)`
      : `${debrief.correct} / ${debrief.total} (${debrief.pct} %)`;
    const mistakesHtml = debrief.weaknesses.length
      ? `<h2>${escapePrintHtml(t("Erreurs et explications détaillées", "Mistakes & Detailed Explanations"))}</h2>` +
        debrief.weaknesses.map(w => `<div class="card"><strong>Q${w.index}. ${escapePrintHtml(w.question)}</strong><p>❌ ${escapePrintHtml(w.chosen)} → ✅ ${escapePrintHtml(w.expected)}</p><p>${escapePrintHtml(w.explanation || "")}</p><p class="meta">Page ${w.page}</p></div>`).join("")
      : `<div class="card">✅ ${escapePrintHtml(t("Aucune erreur détectée — maîtrise complète !", "Zero mistakes — full mastery!"))}</div>`;
    const planHtml = `<h2>${escapePrintHtml(t("Plan de révision", "Revision Plan"))}</h2><ul>${debrief.planSteps.map(s => `<li>${escapePrintHtml(s)}</li>`).join("")}</ul>`;
    openPrintableStudySheet(
      `${debrief.isExam ? t("Bilan Examen Certification", "Certification Exam Report") : t("Bilan Quiz", "Quiz Report")} — ${docName}`,
      `<p class="meta">${escapePrintHtml(new Date().toLocaleString())}</p><div class="score-box ${debrief.passed ? "pass" : "fail"}">${escapePrintHtml(scoreLine)}</div><p>${escapePrintHtml(debrief.verdict)}</p>${mistakesHtml}${planHtml}`
    );
  });
  actions.append(printReportBtn);
  const retryQuizBtn = button(t("🔄 Refaire un quiz", "🔄 Retake Quiz"), event => {
    const btn = event.currentTarget;
    btn.disabled = true;
    btn.textContent = t("⏳ Nouveau quiz…", "⏳ New quiz…");
    const weakPages = debrief.weakPages.map(([p]) => p);
    void run(async () => {
      try {
        await newQuiz(false, {pages: weakPages.length ? weakPages : null, showInReader: !byId("readerQuizDock")?.hidden});
      } finally {
        btn.disabled = false;
        btn.textContent = t("🔄 Refaire un quiz", "🔄 Retake Quiz");
      }
    }, t("📝 Génération d’un nouveau quiz…", "📝 Generating new quiz…"));
  });
  const retryExamBtn = button(t("🎓 Refaire un examen", "🎓 Retake Exam"), event => {
    const btn = event.currentTarget;
    btn.disabled = true;
    btn.textContent = t("⏳ Nouvel examen…", "⏳ New exam…");
    void run(async () => {
      try {
        await newQuiz(true, {showInReader: !byId("readerQuizDock")?.hidden});
      } finally {
        btn.disabled = false;
        btn.textContent = t("🎓 Refaire un examen", "🎓 Retake Exam");
      }
    }, t("🎓 Génération d’un nouvel examen…", "🎓 Generating new exam…"));
  });
  actions.append(retryQuizBtn, retryExamBtn);
  card.append(actions);
  return card;
}

let lastExplainedChapter = null;
let dismissedReaderQuizId = "";

function dismissReaderQuiz() {
  readerQuizForced = false;
  if (state.quiz) dismissedReaderQuizId = state.quiz;
  const dock = byId("readerQuizDock");
  const body = byId("readerQuizBody");
  if (dock) dock.hidden = true;
  if (body) body.replaceChildren();
}

function buildCourseMemory(quizzes = state.data?.quizzes || []) {
  const graded = (Array.isArray(quizzes) ? quizzes : []).filter(q => q?.result && Array.isArray(q.result.details));
  const unitTitleForPage = page => {
    const p = Number(page) || 1;
    const ch = courseOutlineChapters.find(c => p >= c.start && p <= c.end);
    return ch?.title ? String(ch.title).trim() : (preview?.units?.[p - 1]?.title || "");
  };
  const byPage = new Map();
  let totalCorrect = 0;
  let totalQuestions = 0;

  graded.forEach(quiz => {
    const answers = Array.isArray(quiz.result.answers) ? quiz.result.answers : [];
    quiz.result.details.forEach((row, idx) => {
      const page = Number(row.page) || 1;
      const ok = quizRowOk(row, answers[idx]);
      totalQuestions += 1;
      if (ok) totalCorrect += 1;
      let bucket = byPage.get(page);
      if (!bucket) {
        bucket = {
          page,
          title: unitTitleForPage(page) || t("Page " + page, "Page " + page),
          attempts: 0,
          correct: 0,
          wrong: 0,
          missed: [],
        };
        byPage.set(page, bucket);
      }
      bucket.attempts += 1;
      if (ok) {
        bucket.correct += 1;
      } else {
        bucket.wrong += 1;
        const qText = String(row.question || "").replace(/\s+/g, " ").trim();
        if (!bucket.missed.some(m => m.question === qText)) {
          bucket.missed.push({
            index: idx + 1,
            question: qText,
            chosen: quizChosenText(row, answers[idx]),
            expected: quizExpectedText(row),
            explanation: String(row.explanation || "").replace(/\s+/g, " ").trim(),
            page,
            unitTitle: bucket.title,
          });
        }
      }
    });
  });

  const sections = [...byPage.values()].map(b => ({
    ...b,
    pct: b.attempts ? Math.round((b.correct / b.attempts) * 100) : 0,
  }));
  const strengths = sections
    .filter(s => s.correct > 0 && s.pct >= 75)
    .sort((a, b) => b.pct - a.pct || b.correct - a.correct);
  const weaknesses = sections
    .filter(s => s.wrong > 0 && s.pct < 75)
    .sort((a, b) => a.pct - b.pct || b.wrong - a.wrong);
  const overallPct = totalQuestions ? Math.round((totalCorrect / totalQuestions) * 100) : 0;

  return {
    quizCount: graded.length,
    totalCorrect,
    totalQuestions,
    overallPct,
    strengths,
    weaknesses,
    weakPages: weaknesses.map(w => w.page),
  };
}

async function speakCourseMemoryBriefing() {
  const mem = buildCourseMemory();
  const isEn = byId("language")?.value === "en";
  if (!mem.totalQuestions) {
    notice(t("Faites au moins un quiz pour que le professeur mémorise vos forces et faiblesses.", "Complete at least one quiz so the professor can track your strengths and weaknesses."));
    return false;
  }
  const parts = [];
  if (isEn) {
    parts.push(`Here is your cumulative course assessment across ${mem.quizCount} completed quiz${mem.quizCount > 1 ? "zes" : ""}: ${mem.totalCorrect} out of ${mem.totalQuestions} correct, or ${mem.overallPct} percent.`);
    if (mem.strengths.length) {
      parts.push(`Your strongest topics are: ${mem.strengths.slice(0, 4).map(s => `${s.title} at ${s.pct} percent`).join(", ")}.`);
    }
    if (mem.weaknesses.length) {
      parts.push(`Your remaining weak areas to review are: ${mem.weaknesses.slice(0, 4).map(w => `${w.title} (page ${w.page}, ${w.wrong} mistake${w.wrong > 1 ? "s" : ""})`).join(", ")}. Click any weakness and I will re-teach that lesson clearly from scratch.`);
    } else {
      parts.push("You have no remaining weak areas detected — congratulations on mastering this course!");
    }
  } else {
    parts.push(`Voici votre bilan cumulé sur l’ensemble du cours après ${mem.quizCount} quiz : ${mem.totalCorrect} bonnes réponses sur ${mem.totalQuestions}, soit ${mem.overallPct} pour cent.`);
    if (mem.strengths.length) {
      parts.push(`Vos points forts maîtrisés sont : ${mem.strengths.slice(0, 4).map(s => `${s.title} à ${s.pct} pour cent`).join(", ")}.`);
    }
    if (mem.weaknesses.length) {
      parts.push(`Vos faiblesses mémorisées à retravailler concernent : ${mem.weaknesses.slice(0, 4).map(w => `${w.title} (page ${w.page}, ${w.wrong} erreur${w.wrong > 1 ? "s" : ""})`).join(", ")}. Cliquez sur une faiblesse pour que je refasse le cours simplement sur cette partie !`);
    } else {
      parts.push("Aucune faiblesse restante n’a été détectée : bravo pour votre maîtrise complète du cours !");
    }
  }
  return play({
    text: parts.join(" "),
    language: isEn ? "en" : "fr",
    continuous: false,
    mount: byId("tutorAudio"),
    audioStatus: byId("tutorAudioStatus"),
  });
}

async function reteachWeakness(weakItem) {
  if (!weakItem) return;
  const page = Number(weakItem.page) || selectedPage();
  const title = weakItem.unitTitle || weakItem.title || preview?.units?.[page - 1]?.title || t("Page " + page, "Page " + page);
  const sampleMissed = weakItem.question
    ? weakItem
    : (Array.isArray(weakItem.missed) && weakItem.missed[0] ? weakItem.missed[0] : null);

  dismissReaderQuiz();
  stopSpeaking();
  window.enterCourseFocusMode?.();
  showReaderVisual(null);
  closeFullscreenVisual({stopAudio: false});
  clearReaderHighlight();
  showPanel("tutor");
  if (preview) await displayPage(page);
  scrollReaderToTop();

  const isEn = byId("language")?.value === "en";
  let prompt;
  if (sampleMissed) {
    prompt = isEn
      ? `The student missed a quiz question on "${title}" (page ${page}). Question: "${sampleMissed.question}". They answered "${sampleMissed.chosen}" instead of "${sampleMissed.expected}". Re-teach this exact part of the course from the fundamentals in very clear, encouraging language with a concrete analogy and example, and clearly explain why "${sampleMissed.expected}" is correct.`
      : `L’élève n’a pas encore compris une notion du chapitre « ${title} » (page ${page}). Au quiz, à la question « ${sampleMissed.question} », il a répondu « ${sampleMissed.chosen} » au lieu de « ${sampleMissed.expected} ». Refais entièrement le cours sur cette partie en repartant des bases, très simplement et avec bienveillance, en donnant une analogie et un exemple concret, puis explique clairement pourquoi « ${sampleMissed.expected} » est la bonne réponse.`;
  } else {
    prompt = isEn
      ? `The student needs a focused review on "${title}" (page ${page}). Re-teach this section clearly from the fundamentals with a concrete example.`
      : `L’élève a besoin de revoir en profondeur le chapitre « ${title} » (page ${page}). Refais le cours sur cette partie très simplement en repartant des bases avec un exemple concret.`;
  }

  notice(t(`🎓 Reprise complète du cours sur votre faiblesse : ${title} (p. ${page})…`, `🎓 Re-teaching your weak topic: ${title} (p. ${page})…`));
  processingBar.start(t(`🎓 Reprise du cours · ${title}…`, `🎓 Re-teaching · ${title}…`), "lesson", 12);
  let audio;
  let lessonReply = null;
  const chapterRange = {start: page, end: page, title};
  try {
    lessonReply = await sendTutor(
      "lesson", prompt, [page], false, false, false, undefined, false,
      reply => {
        audio = playTutorReply({text: reply.answer, language: reply.language});
      }, chapterRange, true
    );
  } catch (err) {
    // If online provider returned 502/503/429, automatically retry locally (sendRemote=false) so re-teaching NEVER fails silently!
    try {
      lessonReply = await sendTutor(
        "lesson", prompt, [page], false, true, false, undefined, false,
        reply => {
          audio = playTutorReply({text: reply.answer, language: reply.language});
        }, chapterRange, true
      );
    } catch {
      // Ultimate guaranteed offline pedagogical fallback spoken directly by the Avatar
      const fallbackSpeech = sampleMissed
        ? (isEn
          ? `Let us review "${title}" (page ${page}) together. On the question "${sampleMissed.question}", you chose "${sampleMissed.chosen}", while the correct answer is "${sampleMissed.expected}". ${sampleMissed.explanation || "Read the highlighted passage on screen carefully and notice why this option matches the course."}`
          : `Reprenons ensemble le chapitre « ${title} » à la page ${page}. Sur la question « ${sampleMissed.question} », vous avez choisi « ${sampleMissed.chosen} », alors que la bonne réponse est « ${sampleMissed.expected} ». ${sampleMissed.explanation || "Relisez bien le passage affiché à l’écran pour ancrer cette notion."}`)
        : (isEn
          ? `Let us review "${title}" on page ${page} carefully before taking another quiz.`
          : `Reprenons attentivement la page ${page} (${title}) avant de refaire un quiz.`);
      audio = playTutorReply({text: fallbackSpeech, language: isEn ? "en" : "fr"});
    }
  }
  const completedText = await audio;
  if (lessonReply?.visual) {
    showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
    if (completedText) {
      await presentFullscreenVisual(lessonReply.visual, {
        isIllustration: Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"),
        language: lessonReply.language || byId("language").value,
        autoExplain: true,
      });
      showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
    }
  }
  rememberExplainedChapter(title, page, lessonReply);
  notice(t(
    `✅ Explication renforcée terminée pour « ${title} ». Cliquez sur « Quiz du chapitre » pour valider votre progression !`,
    `✅ Reinforced lesson complete for "${title}". Click "Chapter quiz" to test your mastery!`
  ));
}

function rememberExplainedChapter(title, page, lessonReply) {
  const items = Array.isArray(lessonReply?.visual?.items) ? lessonReply.visual.items : [];
  let keyPoints = items
    .map(it => String(it?.label || "").trim())
    .filter(Boolean)
    .slice(0, 3);
  if (!keyPoints.length && lessonReply?.answer) {
    const firstSents = String(lessonReply.answer)
      .replace(/[#*_`>]+/g, " ")
      .split(/(?<=[.!?])\s+/)
      .map(s => s.trim())
      .filter(s => s.length > 20)
      .slice(0, 2);
    keyPoints = firstSents.map(s => s.slice(0, 95));
  }
  lastExplainedChapter = {
    title: String(title || t("Page " + page, "Page " + page)).trim(),
    page: Number(page) || 1,
    keyPoints,
  };
}

function chapterRecap(reply) {
  const items = (reply?.visual?.items || [])
    .filter(item => item?.label?.trim() && item?.detail?.trim()
      && !/^(?:extrait|excerpt|scène|scene|point|objectif|objective|exemple|example)(?:\s+\d+)?\s*[:.]?$/iu.test(item.label.trim()))
    .slice(0, 3);
  if (items.length >= 2) {
    const positions = new Map(items.map((item, index) => [reply.visual.items.indexOf(item) + 1, index + 1]));
    const links = (reply.visual.links || [])
      .filter(link => positions.has(link.from) && positions.has(link.to))
      .map(link => ({...link, from: positions.get(link.from), to: positions.get(link.to)}));
    return {
      answer: items.map(item => `**${item.label.replace(/\*\*/g, "")}**. ${item.detail}`).join("\n\n"),
      visual: {...reply.visual, items, links},
    };
  }
  const text = spokenText(reply?.answer || "");
  const sentences = typeof Intl.Segmenter === "function"
    ? [...new Intl.Segmenter(reply?.language || "fr", {granularity: "sentence"}).segment(text)].map(item => item.segment.trim())
    : text.split(/(?<=[.!?])\s+/);
  return {answer: sentences.filter(sentence => sentence.length >= 35).slice(0, 3).join("\n\n"), visual: null};
}

function playChapterRecap(reply, language) {
  const recap = chapterRecap(reply);
  return recap.answer ? window.ProfesseurBoard.narrateLesson({
    ...recap,
    title: t("À retenir", "Key takeaways"),
    language,
  }) : true;
}

function buildChapterTransitionBriefing(nextTitle, nextPage, language = byId("language")?.value || "fr") {
  if (!lastExplainedChapter || lastExplainedChapter.page === Number(nextPage)) return "";
  const prev = lastExplainedChapter;
  const pts = prev.keyPoints.length
    ? prev.keyPoints.join(", ")
    : (language === "en" ? "the core concepts and practical examples" : "les notions essentielles et l’exemple pratique");
  if (language === "en") {
    return `Quick recap before moving on: we have finished "${prev.title}", where we covered ${pts}. Now let’s move to the next chapter: ${nextTitle}.`;
  }
  return `Petit bilan avant de continuer : le chapitre « ${prev.title} » est bien terminé, nous y avons vu ${pts}. Passons maintenant au nouveau chapitre : ${nextTitle}.`;
}

function renderCourseMemoryCard() {
  const mem = buildCourseMemory();
  if (!mem.totalQuestions) return null;
  const card = node("section", undefined, "course-memory-card");
  const head = node("div", undefined, "debrief-head");
  const tw = node("div", undefined, "debrief-title-wrap");
  tw.append(
    node("span", t("🧠 Mémoire du Professeur · Bilan cumulé du cours", "🧠 Professor Memory · Cumulative Course Mastery"), "debrief-badge"),
    node("h3", t(`Forces & faiblesses mémorisées (${mem.quizCount} quiz)`, `Tracked Strengths & Weaknesses (${mem.quizCount} quizzes)`))
  );
  const tier = mem.overallPct >= 80 ? "is-high" : mem.overallPct >= 50 ? "is-mid" : "is-low";
  head.append(tw, node("span", `${mem.totalCorrect} / ${mem.totalQuestions} · ${mem.overallPct} %`, "debrief-score-pill " + tier));
  card.append(head);

  const grid = node("div", undefined, "course-memory-grid");
  const strBox = node("div", undefined, "debrief-section debrief-strengths");
  strBox.append(node("h4", t(`✅ Vos forces (${mem.strengths.length})`, `✅ Your Strengths (${mem.strengths.length})`)));
  if (mem.strengths.length) {
    const chips = node("div", undefined, "memory-chip-list");
    mem.strengths.slice(0, 6).forEach(s => {
      chips.append(node("span", `✓ ${s.title.slice(0, 36)} (p. ${s.page} · ${s.pct}%)`, "memory-chip is-strength"));
    });
    strBox.append(chips);
  } else {
    strBox.append(node("p", t("Validez des questions au quiz pour faire apparaître vos forces.", "Score well on quizzes to build your mastered topics."), "hint"));
  }

  const wkBox = node("div", undefined, "debrief-section debrief-weaknesses");
  wkBox.append(node("h4", t(`⚠️ Vos faiblesses à réviser (${mem.weaknesses.length})`, `⚠️ Weaknesses to Review (${mem.weaknesses.length})`)));
  if (mem.weaknesses.length) {
    const chips = node("div", undefined, "memory-chip-list");
    mem.weaknesses.slice(0, 6).forEach(w => {
      const btn = button(`🎓 ${w.title.slice(0, 34)} (p. ${w.page} · ${w.wrong} err.)`, () => void run(() => reteachWeakness(w)));
      btn.className = "memory-chip is-weakness";
      btn.title = t("Cliquer pour que le professeur refasse le cours sur cette faiblesse", "Click for the professor to re-teach this weakness");
      chips.append(btn);
    });
    wkBox.append(chips);
  } else {
    wkBox.append(node("p", t("Aucune faiblesse en attente — bravo !", "No pending weaknesses — great job!"), "hint"));
  }
  grid.append(strBox, wkBox);
  card.append(grid);

  const actions = node("div", undefined, "actions debrief-actions");
  if (mem.weaknesses.length) {
    const reteachBtn = button(t("🎓 Refaire le cours sur ma 1re faiblesse", "🎓 Re-teach my #1 Weakness"), () => {
      void run(() => reteachWeakness(mem.weaknesses[0]));
    });
    reteachBtn.classList.add("primary");
    const targetExamBtn = button(t("📝 Examen ciblé sur mes faiblesses", "📝 Targeted Weakness Exam"), () => {
      void run(() => newQuiz(true, {pages: mem.weakPages, showInReader: document.querySelector("main")?.classList.contains("right-collapsed")}));
    });
    actions.append(reteachBtn, targetExamBtn);
  }
  const speakBtn = button(t("🔊 Bilan global (Avatar)", "🔊 Full Assessment (Avatar)"), () => void speakCourseMemoryBriefing());
  actions.append(speakBtn);
  card.append(actions);
  return card;
}

function refreshCourseMemoryDock() {
  const dock = byId("courseMemoryDock");
  if (!dock) return;
  const card = renderCourseMemoryCard();
  if (card) dock.replaceChildren(card);
  else dock.replaceChildren();
}

function isKnowledgeCheckUnit(pageNum, title = "") {
  const unit = preview?.units?.[Math.max(0, (Number(pageNum) || 1) - 1)] || null;
  const fullTitle = `${title || ""} ${unit?.title || ""}`;
  const url = String(unit?.url || "");
  if (/knowledge[-_ ]?check|module[-_ ]?assessment/i.test(url)) return true;
  if (/v[ée]rification\s+des\s+connaissances|contr[ôo]le\s+des\s+connaissances|knowledge\s+check|check\s+your\s+knowledge|module\s+assessment/i.test(fullTitle)) {
    return true;
  }
  return false;
}

async function launchInteractiveKnowledgeCheck(pageNum, title = "", {announce = true, guide = null} = {}) {
  const p = Number(pageNum) || selectedPage();
  const unit = preview?.units?.[p - 1] || null;
  const label = title || unit?.title || t("Vérification des connaissances", "Knowledge check");
  dismissReaderQuiz();
  dismissedReaderQuizId = "";
  showReaderVisual(null);
  closeFullscreenVisual({stopAudio: false});
  clearReaderHighlight();
  notice(t(`📝 Chargement des vraies questions interactives : ${label} (p. ${p})…`, `📝 Loading real interactive questions: ${label} (p. ${p})…`));
  processingBar.start(t(`📝 Chargement des questions officielles (p. ${p})…`, `📝 Loading official questions (p. ${p})…`), "quiz", 7);
  try {
    const result = await api("/study/quizzes/interactive", {
      data: {...context(), page: p},
      sendRemote: remote(),
    });
    state.quiz = result.id;
    if (guide) guide.quiz = result.id;
    await loadDashboard();
    const createdQuiz = state.data?.quizzes.find(q => q.id === result.id);
    showPanel("quiz");
    if (createdQuiz) {
      showQuiz(createdQuiz);
      showReaderQuiz(createdQuiz, {force: true});
    }
    if (!byId("readerQuizDock")?.hidden) {
      byId("readerQuizDock").scrollIntoView({behavior: "smooth", block: "start"});
    }
    const qCount = result.questions?.length || 0;
    notice(result.official
      ? t(`✅ Vérification des connaissances officielle prête (${qCount} questions interactives) !`, `✅ Official knowledge check ready (${qCount} interactive questions)!`)
      : t(`📝 Quiz de vérification des connaissances prêt (${qCount} questions) !`, `📝 Knowledge check quiz ready (${qCount} questions)!`));
    if (announce && createdQuiz) {
      announceQuizStart(createdQuiz);
    }
    return createdQuiz;
  } catch (error) {
    notice(t("Impossible de charger les questions interactives : ", "Could not load interactive questions: ") + error.message);
    return null;
  }
}

const syncedMistakeQuizIds = new Set();

async function syncQuizMistakesToSpacedRepetition(quiz) {
  if (!quiz?.id || !quiz?.result || syncedMistakeQuizIds.has(quiz.id)) return 0;
  syncedMistakeQuizIds.add(quiz.id);
  const details = Array.isArray(quiz.result.details) ? quiz.result.details : [];
  const answers = Array.isArray(quiz.result.answers) ? quiz.result.answers : [];
  const existingQs = new Set((state.data?.cards || []).map(c => normalizeHighlightKey(c.question)));
  const mistakes = details.filter((row, idx) => !quizRowOk(row, answers[idx]));
  if (!mistakes.length || !state.doc) return 0;
  let added = 0;
  const deckLabel = t("⚠️ Faiblesses (SM-2)", "⚠️ Weaknesses (SM-2)");
  for (const row of mistakes.slice(0, 8)) {
    const qText = String(row.question || "").trim();
    if (!qText || existingQs.has(normalizeHighlightKey(qText))) continue;
    existingQs.add(normalizeHighlightKey(qText));
    const expected = quizExpectedText(row);
    const exp = row.explanation ? ` — ${row.explanation}` : "";
    try {
      await api("/study/cards/manual", {
        data: {
          document_id: requireDoc(),
          question: qText.slice(0, 800),
          answer: (`✅ ${expected}${exp}`).slice(0, 1200),
          page: Number(row.page) || 1,
          deck: deckLabel,
        },
      });
      added++;
    } catch {
      // Non-blocking if backend rejects one card
    }
  }
  if (added > 0) {
    await loadDashboard();
    notice(t(
      `📅 ${added} erreur(s) ajoutée(s) automatiquement à votre session de révision espacée (SM-2) !`,
      `📅 ${added} mistake(s) automatically added to your spaced-repetition (SM-2) queue!`
    ));
  }
  return added;
}

const activeExamTimers = new Set();

function stopExamTimers() {
  for (const id of activeExamTimers) clearInterval(id);
  activeExamTimers.clear();
}

function attachExamSimulator(quiz, containerEl, formEl, fieldsets) {
  if (!quiz?.exam || quiz.result || !containerEl || !formEl || !fieldsets.length) return;
  stopExamTimers();
  const totalSec = Math.max(300, Math.round(quiz.questions.length * 90));
  let remaining = totalSec;
  let paused = false;
  const flagged = new Set();

  const fmtTime = s => {
    const safe = Math.max(0, Math.floor(s));
    const m = Math.floor(safe / 60);
    const sec = safe % 60;
    return `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  };

  const hud = node("div", undefined, "exam-sim-hud");
  const topRow = node("div", undefined, "exam-sim-top");
  const timerEl = node("span", `⏱️ ${fmtTime(remaining)}`, "exam-sim-timer");
  const pauseBtn = button(t("⏸ Pause", "⏸ Pause"), () => {
    paused = !paused;
    pauseBtn.textContent = paused ? t("▶ Reprendre", "▶ Resume") : t("⏸ Pause", "⏸ Pause");
  });
  pauseBtn.type = "button";
  const progressEl = node("span", "", "exam-sim-progress");
  const leftGrp = node("div", undefined, "actions");
  leftGrp.append(timerEl, pauseBtn);
  topRow.append(leftGrp, progressEl);

  const navRow = node("div", undefined, "exam-sim-nav");
  const pills = fieldsets.map((fs, idx) => {
    const pill = button(String(idx + 1), () => {
      fs.scrollIntoView({behavior: "smooth", block: "center"});
    });
    pill.type = "button";
    pill.className = "exam-q-pill";
    pill.title = t(`Aller à la question ${idx + 1}`, `Jump to question ${idx + 1}`);
    navRow.append(pill);
    return pill;
  });

  const syncHud = () => {
    let answeredCount = 0;
    fieldsets.forEach((fs, idx) => {
      const answered = fs.classList.contains("is-answered") || fs.classList.contains("quiz-type-order");
      if (answered) answeredCount++;
      const isFlagged = flagged.has(idx);
      pills[idx].classList.toggle("is-answered", answered);
      pills[idx].classList.toggle("is-flagged", isFlagged);
      pills[idx].textContent = isFlagged ? `${idx + 1}🚩` : (answered ? `${idx + 1}✓` : String(idx + 1));
    });
    progressEl.textContent = t(
      `${answeredCount} / ${fieldsets.length} répondues · ${flagged.size} marquée(s) · Seuil 700/1000`,
      `${answeredCount} / ${fieldsets.length} answered · ${flagged.size} flagged · Pass 700/1000`
    );
  };

  fieldsets.forEach((fs, idx) => {
    const legend = fs.querySelector("legend");
    if (legend) {
      const flagBtn = button(t("🚩 À revoir", "🚩 Flag"), () => {
        if (flagged.has(idx)) flagged.delete(idx);
        else flagged.add(idx);
        flagBtn.classList.toggle("is-flagged", flagged.has(idx));
        flagBtn.textContent = flagged.has(idx) ? t("🚩 Marquée", "🚩 Flagged") : t("🚩 À revoir", "🚩 Flag");
        syncHud();
      });
      flagBtn.type = "button";
      flagBtn.className = "exam-flag-btn";
      legend.append(flagBtn);
    }
    fs.addEventListener("change", syncHud);
  });

  syncHud();
  hud.append(topRow, navRow);
  containerEl.prepend(hud);

  const timerId = setInterval(() => {
    if (!document.body.contains(hud)) {
      clearInterval(timerId);
      activeExamTimers.delete(timerId);
      return;
    }
    if (paused) return;
    remaining = Math.max(0, remaining - 1);
    timerEl.textContent = `⏱️ ${fmtTime(remaining)}`;
    timerEl.classList.toggle("is-warn", remaining <= 120 && remaining > 30);
    timerEl.classList.toggle("is-danger", remaining <= 30);
    if (remaining === 0) {
      clearInterval(timerId);
      activeExamTimers.delete(timerId);
      notice(t("⏱️ Temps d’examen écoulé ! Cliquez sur « Remettre mes réponses » pour obtenir votre score sur 1000.", "⏱️ Exam time is up! Click \"Submit answers\" to get your score out of 1000."));
    }
  }, 1000);
  activeExamTimers.add(timerId);
}

function quizSkillAxisMeta(index) {
  const axes = [
    {cls: "axis-explain", label: t("💡 Expliquer", "💡 Explain")},
    {cls: "axis-apply", label: t("⚙️ Appliquer", "⚙️ Apply")},
    {cls: "axis-analyze", label: t("🔎 Analyser", "🔎 Analyze")},
  ];
  return axes[index % axes.length];
}

function createQuizProgressTracker(total) {
  const wrap = node("div", undefined, "quiz-live-progress");
  const head = node("div", undefined, "quiz-live-progress-head");
  const labelEl = node("span", t(`Progression · 0 / ${total} répondues`, `Progress · 0 / ${total} answered`));
  const pctEl = node("span", "0 %", "quiz-live-progress-pct");
  head.append(labelEl, pctEl);
  const track = node("div", undefined, "quiz-live-progress-track");
  const fill = node("span", undefined, "quiz-live-progress-fill");
  track.append(fill);
  wrap.append(head, track);
  const answeredSet = new Set();
  return {
    el: wrap,
    markAnswered(qIdx) {
      answeredSet.add(qIdx);
      const done = answeredSet.size;
      const pct = total > 0 ? Math.round((done / total) * 100) : 0;
      labelEl.textContent = t(`Progression · ${done} / ${total} répondues`, `Progress · ${done} / ${total} answered`);
      pctEl.textContent = pct + " %";
      fill.style.width = pct + "%";
    },
  };
}

// Agent 5: what the learner answered and what the key says, for every question type
function quizRowOk(row, answer) {
  return typeof row?.correct === "boolean" ? row.correct : answer === row?.answer;
}
function quizChosenText(row, answer) {
  return row?.chosen_text ?? row?.options?.[answer] ?? t("Aucune réponse", "No answer");
}
function quizExpectedText(row) {
  return row?.expected_text ?? row?.options?.[row?.answer] ?? "";
}
const QUIZ_TYPE_LABELS = {
  single: ["Choix unique", "Single choice"], multi: ["Plusieurs réponses", "Several answers"],
  truefalse: ["Vrai ou faux", "True or false"], cloze: ["Mot manquant", "Missing word"],
  order: ["Remettre dans l’ordre", "Put in order"], match: ["Associer", "Match"],
  short: ["Réponse courte", "Short answer"], case: ["Cas pratique", "Practical case"],
};
function collectQuizAnswers(entries) {
  return entries.map((entry, index) => {
    const value = entry.quizValue ? entry.quizValue() : null;
    const empty = value === null || value === undefined || value === "" || (Array.isArray(value) && (!value.length || value.includes(-1)));
    if (empty) {
      entry.scrollIntoView?.({block: "center"});
      throw Error(t(`Réponds à la question ${index + 1} avant de remettre.`, `Answer question ${index + 1} before submitting.`));
    }
    return value;
  });
}

function buildQuizQuestionCard(row, index, radioName, {includeDictate = false, onAnswered = null} = {}) {
  const kind = row.type || "single";
  const entry = node("fieldset", undefined, "quiz-question-card quiz-type-" + kind);
  const [questionHead, ...questionRest] = String(row.question || "").split("\n");
  entry.append(node("legend", (index + 1) + ". " + questionHead));
  if (questionRest.length) entry.append(node("p", questionRest.join(" "), "quiz-question-text"));
  const metaRow = node("div", undefined, "quiz-card-meta");
  const axis = quizSkillAxisMeta(index);
  const typeLabel = QUIZ_TYPE_LABELS[kind] || QUIZ_TYPE_LABELS.single;
  metaRow.append(node("span", t(typeLabel[0], typeLabel[1]), "quiz-type-pill"), node("span", axis.label, "quiz-axis-pill " + axis.cls));
  entry.append(metaRow);
  const answered = () => { entry.classList.add("is-answered"); onAnswered?.(index); };

  if (kind === "short") {
    const area = node("textarea");
    area.rows = 2;
    area.maxLength = 600;
    area.placeholder = t("Écris ta réponse en quelques mots…", "Write your answer in a few words…");
    area.addEventListener("input", () => { if (area.value.trim()) answered(); });
    entry.append(area);
    entry.quizValue = () => area.value.trim();
    return entry;
  }
  if (kind === "order") {
    const list = node("ol", undefined, "quiz-order-list");
    const order = (row.items || []).map((_, i) => i);
    const draw = () => {
      list.replaceChildren(...order.map((itemIdx, pos) => {
        const li = node("li", undefined, "quiz-order-item");
        const up = button("▲", () => { [order[pos - 1], order[pos]] = [order[pos], order[pos - 1]]; answered(); draw(); });
        const down = button("▼", () => { [order[pos + 1], order[pos]] = [order[pos], order[pos + 1]]; answered(); draw(); });
        up.type = down.type = "button";
        up.disabled = pos === 0;
        down.disabled = pos === order.length - 1;
        up.setAttribute("aria-label", t("Monter", "Move up"));
        down.setAttribute("aria-label", t("Descendre", "Move down"));
        li.append(node("span", row.items[itemIdx], "quiz-opt-text"), up, down);
        return li;
      }));
    };
    draw();
    entry.append(list);
    entry.quizValue = () => [...order];
    return entry;
  }
  if (kind === "match") {
    const selects = (row.left || []).map(left => {
      const line = node("label", undefined, "quiz-match-row");
      const select = node("select");
      select.append(new Option(t("— choisir —", "— choose —"), "-1"));
      (row.options || []).forEach((value, i) => select.append(new Option(value, String(i))));
      select.addEventListener("change", () => { if (selects.every(s => s.value !== "-1")) answered(); });
      line.append(node("strong", left), select);
      entry.append(line);
      return select;
    });
    entry.quizValue = () => selects.map(s => Number(s.value));
    return entry;
  }

  const letters = ["A", "B", "C", "D", "E", "F"];
  const labels = [];
  const multi = kind === "multi";
  row.options.forEach((value, answerIdx) => {
    const label = node("label", undefined, "quiz-option-row");
    const choice = node("input");
    choice.type = multi ? "checkbox" : "radio";
    choice.setAttribute("aria-label", value);
    choice.name = radioName;
    choice.value = String(answerIdx);
    choice.required = !multi;
    choice.addEventListener("change", () => {
      if (multi) {
        label.classList.toggle("is-selected", choice.checked);
        if (entry.querySelector("input:checked")) answered();
        else entry.classList.remove("is-answered");
        return;
      }
      labels.forEach(l => l.classList.remove("is-selected"));
      label.classList.add("is-selected");
      answered();
    });
    label.append(
      choice,
      node("span", letters[answerIdx] || String(answerIdx + 1), "quiz-opt-letter"),
      node("span", value, "quiz-opt-text")
    );
    labels.push(label);
    entry.append(label);
  });

  entry.quizValue = multi
    ? () => [...entry.querySelectorAll("input:checked")].map(input => Number(input.value))
    : () => { const picked = entry.querySelector("input:checked"); return picked ? Number(picked.value) : null; };
  if (includeDictate && !multi) {
    entry.append(button(t("Dicter un choix", "Dictate a choice"), event => {
      dictate(event.currentTarget, text => {
        const normalized = text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\p{L}\p{N} ]/gu, "").trim();
        const spoken = ["1 un une one a", "2 deux two b", "3 trois three c", "4 quatre four d"];
        const selected = spoken.findIndex(words => words.split(" ").includes(normalized.split(" ").at(-1)));
        const inputs = entry.querySelectorAll("input");
        if (selected < 0 || !inputs[selected]) throw Error(t("Dites le numéro du choix.", "Say the number of the choice."));
        inputs[selected].checked = true;
        inputs[selected].dispatchEvent(new Event("change", {bubbles: true}));
      });
    }));
  }
  return entry;
}

function createMistakeCoachButton(row, chosenIdx) {
  const chosenText = quizChosenText(row, chosenIdx);
  const rightText = quizExpectedText(row);
  const btn = button(t("🎙️ Demander au professeur d’expliquer mon erreur", "🎙️ Ask professor to explain my mistake"), () => {
    const isEn = byId("language")?.value === "en";
    const prompt = isEn
      ? `In the quiz question "${row.question}", I picked "${chosenText}" instead of "${rightText}". Explain clearly why my choice was misleading, why the right answer works, and give me a tiny new check question to verify I got it.`
      : `Sur la question de quiz « ${row.question} », j’ai choisi « ${chosenText} » au lieu de « ${rightText} ». Explique-moi simplement pourquoi mon choix prêtait à confusion, pourquoi la bonne réponse fonctionne, et donne-moi un mini-exemple pour ancrer la notion.`;
    void explainSelectedPassage(row.question, {
      customPrompt: prompt,
      customNotice: t("🎙️ Le professeur explique votre erreur en détail…", "🎙️ Professor is explaining your mistake in detail…"),
      preserveLessonSeq: true,
    });
  });
  btn.className = "quiz-mistake-coach-btn";
  return btn;
}

function showReaderQuiz(quiz, {force = false} = {}) {
  const dock = byId("readerQuizDock");
  const body = byId("readerQuizBody");
  const titleEl = byId("readerQuizTitle");
  if (!dock || !body) return;
  if (force) {
    readerQuizForced = true;
    dismissedReaderQuizId = "";
  }
  if (!quiz) {
    dismissReaderQuiz();
    return;
  }
  if (!force && quiz.id && quiz.id === dismissedReaderQuizId) {
    dock.hidden = true;
    body.replaceChildren();
    return;
  }
  const rightHidden = document.querySelector("main")?.classList.contains("right-collapsed");
  if (!rightHidden && !readerQuizForced) {
    dock.hidden = true;
    body.replaceChildren();
    return;
  }
  const chapterIndex = chapterQuizIds.get(quiz.id);
  if (titleEl) {
    titleEl.textContent = quiz.exam
      ? t("🎓 Mode Examen · Débriefing Avatar", "🎓 Exam Mode · Avatar Debrief")
      : quiz.official_knowledge_check
      ? t("✅ Vérification des connaissances officielle", "✅ Official Knowledge Check")
      : (chapterIndex !== undefined && quizChapters[chapterIndex]
        ? t("Quiz · ", "Quiz · ") + chapterQuizLabel(quizChapters[chapterIndex], chapterIndex)
        : t("Quiz du cours", "Course quiz"));
  }
  body.replaceChildren();
  if (quiz.result) {
    const {details, correct, total} = quiz.result;
    const debriefCard = renderQuizDebriefCard(quiz);
    if (debriefCard) body.append(debriefCard);
    const pct = total > 0 ? Math.round((correct / total) * 100) : 0;
    const scoreBanner = node("div", t(`Résultat : ${correct} / ${total} (${pct} %)`, `Score: ${correct} / ${total} (${pct}%)`),
      "quiz-score-banner " + (pct >= 70 ? "is-high" : "is-mid"));
    body.append(scoreBanner);
    details.forEach((row, index) => {
      const ok = quizRowOk(row, quiz.result.answers[index]);
      const card = node("article", undefined, "study-item quiz-result-card " + (ok ? "is-pass" : "is-miss"));
      card.append(
        node("strong", (index + 1) + ". " + row.question),
        node("p", t("Votre choix : ", "Your choice: ") + quizChosenText(row, quiz.result.answers[index])),
        node("p", t("Bonne réponse : ", "Correct answer: ") + quizExpectedText(row)),
        node("strong", ok ? t("Correct", "True") : t("Faux", "False"), "quiz-verdict " + (ok ? "quiz-correct" : "quiz-incorrect")),
        node("p", row.explanation),
        sourceButtons([row.page])
      );
      if (!ok) card.append(createMistakeCoachButton(row, quiz.result.answers[index]));
      body.append(card);
    });
    const footer = node("div", undefined, "actions");
    const contBtn = button(t("Continuer le cours ▶", "Continue course ▶"), () => {
      showReaderQuiz(null);
      void run(continueFromCenterScreen);
    });
    contBtn.classList.add("primary");
    footer.append(contBtn);
    body.append(footer);
  } else {
    if (quiz.exam) {
      body.append(node("div", t(
        `🎓 Mode Examen actif · ${quiz.questions.length} questions — À la fin, votre professeur Avatar vous expliquera en détail chaque erreur, vos faiblesses et ce qu’il faut refaire.`,
        `🎓 Exam Mode active · ${quiz.questions.length} questions — At the end, your Avatar professor will walk through every mistake, your weak areas, and what to redo.`
      ), "exam-mode-banner"));
    }
    const form = node("form");
    const tracker = createQuizProgressTracker(quiz.questions.length);
    form.append(tracker.el);
    const fieldsets = [];
    quiz.questions.forEach((row, index) => {
      const entry = buildQuizQuestionCard(row, index, "rq" + index, {
        includeDictate: false,
        onAnswered: qIdx => tracker.markAnswered(qIdx),
      });
      fieldsets.push(entry);
      form.append(entry);
    });
    if (quiz.exam) attachExamSimulator(quiz, form, form, fieldsets);
    const actions = node("div", undefined, "actions");
    const submit = node("button", t("Remettre mes réponses", "Submit answers"), "primary");
    submit.type = "submit";
    actions.append(submit);
    form.append(actions);
    form.addEventListener("submit", event => {
      event.preventDefault();
      stopExamTimers();
      void run(async () => {
        const answers = collectQuizAnswers(fieldsets);
        state.quiz = quiz.id;
        await api("/study/" + requireDoc() + "/quizzes/" + quiz.id + "/submit", {data: {answers}});
        await loadDashboard();
        const graded = state.data?.quizzes.find(q => q.id === quiz.id);
        if (graded?.result) {
          void syncQuizMistakesToSpacedRepetition(graded);
          if (!navigator.webdriver || window.__testAllowAutoQuizVoice) {
            void speakQuizDebrief(graded);
          }
        }
      });
    });
    body.append(form);
  }
  dock.hidden = false;
}

function showQuiz(quiz) {
  byId("boardQuizNavigation")?.remove();
  byId("quizQuestions").replaceChildren();
  byId("quizResults").replaceChildren();
  byId("submitQuiz").hidden = !quiz || Boolean(quiz.result);
  byId("continueLesson").hidden = !(quiz?.result && guidedLesson?.quiz === state.quiz);
  const chapterIndex = chapterQuizIds.get(quiz?.id);
  byId("chapterQuizTitle").textContent = quiz?.exam
    ? t("🎓 Mode Examen · Évaluation complète avec débriefing Avatar", "🎓 Exam Mode · Full Assessment with Avatar Debrief")
    : (chapterIndex === undefined ? "" : chapterQuizLabel(quizChapters[chapterIndex], chapterIndex));
  byId("nextChapterQuiz").hidden = !(quiz?.result && chapterIndex !== undefined && quizChapters[chapterIndex + 1]);
  if (boardQuiz && boardQuiz.id === quiz?.id) {
    byId("chapterQuizTitle").textContent =
      (quiz.result ? t("Résultats", "Results") : t("Quiz du chapitre", "Chapter quiz"))
      + (boardQuiz.title ? " · " + boardQuiz.title : "");
    dismissReaderQuiz();
  }
  else showReaderQuiz(quiz);
  if (!quiz) return;
  if (quiz.result) {
    const {details, correct, total} = quiz.result;
    const debriefCard = renderQuizDebriefCard(quiz);
    if (debriefCard) byId("quizResults").append(debriefCard);
    const grading = quiz.result.key === "mixed_sources"
      ? t("Le score compare vos choix au corrigé. Certaines questions complètent des phrases du support.",
        "The score compares your choices with the key. Some questions complete sentences from the source.")
      : t("Le score compare vos choix au corrigé généré par l’IA. Vérifiez ce corrigé dans le support.",
        "The score compares your choices with an AI-generated key. Check the key against the source.");
    const pct = total > 0 ? Math.round((correct / total) * 100) : 0;
    byId("quizResults").append(
      node("div", `${correct} / ${total} (${pct} %)`, "quiz-score-banner " + (pct >= 70 ? "is-high" : "is-mid")),
      node("p", grading)
    );
    details.forEach((row, index) => {
      const correctAnswer = quizRowOk(row, quiz.result.answers[index]);
      const block = node("article", undefined, "study-item quiz-result-card " + (correctAnswer ? "is-pass" : "is-miss"));
      const verdict = correctAnswer ? t("Correct", "True") : t("Faux", "False");
      block.append(node("h3", row.question),
        node("p", t("Votre choix", "Your choice") + " · " + quizChosenText(row, quiz.result.answers[index])),
        node("p", t("Corrigé", "Answer key") + " · " + quizExpectedText(row)),
        node("strong", verdict, "quiz-verdict " + (correctAnswer ? "quiz-correct" : "quiz-incorrect")),
        node("p", row.explanation), sourceButtons([row.page]));
      if (!correctAnswer) block.append(createMistakeCoachButton(row, quiz.result.answers[index]));
      byId("quizResults").append(block);
    });
    return;
  }
  if (quiz.exam) {
    byId("quizQuestions").append(node("div", t(
      `🎓 Mode Examen actif · ${quiz.questions.length} questions — Répondez à toutes les questions puis cliquez sur « Remettre mes réponses ». Votre professeur Avatar vous expliquera ensuite chaque erreur, vos faiblesses et ce qu’il faut refaire.`,
      `🎓 Exam Mode active · ${quiz.questions.length} questions — Answer all questions and submit. Your Avatar professor will then explain every mistake, your weak areas, and what to redo.`
    ), "exam-mode-banner"));
  }
  const tracker = createQuizProgressTracker(quiz.questions.length);
  byId("quizQuestions").append(tracker.el);
  const mainFieldsets = [];
  quiz.questions.forEach((row, index) => {
    const entry = buildQuizQuestionCard(row, index, "q" + index, {
      includeDictate: true,
      onAnswered: qIdx => tracker.markAnswered(qIdx),
    });
    mainFieldsets.push(entry);
    byId("quizQuestions").append(entry);
  });
  byId("quizForm").quizEntries = mainFieldsets;
  if (boardQuiz?.id === quiz.id) configureBoardQuizNavigation(mainFieldsets);
  if (quiz.exam && byId("readerQuizDock")?.hidden) {
    attachExamSimulator(quiz, byId("quizQuestions"), byId("quizForm"), mainFieldsets);
  }
}

let quizChapters = [];
const chapterQuizIds = new Map();
let loadingQuizChapters;

function chapterQuizLabel(chapter, index) {
  const title = chapter.title || t("Partie " + (index + 1), "Section " + (index + 1));
  const pages = chapter.start === chapter.end ? chapter.start : chapter.start + "–" + chapter.end;
  return title + " · " + t("p. ", "p. ") + pages;
}

function renderQuizChapters() {
  const picker = byId("quizChapter");
  const selected = picker.value;
  optionList(picker, quizChapters.map((chapter, index) => [String(index), chapterQuizLabel(chapter, index)]), selected);
  picker.disabled = byId("createChapterQuiz").disabled = !quizChapters.length;
  renderPodcastChapters();
}

const CHAPTER_SCOPE_PICKERS = [
  ["podcastChapterList", "podcastChapterSummary"],
  ["quizScopeList", "quizScopeSummary"],
  ["cardsScopeList", "cardsScopeSummary"],
  ["summaryScopeList", "summaryScopeSummary"],
  ["mindmapScopeList", "mindmapScopeSummary"],
  ["notesScopeList", "notesScopeSummary"],
];

function updateChapterScopeSummary(listId, summaryId) {
  const list = byId(listId);
  const summary = byId(summaryId);
  if (!list || !summary) return;
  const checked = [...list.querySelectorAll('input[type="checkbox"]:checked')];
  summary.textContent = checked.length
    ? t(checked.length + " chapitre(s) sélectionné(s)", checked.length + " chapter(s) selected")
    : t("Toute la source", "Entire source");
}

function selectedScopeInfo(listId) {
  const list = byId(listId);
  if (!list) return {chapters: [], pages: [], titles: []};
  const checked = [...list.querySelectorAll('input[type="checkbox"]:checked')]
    .map(input => quizChapters[Number(input.value)])
    .filter(Boolean);
  const pageSet = new Set();
  const maxPage = preview?.pages || 9999;
  for (const ch of checked) {
    const start = Math.max(1, Number(ch.start) || 1);
    const end = Math.min(maxPage, Math.max(start, Number(ch.end) || start));
    for (let p = start; p <= end; p++) pageSet.add(p);
  }
  const titles = checked.map(ch => ch.title || (t("Pages ", "Pages ") + ch.start + "–" + ch.end));
  return {chapters: checked, pages: [...pageSet].sort((a, b) => a - b), titles};
}

function updatePodcastChapterSummary() {
  updateChapterScopeSummary("podcastChapterList", "podcastChapterSummary");
}

function renderPodcastChapters() {
  CHAPTER_SCOPE_PICKERS.forEach(([listId, summaryId]) => {
    const list = byId(listId);
    if (!list) return;
    if (!quizChapters.length) {
      list.replaceChildren(node("small", t("Aucun chapitre détecté (la source entière sera utilisée).", "No chapters detected (entire source will be used).")));
      updateChapterScopeSummary(listId, summaryId);
      return;
    }
    const resetRow = node("div", undefined, "scope-reset-row");
    const resetBtn = button(t("↺ Toute la source", "↺ Entire source"), () => {
      list.querySelectorAll('input[type="checkbox"]').forEach(cb => { cb.checked = false; });
      updateChapterScopeSummary(listId, summaryId);
    });
    resetBtn.type = "button";
    resetBtn.className = "scope-reset-btn";
    resetRow.append(resetBtn);
    list.replaceChildren(resetRow, ...quizChapters.map((chapter, index) => {
      const label = node("label");
      const box = node("input");
      box.type = "checkbox";
      box.value = String(index);
      box.addEventListener("change", () => updateChapterScopeSummary(listId, summaryId));
      label.append(box, node("span", chapterQuizLabel(chapter, index)));
      return label;
    }));
    updateChapterScopeSummary(listId, summaryId);
  });
}

async function loadQuizChapters() {
  const doc = state.doc;
  if (!doc || quizChapters.length || loadingQuizChapters?.doc === doc) return;
  const loading = {doc, profile: selection()};
  loadingQuizChapters = loading;
  try {
    const chapters = await api("/documents/" + doc + "/chapters");
    if (loading === loadingQuizChapters && doc === state.doc && loading.profile === selection()) {
      quizChapters = chapters;
      renderQuizChapters();
    }
  } catch (error) {
    if (loading === loadingQuizChapters && !byId("quiz").hidden) notice(error.message);
  } finally {
    if (loading === loadingQuizChapters) loadingQuizChapters = undefined;
  }
}

async function newChapterQuiz(index) {
  const chapter = quizChapters[index];
  if (!chapter) return;
  dismissedReaderQuizId = "";
  const result = await api("/study/quizzes", {
    data: {...context(), count: 3, chapter}, sendRemote: remote()
  });
  chapterQuizIds.set(result.id, index);
  byId("quizChapter").value = String(index);
  state.quiz = result.id;
  await loadDashboard();
  const created = state.data?.quizzes.find(q => q.id === result.id);
  if (created && document.querySelector("main")?.classList.contains("right-collapsed")) {
    showReaderQuiz(created, {force: true});
    byId("readerQuizDock")?.scrollIntoView({behavior: "smooth", block: "start"});
  }
  if (created) announceQuizStart(created);
}

async function newQuiz(exam, {pages = null, showInReader = false} = {}) {
  dismissedReaderQuizId = "";
  const payload = {...context(), count: exam ? 8 : 4, exam};
  if (Array.isArray(pages) && pages.length) {
    payload.pages = pages.map(Number).filter(n => Number.isFinite(n) && n >= 1);
  }
  const result = await api("/study/quizzes", {data: payload, sendRemote: remote()});
  state.quiz = result.id;
  await loadDashboard();
  const created = state.data?.quizzes.find(q => q.id === result.id);
  if (created) {
    showQuiz(created);
    const inFocus = document.querySelector("main")?.classList.contains("right-collapsed");
    if (showInReader || inFocus) {
      showReaderQuiz(created, {force: true});
      byId("readerQuizDock")?.scrollIntoView({behavior: "smooth", block: "start"});
    } else {
      showPanel("quiz");
      byId("quizQuestions")?.scrollIntoView({behavior: "smooth", block: "start"});
    }
    notice(exam
      ? t(`🎓 Nouvel examen prêt (${created.questions.length} questions) !`, `🎓 New exam ready (${created.questions.length} questions)!`)
      : t(`📝 Nouveau quiz prêt (${created.questions.length} questions) !`, `📝 New quiz ready (${created.questions.length} questions)!`));
    announceQuizStart(created);
  }
}

function renderMaskReviewStage(card) {
  const stage = node("div", undefined, "mask-review-stage");
  const img = node("img");
  img.src = "/documents/" + requireDoc() + "/figures/" + card.figure_index;
  img.alt = card.question;
  const overlay = node("div", undefined, "mask-overlay");
  (card.masks || []).forEach((box, idx) => {
    const mask = node("button", String(idx + 1), "mask-box");
    mask.type = "button";
    mask.style.left = (box.x * 100) + "%";
    mask.style.top = (box.y * 100) + "%";
    mask.style.width = (box.w * 100) + "%";
    mask.style.height = (box.h * 100) + "%";
    mask.title = t("Cliquer pour révéler / masquer", "Click to reveal / hide");
    mask.addEventListener("click", () => mask.classList.toggle("is-revealed"));
    overlay.append(mask);
  });
  stage.append(img, overlay);
  return stage;
}

function showCards(cards) {
  const total = cards.length;
  const now = new Date();
  const dueList = cards.filter(card => new Date(card.due) <= now);
  const reviewed = cards.filter(card => (card.reviews || 0) > 0).length;
  const pct = total ? Math.round((reviewed / total) * 100) : 0;

  if (byId("cardsCoveragePct")) byId("cardsCoveragePct").textContent = pct + " %";
  if (byId("cardsCoverageFill")) byId("cardsCoverageFill").style.width = pct + "%";
  if (byId("reviewCardsBtn")) {
    byId("reviewCardsBtn").textContent = t(
      "Réviser (" + dueList.length + " à revoir)",
      "Review (" + dueList.length + " due)"
    );
  }
  const deckBox = byId("cardsDeckSummary");
  if (deckBox) {
    if (total > 0) {
      deckBox.hidden = false;
      const ring = node("div", reviewed + "/" + total, "deck-ring");
      const info = node("div");
      info.append(
        node("strong", t("Paquet de fiches", "Flashcard deck")),
        node("p", t(total + " fiche(s) · " + dueList.length + " à revoir aujourd’hui",
          total + " card(s) · " + dueList.length + " due today"))
      );
      deckBox.replaceChildren(ring, info);
    } else {
      deckBox.hidden = true;
      deckBox.replaceChildren();
    }
  }

  const allBox = byId("allCardsList");
  if (allBox) {
    allBox.hidden = !state.showAllCards;
    if (state.showAllCards) {
      if (!cards.length) {
        allBox.replaceChildren(node("p", t("Aucune fiche créée pour ce document.", "No flashcards yet for this document.")));
      } else {
        allBox.replaceChildren(...cards.map(card => {
          const row = node("div", undefined, "card-list-row");
          const body = node("div");
          body.append(
            node("strong", card.question),
            node("p", card.answer),
            node("small", (card.deck ? card.deck + " · " : "") + t("Page ", "Page ") + card.page)
          );
          const del = button(t("Supprimer", "Delete"), () => run(async () => {
            await api("/study/" + requireDoc() + "/cards/" + card.id, {method: "DELETE"});
            await loadDashboard();
          }));
          del.classList.add("danger");
          row.append(body, del);
          return row;
        }));
      }
    }
  }

  const view = byId("cardView");
  view.replaceChildren();
  const due = dueList[0];
  if (!due) {
    const empty = node("div", undefined, "flashcard-empty");
    empty.append(node("span", "🎉", "flashcard-empty-icon"),
      node("strong", t("Aucune fiche à réviser maintenant.", "No flashcards due right now.")),
      node("p", total
        ? t("Revenez plus tard : vos fiches reviendront au bon moment.", "Come back later: your cards will return at the right time.")
        : t("Créez vos premières fiches avec « Créer des fiches » ou depuis vos notes.", "Create your first cards with “Generate flashcards” or from your notes.")));
    view.append(empty);
    return;
  }
  const entry = node("article", undefined, "study-item flashcard-review");
  entry.append(node("p", t(`Fiche à revoir · ${dueList.length} restante(s)`, `Card to review · ${dueList.length} left`), "flashcard-counter"));
  const answer = node("div");
  answer.hidden = true;
  const baseDays = Math.max(1, Number(due.interval) || 1);
  const labels = [
    ["again", t("À revoir", "Again"), t("<10 min", "<10m")],
    ["hard", t("Difficile", "Hard"), t(`J+${Math.max(1, Math.round(baseDays * 1.2))}`, `D+${Math.max(1, Math.round(baseDays * 1.2))}`)],
    ["good", t("Bien", "Good"), t(`J+${Math.max(3, Math.round(baseDays * 2.2))}`, `D+${Math.max(3, Math.round(baseDays * 2.2))}`)],
    ["easy", t("Facile", "Easy"), t(`J+${Math.max(7, Math.round(baseDays * 3.5))}`, `D+${Math.max(7, Math.round(baseDays * 3.5))}`)],
  ];
  const actions = node("div", undefined, "actions");
  labels.forEach(([rating, label, hint]) => {
    const b = button("", () => run(async () => {
      await api("/study/" + requireDoc() + "/cards/" + due.id + "/review", {data: {rating}});
      await loadDashboard();
    }));
    b.className = "sm2-rating-btn sm2-" + rating;
    b.append(node("span", label), node("small", hint));
    actions.append(b);
  });
  answer.className = "flashcard-answer";
  answer.append(node("p", due.answer), sourceButtons([due.page]), node("p", t("Comment ça s’est passé ?", "How did it go?"), "flashcard-rate-label"), actions);
  const reveal = button(t("Afficher la réponse (Espace)", "Reveal answer (Space)"), () => {
    answer.hidden = false;
    reveal.hidden = true;
    entry.classList.add("is-revealed");
    entry.querySelectorAll(".mask-box").forEach(m => m.classList.add("is-revealed"));
    actions.firstElementChild.focus();
  });
  if (due.deck && (due.deck.includes("SM-2") || due.deck.includes("Faiblesse") || due.deck.includes("Weakness"))) {
    entry.append(node("span", `📅 ${due.deck}`, "sm2-deck-badge"));
  }
  entry.append(node("h2", due.question, "flashcard-question"));
  if (due.figure_index !== undefined && due.figure_index !== null && due.masks?.length) {
    entry.append(renderMaskReviewStage(due));
  }
  entry.append(reveal, answer);
  view.append(entry);
}

// Owner (27 Dec): the podcast was "pas waouh". It is now a real player: two hosts with their own
// voices, the talk shown as a conversation, the current line lit up, pause/resume, skip and speed.
const podcastVoiceCatalog = {};
async function podcastVoices(language) {
  const lang = String(language || "fr").startsWith("en") ? "en" : "fr";
  if (!podcastVoiceCatalog[lang]) {
    podcastVoiceCatalog[lang] = api(`/voices/catalog?language=${lang}`).then(cat => cat.voices || []).catch(() => []);
  }
  const voices = await podcastVoiceCatalog[lang];
  const engine = applied("readingEngine") || (state.settings?.kokoro_tts ? "kokoro" : "local");
  const current = engine === "edge"
    ? (applied("edgeVoice") || (lang === "en" ? "en-US-EmmaMultilingualNeural" : "fr-FR-VivienneMultilingualNeural"))
    : engine === "kokoro" ? (applied("kokoroVoice") || (lang === "en" ? "af_heart" : "ff_siwis"))
    : selectedVoice(lang);
  const mine = voices.find(v => v.id === current);
  const sameEngine = voices.filter(v => v.available !== false && v.engine === (engine === "local" ? "local" : engine));
  const gender = mine?.gender || (sameEngine.find(v => v.gender)?.gender) || "female";
  const other = sameEngine.find(v => v.gender && v.gender !== gender && v.id !== current);
  const byGender = {[gender]: ""};
  if (other) byGender[other.gender] = other.id;
  return {first: "", second: other?.id || "", byGender};
}
const PODCAST_HOST_GENDER = {"léa": "female", "lea": "female", "emma": "female", "hugo": "male", "leo": "male", "léo": "male"};

function podcastLines(script) {
  const lines = [];
  const speakers = [];
  const speakerRe = /^\s*(?:[-*•]\s*)?(?:\*\*)?([A-ZÀ-Ý][\p{L} .'’-]{0,22}?)(?:\*\*)?\s*[:：]\s*(.+)$/u;
  for (const raw of String(script || "").split(/\r?\n/)) {
    const clean = raw.replace(/\((?:pause|rires?|musique|silence)[^)]*\)|\[(?:pause|rires?|musique|silence)[^\]]*\]/gi, "").trim();
    if (!clean) continue;
    const m = clean.match(speakerRe);
    if (m && !/^(?:https?|note|remarque|exemple|astuce|page|étape|step)$/i.test(m[1].trim())) {
      const name = m[1].trim();
      if (!speakers.includes(name)) speakers.push(name);
      lines.push({speaker: name, index: speakers.indexOf(name), text: m[2].trim()});
    } else if (lines.length) {
      lines[lines.length - 1].text += " " + clean;
    } else {
      lines.push({speaker: "", index: 0, text: clean});
    }
  }
  if (speakers.length < 2) {
    // Not a two-host script (older podcasts, audio lessons): read it paragraph by paragraph.
    const text = lines.map(l => l.text).join(" ");
    const sentences = text.match(/[^.!?…]+[.!?…]+["»”)]*|[^.!?…]+$/g) || [text];
    const chunks = [];
    let buf = "";
    for (const sentence of sentences) {
      if ((buf + " " + sentence).length > 320 && buf) { chunks.push(buf.trim()); buf = ""; }
      buf += " " + sentence;
    }
    if (buf.trim()) chunks.push(buf.trim());
    return {lines: chunks.map(text => ({speaker: "", index: 0, text})), speakers: []};
  }
  return {lines, speakers};
}

function showPodcasts(podcasts) {
  const durLabels = {
    short: t("Court · ~3 min", "Short · ~3 min"),
    medium: t("Moyen · ~7 min", "Medium · ~7 min"),
    long: t("Long · ~12 min", "Long · ~12 min"),
  };
  const box = byId("podcasts");
  if (!podcasts.length) {
    const empty = node("div", undefined, "podcast-empty");
    empty.append(node("span", "🎧", "podcast-empty-icon"),
      node("p", t("Vos podcasts apparaîtront ici. Choisissez une durée puis « Créer un podcast ».",
        "Your podcasts will appear here. Pick a length, then “Create a podcast”.")));
    box.replaceChildren(empty);
    return;
  }
  box.replaceChildren(...podcasts.map(podcast => {
    const isLesson = podcast.format === "lesson";
    const {lines, speakers} = podcastLines(podcast.script);
    const card = node("article", undefined, "podcast-card" + (isLesson ? " is-lesson" : ""));
    const cover = node("div", undefined, "podcast-cover");
    const eq = node("div", undefined, "podcast-eq");
    eq.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 14; i++) eq.append(node("span"));
    const coverText = node("div", undefined, "podcast-cover-text");
    const words = String(podcast.script || "").split(/\s+/).filter(Boolean).length;
    const minutes = Math.max(1, Math.round(words / 150));
    coverText.append(
      node("span", isLesson ? t("🎧 Cours audio", "🎧 Audio lesson") : t("🎙️ Podcast", "🎙️ Podcast"), "podcast-kicker"),
      node("h3", podcast.chapter_titles?.length ? podcast.chapter_titles.join(" · ") : t("Tout le cours", "The whole course")),
    );
    const chips = node("div", undefined, "podcast-chips");
    if (podcast.duration && durLabels[podcast.duration]) chips.append(node("span", durLabels[podcast.duration]));
    chips.append(node("span", t(`≈ ${minutes} min d’écoute`, `≈ ${minutes} min listen`)));
    chips.append(node("span", speakers.length >= 2 ? t(`${lines.length} répliques`, `${lines.length} lines`) : t(`${lines.length} parties`, `${lines.length} parts`)));
    coverText.append(chips);
    cover.append(eq, coverText);
    if (speakers.length >= 2) {
      const hosts = node("div", undefined, "podcast-hosts");
      speakers.slice(0, 2).forEach((name, i) => {
        const host = node("span", undefined, "podcast-host host-" + i);
        host.append(node("span", name.slice(0, 1).toUpperCase(), "podcast-avatar"), node("span", name));
        hosts.append(host);
      });
      cover.append(hosts);
    }

    const stage = node("div", undefined, "podcast-stage");
    const hostName = i => speakers[i] || (i ? t("Voix 2", "Voice 2") : t("Professeur", "Teacher"));
    const stageHost = i => {
      const host = node("div", undefined, "stage-host stage-host-" + i);
      host.append(node("span", hostName(i).slice(0, 1).toUpperCase(), "stage-avatar"), node("strong", hostName(i)), node("small", "", "stage-state"));
      return host;
    };
    const orb = node("div", undefined, "stage-orb");
    const bars = side => {
      const wave = node("div", undefined, "stage-wave stage-wave-" + side);
      for (let i = 0; i < 7; i++) wave.append(node("i"));
      return wave;
    };
    stage.append(stageHost(0), bars("l"), orb, bars("r"));
    if (speakers.length >= 2) stage.append(stageHost(1));
    const caption = node("p", "", "podcast-caption");
    caption.setAttribute("aria-live", "off");
    const progress = node("div", undefined, "podcast-progress");
    const fill = node("span");
    progress.append(fill);
    const progressLabel = node("small", "", "podcast-progress-label");
    const status = node("p", "", "podcast-status");
    status.setAttribute("role", "status");
    const mount = node("div", undefined, "podcast-audio-mount");
    mount.hidden = true;

    const transcript = node("div", undefined, "podcast-transcript");
    const bubbles = lines.map((line, i) => {
      const bubble = node("button", undefined, "podcast-line host-" + (line.index % 2));
      bubble.type = "button";
      bubble.title = t("Écouter à partir d’ici", "Listen from here");
      if (line.speaker) bubble.append(node("strong", line.speaker));
      bubble.append(node("span", line.text));
      bubble.addEventListener("click", () => void runFrom(i));
      transcript.append(bubble);
      return bubble;
    });

    let index = 0;
    let runId = 0;
    let playing = false;
    let rate = 0.95;
    const playBtn = button("", () => { if (playing) pause(); else void runFrom(index); });
    playBtn.className = "podcast-play";
    const prevBtn = button("⏮", () => void runFrom(Math.max(0, index - 1)));
    const nextBtn = button("⏭", () => void runFrom(Math.min(lines.length - 1, index + 1)));
    prevBtn.className = nextBtn.className = "podcast-skip";
    prevBtn.title = t("Réplique précédente", "Previous line");
    nextBtn.title = t("Réplique suivante", "Next line");
    const speed = node("div", undefined, "podcast-speed");
    [[0.85, "0.85×"], [0.95, "1×"], [1.15, "1.2×"]].forEach(([value, label]) => {
      const chip = button(label, () => {
        rate = value;
        speed.querySelectorAll("button").forEach(b => b.classList.toggle("is-active", b === chip));
        if (playing) void runFrom(index);
      });
      if (value === rate) chip.classList.add("is-active");
      speed.append(chip);
    });

    function render() {
      card.classList.toggle("is-playing", playing);
      playBtn.textContent = playing ? t("⏸ Pause", "⏸ Pause") : (index > 0 ? t("▶ Reprendre", "▶ Resume") : t("▶ Écouter", "▶ Listen"));
      fill.style.width = (lines.length ? Math.round(100 * (index + (playing ? 0.5 : 0)) / lines.length) : 0) + "%";
      progressLabel.textContent = t(`${Math.min(index + 1, lines.length)} / ${lines.length}`, `${Math.min(index + 1, lines.length)} / ${lines.length}`);
      const speaking = lines[index] ? lines[index].index % 2 : 0;
      card.dataset.speaker = String(speaking);
      stage.querySelectorAll(".stage-host").forEach((host, i) => {
        host.classList.toggle("is-speaking", playing && i === speaking);
        host.querySelector(".stage-state").textContent = playing && i === speaking ? t("● parle", "● speaking") : t("écoute", "listening");
      });
      caption.textContent = lines[index]?.text || "";
      bubbles.forEach((b, i) => {
        b.classList.toggle("is-current", i === index && (playing || index > 0));
        b.classList.toggle("is-done", i < index);
      });
    }
    function pause() {
      runId++;
      playing = false;
      stopSpeaking();
      render();
    }
    async function runFrom(start) {
      const token = ++runId;
      playing = true;
      index = start;
      render();
      const voices = speakers.length >= 2 ? await podcastVoices(podcast.language) : {first: "", second: ""};
      for (let i = start; i < lines.length; i++) {
        if (token !== runId) return;
        index = i;
        render();
        bubbles[i]?.scrollIntoView({block: "nearest", behavior: "smooth"});
        const hostGender = PODCAST_HOST_GENDER[String(lines[i].speaker || "").toLowerCase()];
        const voice = hostGender && voices.byGender && hostGender in voices.byGender
          ? voices.byGender[hostGender]
          : (lines[i].index % 2 === 1 ? voices.second : voices.first);
        const ok = await play({text: lines[i].text, language: podcast.language, voice: voice || undefined,
          rate, continuous: true, quiet: i !== start, mount, audioStatus: status});
        if (token !== runId) return;
        if (!ok) { playing = false; render(); return; }
      }
      playing = false;
      index = 0;
      render();
      status.textContent = t("✓ Écoute terminée. Une question éclair pour vérifier ?", "✓ Finished. A quick question to check?");
      flashBtn.classList.add("is-suggested");
    }

    const downloadButton = button(t("⬇ WAV", "⬇ WAV"), () => run(async () => {
      const {engine, sendRemote, localOnly} = readingOptions();
      const blob = await api("/speech", {data: {text: podcast.script, language: podcast.language,
        voice: selectedVoice(podcast.language), engine, local_only: Boolean(localOnly), rate: 0.92},
        sendRemote, output: "blob"});
      download(blob, podcast.format + ".wav");
    }));
    downloadButton.title = t("Télécharger l’audio (une seule voix)", "Download the audio (one voice)");
    const deleteButton = button("🗑", () => run(async () => {
      if (!confirm(t("Supprimer ce podcast ?", "Delete this podcast?"))) return;
      await api("/documents/" + requireDoc() + "/podcasts/" + encodeURIComponent(podcast.id), {method: "DELETE"});
      await loadDashboard();
    }));
    deleteButton.className = "danger podcast-delete";
    deleteButton.title = t("Supprimer ce podcast", "Delete this podcast");
    const controls = node("div", undefined, "podcast-controls");
    controls.append(prevBtn, playBtn, nextBtn, speed, downloadButton, deleteButton);
    const progressRow = node("div", undefined, "podcast-progress-row");
    progressRow.append(progress, progressLabel);
    const extras = node("div", undefined, "podcast-extras");
    const askBtn = button(t("✋ Poser une question à ", "✋ Ask ") + (speakers.length >= 2 ? speakers.slice(0, 2).join(t(" et ", " and ")) : t("la professeure", "the teacher")), () => {
      if (playing) pause();
      podcastAsk(podcast, card, speakers);
    });
    const flashBtn = button(t("⚡ Question éclair", "⚡ Quick question"), () => {
      if (playing) pause();
      void podcastFlash(podcast, card);
    });
    askBtn.className = "podcast-ask-btn";
    flashBtn.className = "podcast-flash-btn";
    flashBtn.hidden = !studyFeatures.quick_question;
    extras.append(askBtn, flashBtn);
    const qa = node("div", undefined, "podcast-qa");
    qa.hidden = true;
    const flash = node("div", undefined, "podcast-flash");
    flash.hidden = true;
    card.append(cover, stage, caption, progressRow, controls, extras, qa, flash, status, mount, transcript, node("small", sourceLabel(podcast.sources), "podcast-sources"));
    render();
    return card;
  }));
}

function showProgress(progress) {
  byId("metrics").replaceChildren();
  byId("studyPlan").replaceChildren();
  if (!progress) return;
  const values = [
    [progress.graded_correct + "/" + progress.graded_total, t("Réponses aux quiz", "Quiz answers")],
    [progress.due_cards, t("Fiches à réviser", "Flashcards due")],
    [progress.self_assessed.correct + "/" + progress.self_assessed.attempts,
      t("Autoévaluation", "Self-assessment")],
  ];
  values.forEach(([value, label]) => {
    const metric = node("div", undefined, "study-item");
    metric.append(node("strong", value, "metric"), node("span", label));
    byId("metrics").append(metric);
  });
  const plan = byId("studyPlan");
  refreshCourseMemoryDock();
  const memCard = renderCourseMemoryCard();
  if (memCard) plan.append(memCard);
  plan.append(node("h2", t("Parcours de révision", "Review plan")));
  if (progress.review_pages.length) {
    plan.append(node("p", t("Pages à reprendre en priorité", "Priority pages to review") + " · " + progress.review_pages.join(", ")));
    plan.append(button(t("Réviser avec le professeur", "Review with the tutor"), () => run(async () => {
      const mem = buildCourseMemory();
      if (mem.weaknesses.length) {
        await reteachWeakness(mem.weaknesses[0]);
      } else {
        showPanel("tutor");
        await sendTutor("lesson", t("Reprenons les notions des pages ", "Review the concepts on pages ") + progress.review_pages.join(", "), progress.review_pages.slice(0, 15));
      }
    })));
  } else {
    plan.append(node("p", t("Faites un quiz pour cibler vos révisions.", "Take a quiz to identify what to review.")));
  }
}

const boardPanel = byId("interactiveBoard");
byId("boardFullscreen")?.addEventListener("click", async () => {
  try {
    if (document.fullscreenElement === boardPanel) await document.exitFullscreen();
    else await boardPanel.requestFullscreen();
  } catch {
    notice(t("Le plein écran est indisponible dans ce navigateur.", "Fullscreen is unavailable in this browser."));
  }
});
const boardAvatar = byId("professorAvatarDock");
const avatarHome = boardAvatar?.parentNode;
const avatarNext = boardAvatar?.nextSibling;
const courseRoadmap = byId("readerRoadmapDock");
const roadmapHome = courseRoadmap?.parentNode;
const roadmapNext = courseRoadmap?.nextSibling;
const boardReader = byId("reader");
const readerHome = boardReader?.parentNode;
const readerNext = boardReader?.nextSibling;

const boardQuizMount = byId("boardQuizMount");
const boardQuizFields = ["chapterQuizTitle", "quizForm", "quizResults", "continueLesson"]
  .map(id => byId(id));
let boardQuiz = null;

function showChapterQuizOnBoard(quiz, title) {
  if (!boardQuiz) {
    boardQuizFields.forEach(element => {
      const placeholder = document.createComment(element.id);
      element.before(placeholder);
      boardQuizMount.append(element);
      element.boardQuizPlaceholder = placeholder;
    });
  }
  boardQuiz = {id: quiz.id, title, index: 0, answers: new Map()};
  showPanel("interactiveBoard");
  boardPanel.classList.add("is-chapter-quiz");
  boardQuizMount.hidden = false;
  showQuiz(quiz);
  boardQuizMount.scrollIntoView({block: "nearest"});
}

function closeBoardQuiz() {
  if (!boardQuiz) return;
  boardQuiz = null;
  boardQuizMount.hidden = true;
  boardPanel.classList.remove("is-chapter-quiz");
  byId("boardQuizNavigation")?.remove();
  boardQuizFields.forEach(element => element.boardQuizPlaceholder.replaceWith(element));
  showQuiz(state.data?.quizzes.find(quiz => quiz.id === state.quiz));
}

function configureBoardQuizNavigation(cards) {
  const session = boardQuiz;
  const navigation = node("div", undefined, "board-quiz-navigation");
  navigation.id = "boardQuizNavigation";
  const counter = node("output");
  const previous = button(t("Précédent", "Previous"), () => {
    session.index--;
    update();
  });
  const next = button(t("Suivant", "Next"), () => {
    const card = cards[session.index];
    if (!card.classList.contains("is-answered") && !card.classList.contains("quiz-type-order")) {
      card.querySelector("input, select, textarea")?.reportValidity?.();
      notice(t("Réponds à cette question avant de passer à la suivante.", "Answer this question before moving on."));
      return;
    }
    session.index++;
    update();
  });
  previous.type = next.type = "button";
  navigation.append(previous, counter, next);
  const submit = byId("submitQuiz");
  submit.before(navigation);
  cards.forEach((card, index) => {
    const choices = [...card.querySelectorAll("input")];
    const saved = session.answers.get(index);
    if (saved !== undefined && choices[saved]) {
      choices[saved].checked = true;
      choices[saved].dispatchEvent(new Event("change"));
    }
    card.addEventListener("change", () => {
      const choice = choices.find(input => input.checked);
      if (choice) session.answers.set(index, Number(choice.value));
    });
  });
  function update() {
    cards.forEach((card, index) => { card.hidden = index !== session.index; });
    previous.disabled = session.index === 0;
    next.hidden = session.index >= cards.length - 1;
    submit.hidden = !next.hidden;
    counter.textContent = t(`Question ${session.index + 1} sur ${cards.length}`,
      `Question ${session.index + 1} of ${cards.length}`);
  }
  update();
}

function syncBoardPlanToggle() {
  const btn = byId("boardTogglePlanBtn");
  if (!btn || !boardPanel) return;
  const hidden = boardPanel.classList.contains("board-plan-hidden");
  btn.setAttribute("aria-expanded", String(!hidden));
  btn.textContent = hidden ? t("Sommaire", "Summary") : t("Masquer le sommaire", "Hide summary");
  btn.dataset.en = hidden ? "Summary" : "Hide summary";
}

function setBoardPlanVisible(visible) {
  if (!boardPanel) return;
  boardPanel.classList.toggle("board-plan-hidden", !visible);
  if (visible) {
    const dock = byId("readerRoadmapDock");
    if (dock && byId("readerRoadmapList")?.childElementCount) dock.hidden = false;
    const outline = byId("boardChapterOutline");
    if (outline && byId("boardChapterSections")?.childElementCount) outline.hidden = false;
  }
  syncBoardPlanToggle();
}

const voiceAvatarHome = boardAvatar ? {parent: boardAvatar.parentNode, next: boardAvatar.nextSibling} : null;
function showPanel(name) {
  if (name !== "voiceRoom") {
    stopConversationLesson();
    endVoiceConversation();
  }
  // Owner 2026-12-22: in Conversation the professor is seen, large, above what she says.
  const voiceMount = byId("voiceAvatarMount");
  if (boardAvatar && voiceMount) {
    if (name === "voiceRoom") {
      voiceMount.append(boardAvatar);
      if (boardAvatar.hidden) setProfessorAvatar("classroom-ready");
    } else if (boardAvatar.parentNode === voiceMount && voiceAvatarHome) {
      voiceAvatarHome.parent.insertBefore(boardAvatar, voiceAvatarHome.next);
      if (name !== "interactiveBoard") setProfessorAvatar("hidden");
    }
  }
  if (name === "interactiveBoard") {
    window.ProfesseurBoard?.refreshContext();
    if (boardPanel) boardPanel.hidden = false;
    // the summary stays as it is (hidden when a lesson starts, owner 2026-12-22)
    syncBoardPlanToggle();
    if (boardReader && state.doc) {
      const mount = byId("boardReaderMount");
      if (mount && boardReader.parentNode !== mount) mount.append(boardReader);
      boardReader.hidden = false;
    }
    if (boardAvatar) {
      byId("boardAvatarMount").append(boardAvatar);
      if (boardAvatar.hidden && boardPanel.classList.contains("is-guided-board")) setProfessorAvatar("classroom-ready");
    }
    if (courseRoadmap) byId("boardRoadmapMount").append(courseRoadmap);
    requestAnimationFrame(() => {
      if (!boardPanel?.hidden) {
        if (boardPanel.classList.contains("is-guided-board")) {
          window.scrollTo({top: 0, left: 0, behavior: "auto"});
        } else {
          boardPanel.scrollIntoView({block: "start"});
        }
      }
    });
    return;
  }
  if (boardPanel && !boardPanel.hidden) {
    // An explicit exit keeps the resume point without reopening the board on F5.
    const saved = savedBoardLesson();
    if (saved && state.doc) {
      const key=preference("board-resume:" + state.doc);
      if (activeBoardCheckpoint?.id===saved.id) activeBoardCheckpoint.closed=true;
      try {
        const cache=sessionStorage.getItem(key)?sessionStorage:localStorage;
        cache.setItem(key,JSON.stringify({...saved,closed:true}));
      } catch {}
    }
    closeBoardQuiz();
    chapterQuestions?.abort();
    window.ProfesseurBoard?.handleSpeechStop();
    if (document.fullscreenElement === boardPanel) void document.exitFullscreen().catch(() => {});
    disposeNarrationFigures?.();
    disposeNarrationFigures = null;
    renderBoardSourceFigures(null, {});
    renderBoardSourceTables(null, {});
    boardPanel.hidden = true;
    setProfessorAvatar("hidden");
    if (boardAvatar) avatarHome.insertBefore(boardAvatar, avatarNext);
    if (courseRoadmap) roadmapHome.insertBefore(courseRoadmap, roadmapNext);
    if (boardReader && readerHome && boardReader.parentNode !== readerHome) {
      readerHome.insertBefore(boardReader, readerNext);
    }
    if (name === "quiz" || name === "tutor") window.revealStudyPanel?.();
  }
  document.querySelectorAll("[data-panel]").forEach(item => {
    const isTarget = item.dataset.panel === name;
    const pressed = isTarget && !(name === "msLearn" && learnCatalog.platform === "google");
    item.setAttribute("aria-pressed", String(pressed));
    byId(item.dataset.panel).hidden = !isTarget;
  });
  const navGoogle = byId("navGoogleLearn");
  if (navGoogle) navGoogle.setAttribute("aria-pressed", String(name === "msLearn" && learnCatalog.platform === "google"));
  if (["quiz", "audio", "cards", "summaryPane", "mindmap", "notesPane"].includes(name)) void loadQuizChapters();
  if (name === "cards") void loadPdfFigures();
  if (name === "msLearn") void ensureLearnCatalog();
  if (name === "servicenowPane") void ensureServiceNowPanel();
  if (name === "novasavoPane") void ensureNovaSavoPanel();
}

const player = byId("player");
const audioHome = player.parentElement;
let audioUrl;
let avatarRaf = 0;
let avatarAudioCtx = null;
let avatarAnalyser = null;
let avatarData = null;
let avatarMediaUrl = "";
let avatarCustomType = "";
let avatarCustomName = "";
let avatarPreviewTimer = 0;
const AVATAR_POSES = {
  temi: [
    "/assets/professor-temi.jpg?v=originkit-v9",
    "/assets/professor-temi-1.jpg?v=originkit-v9",
    "/assets/professor-temi-2.jpg?v=originkit-v9",
    "/assets/professor-temi-3.jpg?v=originkit-v9",
  ],
  male: [
    "/assets/professor-male.jpg?v=originkit-v9",
    "/assets/professor-male-1.jpg?v=originkit-v9",
    "/assets/professor-male-2.jpg?v=originkit-v9",
    "/assets/professor-male-3.jpg?v=originkit-v9",
  ],
};
// Owner (25 Dec 2026): Temi and the Professeur are video avatars. Two "talk" clips and one
// "listen" clip each, played by video-avatar.js; the poster has the same framing as the clips.
// The old single clip (professor-temi.mp4) and the pose pictures stay on disk for rollback.
const AVATAR_VIDEO_SETS = {
  temi: {
    poster: "/assets/temi-poster.jpg?v=video-avatar-1",
    talk: ["/assets/temi-talk-1.mp4?v=video-avatar-1", "/assets/temi-talk-2.mp4?v=video-avatar-1"],
    listen: "/assets/temi-listen.mp4?v=video-avatar-1",
  },
  male: {
    poster: "/assets/professor-male-poster.jpg?v=video-avatar-1",
    talk: ["/assets/professor-male-talk-1.mp4?v=video-avatar-1", "/assets/professor-male-talk-2.mp4?v=video-avatar-1"],
    listen: "/assets/professor-male-listen.mp4?v=video-avatar-1",
  },
};
let videoAvatar = null;
let videoAvatarKind = "";
function videoAvatarSetFor(kind) {
  return window.ProfesseurVideoAvatar?.create ? AVATAR_VIDEO_SETS[kind] || null : null;
}
// Create the player once per kind; destroy it when another avatar is chosen.
function syncVideoAvatar(kind) {
  const set = videoAvatarSetFor(kind);
  const frame = byId("avatarPortraitFrame");
  if (videoAvatar && videoAvatarKind === kind && set) return videoAvatar;
  if (videoAvatar) { videoAvatar.destroy(); videoAvatar = null; videoAvatarKind = ""; }
  frame?.classList.toggle("has-video-avatar", Boolean(set && frame));
  if (!set || !frame) return null;
  videoAvatar = window.ProfesseurVideoAvatar.create(frame, set);
  videoAvatarKind = kind;
  return videoAvatar;
}
function activeAvatarVideoUrl(kind) {
  if (kind === "custom" && avatarCustomType === "video" && avatarMediaUrl) return avatarMediaUrl;
  return "";
}
const VALID_AVATAR_STYLES = new Set(["duo", "duo-f", "duo-m", "auto", "temi", "male", "cartoon", "custom", "off"]);
// Owner (25 Dec 2026): the animated Aria, Léo and Animé Studio avatars are removed from the list.
// A saved choice of one of them moves to the AI duo avatar of the same kind.
const RETIRED_AVATAR_STYLES = {anime: "duo", "anime-f": "duo-f", "anime-m": "duo-m"};
if (RETIRED_AVATAR_STYLES[localStorage.getItem("studyAvatarStyle")]) {
  localStorage.setItem("studyAvatarStyle", RETIRED_AVATAR_STYLES[localStorage.getItem("studyAvatarStyle")]);
}
if (localStorage.getItem("studyAvatarMigrated") !== "duo-perso-v1") {
  localStorage.setItem("studyAvatarMigrated", "duo-perso-v1");
  localStorage.setItem("studyAvatarStyle", "duo");
}
let avatarStyle = VALID_AVATAR_STYLES.has(localStorage.getItem("studyAvatarStyle"))
  ? localStorage.getItem("studyAvatarStyle")
  : "duo";
if (avatarStyle === "custom" && !avatarMediaUrl) avatarStyle = "duo";
let animeAvatarEngine = null;
function ensureAnimeEngine() {
  const cv = byId("profAnimeCanvas");
  if (!animeAvatarEngine && cv && window.ProfesseurAnimeAvatar?.createEngine) {
    animeAvatarEngine = window.ProfesseurAnimeAvatar.createEngine(cv);
  }
  return animeAvatarEngine;
}
function isDuoAvatarKind(kind) {
  return kind === "duo" || kind === "duo-f" || kind === "duo-m";
}
function isAnimeAvatarKind(kind) {
  return isDuoAvatarKind(kind) || kind === "anime" || kind === "anime-f" || kind === "anime-m";
}
function animeAvatarGender(kind) {
  if (kind === "anime-m" || kind === "duo-m") return "male";
  if (kind === "anime-f" || kind === "duo-f") return "female";
  return isMaleVoiceActive() ? "male" : "female";
}
let avatarPoseIdx = 0;
let avatarLastGestureTs = 0;
let avatarSilentSince = 0;

// Owner (23 Dec 2026): choosing a man as the professor (Atlas…) makes a man's voice speak:
// Rémy in French, Andrew in English; choosing a woman goes back to Vivienne / Emma.
// Pierre before Marc in French: about 0.3 s against 2 s per sentence on the PC.
const PROFESSOR_LOCAL_VOICES = {
  male: {fr: "Piper Pierre", en: "Supertonic Marc"},
  female: {fr: "Piper Siwis", en: "Supertonic Claire"},
};
const PROFESSOR_EDGE_VOICES = {
  male: {fr: "fr-FR-RemyMultilingualNeural", en: "en-US-AndrewMultilingualNeural"},
  female: {fr: "fr-FR-VivienneMultilingualNeural", en: "en-US-EmmaMultilingualNeural"},
};
function avatarChoiceGender(choice) {
  if (["anime-m", "duo-m", "male"].includes(choice)) return "male";
  if (["anime-f", "duo-f", "temi"].includes(choice)) return "female";
  return "";
}
function matchVoiceToProfessor(gender = localStorage.getItem(preference("professorVoiceGender")) || "") {
  if (!PROFESSOR_EDGE_VOICES[gender]) return;
  const lang = byId("language")?.value === "en" ? "en" : "fr";
  const id = PROFESSOR_EDGE_VOICES[gender][lang];
  localStorage.setItem(preference("professorVoiceGender"), gender);
  localStorage.setItem(preference("edgeVoice"), id);
  const select = byId("edgeTtsVoice");
  if (select && [...select.options].some(option => option.value === id)) select.value = id;
  // Offline voice of the same gender, when it is installed (owner's choice 24 Dec 2026).
  const local = PROFESSOR_LOCAL_VOICES[gender][lang];
  const localSelect = byId("voice");
  const installed = (state.settings?.voices || []).some(v => v.name === local && String(v.language || "").toLowerCase().startsWith(lang));
  if (local !== undefined && (local === "" || installed)) {
    localStorage.setItem(preference("voice:" + lang), local);
    if (localSelect && [...localSelect.options].some(option => option.value === local)) localSelect.value = local;
  }
}

// The local voice of each gender is picked by the server (library.LOCAL_VOICES_BY_GENDER):
// owner's choice 24 Dec 2026, FR man Marc / Pierre, FR woman Siwis, EN Marc / Claire.
const MALE_VOICE_NAME = /(marc|gilles|pierre|tom|paul|henri|claude|remy|antoine|andrew|onyx|echo|adam|antoni|david|mark|george|guy|christopher|ryan|daniel|thomas|eric|charon|fenrir|puck|orus|alnilam|michael|am_|bm_|male|homme)/i;
function preferredVoiceGender() {
  return localStorage.getItem(preference("professorVoiceGender")) || "";
}

function isMaleVoiceActive() {
  const lang = byId("language")?.value || "fr";
  const chosen = applied("readingEngine") || (state.settings.kokoro_tts ? "kokoro" : "local");
  const activeV = chosen === "edge"
    ? (applied("edgeVoice") || "")
    : chosen === "kokoro"
    ? (applied("kokoroVoice") || "")
    : chosen === "openai"
    ? (applied("openaiVoice") || "")
    : (selectedVoice(lang) || byId("voice")?.value || "");
  return MALE_VOICE_NAME.test(activeV);
}

function resolvedAvatarKind() {
  if (avatarStyle === "auto") return isMaleVoiceActive() ? "male" : "temi";
  return avatarStyle;
}

function setAvatarPoseLayer(idx) {
  const safe = Math.max(0, Math.min(3, idx));
  if (safe === avatarPoseIdx) return;
  avatarPoseIdx = safe;
  for (let i = 0; i < 4; i++) {
    byId("profPose" + i)?.classList.toggle("is-active", i === safe);
  }
}

function avatarSpeakingLabel() {
  const kind = resolvedAvatarKind();
  if (isDuoAvatarKind(kind)) {
    return animeAvatarGender(kind) === "male"
      ? t("Atlas explique…", "Atlas explains…")
      : t("Nova explique…", "Nova explains…");
  }
  if (isAnimeAvatarKind(kind)) {
    return animeAvatarGender(kind) === "male"
      ? t("Léo explique…", "Léo explains…")
      : t("Aria explique…", "Aria explains…");
  }
  if (kind === "temi") return t("Temi explique…", "Temi explains…");
  if (kind === "male") return t("Professeur explique…", "Professor explains…");
  if (kind === "cartoon") return isMaleVoiceActive() ? t("Professeur explique…", "Professor explains…") : t("Temi explique…", "Temi explains…");
  if (kind === "custom") return avatarCustomName ? avatarCustomName + "…" : t("Avatar explique…", "Avatar explains…");
  return t("Professeur explique…", "Explaining…");
}

function syncAvatarPickerUi() {
  const btn = byId("openAvatarPicker");
  const kind = resolvedAvatarKind();
  const labels = {
    duo: animeAvatarGender("duo") === "male" ? t("🎭 Atlas (IA)", "🎭 Atlas (AI)") : t("🎭 Nova (IA)", "🎭 Nova (AI)"),
    "duo-f": t("🎭 Nova (IA)", "🎭 Nova (AI)"),
    "duo-m": t("🎭 Atlas (IA)", "🎭 Atlas (AI)"),
    anime: animeAvatarGender("anime") === "male" ? t("🎭 Léo (Animé)", "🎭 Léo (Anime)") : t("🎭 Aria (Animé)", "🎭 Aria (Anime)"),
    "anime-f": t("🎭 Aria (Animé)", "🎭 Aria (Anime)"),
    "anime-m": t("🎭 Léo (Animé)", "🎭 Léo (Anime)"),
    auto: kind === "male" ? t("🎭 Professeur", "🎭 Professor") : t("🎭 Temi", "🎭 Temi"),
    temi: t("🎭 Temi", "🎭 Temi"),
    male: t("🎭 Professeur", "🎭 Professor"),
    cartoon: t("🎭 Dessin animé", "🎭 Cartoon"),
    custom: t("🎭 Perso", "🎭 Custom"),
    off: t("🎭 Off", "🎭 Off"),
  };
  if (btn) {
    const activeLabel = (labels[avatarStyle] || t("Avatar", "Avatar")).replace(/^🎭\s*/, "");
    btn.textContent = "🎭";
    btn.title = t(`Avatar : ${activeLabel} — cliquer pour changer`, `Avatar: ${activeLabel} — click to change`);
  }
  document.querySelectorAll("[data-avatar-choice]").forEach(card => {
    card.setAttribute("aria-pressed", String(card.dataset.avatarChoice === avatarStyle));
  });
}

function applyAvatarStyle(style) {
  avatarStyle = VALID_AVATAR_STYLES.has(style) ? style : (RETIRED_AVATAR_STYLES[style] || "duo");
  localStorage.setItem("studyAvatarStyle", avatarStyle === "custom" ? "duo" : avatarStyle);
  const kind = resolvedAvatarKind();
  const frame = byId("avatarPortraitFrame");
  const animeCanvas = byId("profAnimeCanvas");
  const temiSvg = byId("profTemiSvg");
  const maleSvg = byId("profMaleSvg");
  const vid = byId("profAvatarVideo");
  const poseImgs = [0, 1, 2, 3].map(i => byId("profPose" + i));

  const videoSet = videoAvatarSetFor(kind);
  syncVideoAvatar(kind);
  const showAnime = isAnimeAvatarKind(kind);
  const showPortrait = kind === "temi" || kind === "male" || kind === "custom";
  const maleVoice = isMaleVoiceActive();
  if (frame) frame.toggleAttribute("hidden", !showPortrait);
  if (animeCanvas) animeCanvas.toggleAttribute("hidden", !showAnime);
  if (temiSvg) temiSvg.toggleAttribute("hidden", !(kind === "cartoon" && !maleVoice));
  if (maleSvg) maleSvg.toggleAttribute("hidden", !(kind === "cartoon" && maleVoice));
  if (showAnime) {
    if (vid) { vid.pause(); vid.toggleAttribute("hidden", true); }
    ensureAnimeEngine()?.updateAndDraw({
      gender: animeAvatarGender(kind),
      language: byId("language")?.value || "fr",
      speaking: Boolean(byId("professorAvatarDock")?.classList.contains("is-speaking")),
      paused: Boolean(byId("professorAvatarDock")?.classList.contains("is-paused")),
      level: 0,
    });
  }

  if (kind === "temi" || kind === "male") {
    const videoSrc = activeAvatarVideoUrl(kind);
    if (videoSrc && vid) {
      poseImgs.forEach(img => img?.toggleAttribute("hidden", true));
      vid.muted = true;
      vid.defaultMuted = true;
      vid.volume = 0;
      vid.loop = true;
      vid.playsInline = true;
      vid.poster = AVATAR_POSES[kind][0];
      if (vid.dataset.srcKey !== videoSrc) {
        vid.dataset.srcKey = videoSrc;
        vid.src = videoSrc;
        vid.load();
      }
      vid.toggleAttribute("hidden", false);
      if (byId("professorAvatarDock")?.classList.contains("is-speaking")) {
        void vid.play().catch(() => {});
      }
    } else if (videoSet) {
      // The clips play above the poster; the pose pictures have another framing, so they stay hidden.
      if (vid) { vid.pause(); vid.toggleAttribute("hidden", true); }
      poseImgs.forEach((img, idx) => {
        if (!img) return;
        if (idx === 0) {
          if (img.getAttribute("src") !== videoSet.poster) img.src = videoSet.poster;
          img.alt = kind === "male" ? "Professeur IA" : "Temi — Professeure IA";
          img.classList.add("is-active");
          img.toggleAttribute("hidden", false);
        } else {
          img.classList.remove("is-active");
          img.toggleAttribute("hidden", true);
        }
      });
      avatarPoseIdx = 0;
    } else {
      if (vid) { vid.pause(); vid.toggleAttribute("hidden", true); }
      const srcs = AVATAR_POSES[kind];
      poseImgs.forEach((img, idx) => {
        if (!img) return;
        if (img.getAttribute("src") !== srcs[idx]) img.src = srcs[idx];
        if (idx === 0) img.alt = kind === "male" ? "Professeur IA" : "Temi — Professeure IA";
        img.toggleAttribute("hidden", false);
      });
    }
  } else if (kind === "custom" && avatarMediaUrl) {
    if (avatarCustomType === "video") {
      poseImgs.forEach(img => img?.toggleAttribute("hidden", true));
      if (vid) {
        vid.muted = true;
        vid.defaultMuted = true;
        vid.volume = 0;
        vid.loop = true;
        vid.playsInline = true;
        if (vid.dataset.srcKey !== avatarMediaUrl) {
          vid.dataset.srcKey = avatarMediaUrl;
          vid.src = avatarMediaUrl;
          vid.load();
        }
        vid.toggleAttribute("hidden", false);
      }
    } else {
      if (vid) { vid.pause(); vid.toggleAttribute("hidden", true); }
      poseImgs.forEach((img, idx) => {
        if (!img) return;
        if (idx === 0) {
          img.src = avatarMediaUrl;
          img.classList.add("is-active");
          img.toggleAttribute("hidden", false);
        } else {
          img.classList.remove("is-active");
          img.toggleAttribute("hidden", true);
        }
      });
    }
  }
  syncAvatarPickerUi();
  if (avatarStyle === "off") setProfessorAvatar("hidden");
}
applyAvatarStyle(avatarStyle);
byId("voice")?.addEventListener("change", () => {
  if (avatarStyle === "auto" || avatarStyle === "cartoon" || avatarStyle === "anime") applyAvatarStyle(avatarStyle);
});

function ensureAvatarAnalyser() {
  if (avatarAnalyser || typeof AudioContext === "undefined") return;
  try {
    avatarAudioCtx = new AudioContext();
    const src = avatarAudioCtx.createMediaElementSource(player);
    avatarAnalyser = avatarAudioCtx.createAnalyser();
    avatarAnalyser.fftSize = 128;
    avatarData = new Uint8Array(avatarAnalyser.frequencyBinCount);
    // Transparent bit-exact passthrough: preserves natural vocal timbre and avoids compressor release artifacts
    src.connect(avatarAnalyser);
    avatarAnalyser.connect(avatarAudioCtx.destination);
  } catch {
    avatarAnalyser = null;
  }
}

function setProfessorAvatar(mode) {
  const dock = byId("professorAvatarDock");
  const badge = byId("avatarStateBadge");
  const ppBtn = byId("avatarPlayPauseBtn");
  const mouths = dock ? [...dock.querySelectorAll(".prof-mouth")] : [];
  const vid = byId("profAvatarVideo");
  const eqBars = dock ? [...dock.querySelectorAll(".avatar-eq span")] : [];
  if (!dock) return;
  if (mode !== "hidden" && avatarStyle === "off") {
    dock.hidden = true;
    document.body.classList.remove("avatar-dock-visible");
    return;
  }
  if (mode === "speaking" && (avatarStyle === "auto" || avatarStyle === "cartoon" || avatarStyle === "anime" || avatarStyle === "duo")) applyAvatarStyle(avatarStyle);
  if (avatarRaf) {
    cancelAnimationFrame(avatarRaf);
    avatarRaf = 0;
  }
  const labOverlayOpen = Boolean(byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden);
  if (mode === "hidden" && avatarStyle !== "off") {
    if (labOverlayOpen) mode = "lab-ready";
    else if (!boardPanel?.hidden && boardPanel.classList.contains("is-guided-board")) mode = "classroom-ready";
    else if (byId("voiceAvatarMount")?.contains(dock) && !byId("voiceRoom")?.hidden) mode = "classroom-ready";
  }
  if (mode === "hidden") {
    dock.hidden = true;
    document.body.classList.remove("avatar-dock-visible");
    dock.classList.remove("is-speaking", "is-paused", "is-listening", "is-lab-coach");
    dock.style.setProperty("--voice-lvl", "0");
    setAvatarPoseLayer(0);
    mouths.forEach(m => { m.style.transform = "scaleY(0.35)"; });
    eqBars.forEach(bar => { bar.style.height = "3px"; });
    if (vid && !vid.hidden) { vid.pause(); vid.currentTime = 0; }
    videoAvatar?.set("still");
    return;
  }
  dock.hidden = false;
  document.body.classList.add("avatar-dock-visible");
  dock.classList.toggle("is-lab-coach", labOverlayOpen);
  if (mode === "lab-ready" || mode === "classroom-ready") {
    videoAvatar?.set("listen");
    dock.classList.remove("is-speaking", "is-paused", "is-listening");
    dock.style.setProperty("--voice-lvl", "0.08");
    setAvatarPoseLayer(0);
    if (badge) badge.textContent = mode === "classroom-ready"
      ? t("Posez votre question au micro", "Ask a question using the microphone")
      : t("🧪 Coach Labo · Maintenez 🎤", "🧪 Lab Coach · Hold 🎤");
    if (ppBtn) ppBtn.textContent = "▶";
    mouths.forEach(m => { m.style.transform = "scaleY(0.30)"; });
    eqBars.forEach(bar => { bar.style.height = "3px"; });
    if (vid && !vid.hidden) vid.pause();
    const kLab = resolvedAvatarKind();
    if (isAnimeAvatarKind(kLab)) {
      ensureAnimeEngine()?.updateAndDraw({
        style: isDuoAvatarKind(kLab) ? "duo" : "anime",
        gender: animeAvatarGender(kLab),
        language: byId("language")?.value || "fr",
        speaking: false,
        paused: false,
        level: 0.05,
      });
    }
    return;
  }
  if (mode === "listening") {
    videoAvatar?.set("listen");
    dock.classList.remove("is-speaking", "is-paused");
    dock.classList.add("is-listening");
    dock.style.setProperty("--voice-lvl", "0.28");
    setAvatarPoseLayer(0);
    if (badge) badge.textContent = t("🎤 Je vous écoute…", "🎤 Listening…");
    if (ppBtn) ppBtn.textContent = "▶";
    mouths.forEach(m => { m.style.transform = "scaleY(0.32)"; });
    if (vid && !vid.hidden) vid.pause();
    const kList = resolvedAvatarKind();
    if (isAnimeAvatarKind(kList)) {
      ensureAnimeEngine()?.updateAndDraw({
        style: isDuoAvatarKind(kList) ? "duo" : "anime",
        gender: animeAvatarGender(kList),
        language: byId("language")?.value || "fr",
        speaking: false,
        paused: false,
        level: 0.12,
      });
    }
    return;
  }
  dock.classList.remove("is-listening");
  if (mode === "paused") {
    videoAvatar?.set("still");
    dock.classList.remove("is-speaking");
    dock.classList.add("is-paused");
    dock.style.setProperty("--voice-lvl", "0");
    setAvatarPoseLayer(0);
    if (badge) badge.textContent = t("En pause", "Paused");
    if (ppBtn) ppBtn.textContent = "▶";
    mouths.forEach(m => { m.style.transform = "scaleY(0.28)"; });
    eqBars.forEach(bar => { bar.style.height = "4px"; });
    if (vid && !vid.hidden) vid.pause();
    const kPaused = resolvedAvatarKind();
    if (isAnimeAvatarKind(kPaused)) {
      ensureAnimeEngine()?.updateAndDraw({
        style: isDuoAvatarKind(kPaused) ? "duo" : "anime",
        gender: animeAvatarGender(kPaused),
        language: byId("language")?.value || "fr",
        speaking: false,
        paused: true,
        level: 0,
      });
    }
    return;
  }
  dock.classList.remove("is-paused");
  dock.classList.add("is-speaking");
  if (badge) badge.textContent = avatarSpeakingLabel();
  if (ppBtn) ppBtn.textContent = "⏸";
  if (vid && !vid.hidden && vid.getAttribute("src")) {
    vid.muted = true;
    vid.volume = 0;
    void vid.play().catch(() => {});
  }
  ensureAvatarAnalyser();
  if (avatarAudioCtx?.state === "suspended") void avatarAudioCtx.resume().catch(() => {});

  const kind = resolvedAvatarKind();
  const hasVideo = Boolean(activeAvatarVideoUrl(kind) && vid && !vid.hidden);
  const useMultiPose = !hasVideo && !videoAvatar && (kind === "temi" || kind === "male");
  videoAvatar?.set("talk");
  const gestureSeq = [1, 2, 1, 3, 2];
  let seqPos = 0;
  avatarLastGestureTs = performance.now();
  avatarSilentSince = 0;
  if (useMultiPose) setAvatarPoseLayer(1);

  const tick = ts => {
    if (!dock.classList.contains("is-speaking")) return;
    let level = 0;
    let lowBand = 0;
    let midBand = 0;
    let highBand = 0;
    let hasLiveAudio = false;
    if (avatarAnalyser && avatarData) {
      avatarAnalyser.getByteFrequencyData(avatarData);
      let sum = 0, lo = 0, md = 0, hi = 0;
      for (let i = 1; i < Math.min(24, avatarData.length); i++) {
        const v = avatarData[i];
        sum += v;
        if (i <= 5) lo += v;
        else if (i <= 13) md += v;
        else hi += v;
      }
      level = sum / (23 * 255);
      lowBand = lo / (5 * 255);
      midBand = md / (8 * 255);
      highBand = hi / (10 * 255);
      hasLiveAudio = !player.paused && Boolean(player.getAttribute("src"));
    }
    const speakingNow = hasLiveAudio ? level > 0.014 : true;
    videoAvatar?.voice(speakingNow, ts);
    const effective = level > 0.014 ? Math.min(1, level * 2.2) : (hasLiveAudio ? 0.08 : (0.34 + Math.abs(Math.sin(ts * 0.011)) * 0.45));
    dock.style.setProperty("--voice-lvl", effective.toFixed(2));
    const fsStage = byId("fullscreenVisualStage");
    if (fsStage && !fsStage.hidden) {
      fsStage.style.setProperty("--voice-lvl", effective.toFixed(2));
    }

    const activeKind = resolvedAvatarKind();
    if (isAnimeAvatarKind(activeKind)) {
      const activeWordEl = karaokeState?.words?.[karaokeState.lastWordIdx];
      ensureAnimeEngine()?.updateAndDraw({
        ts,
        style: isDuoAvatarKind(activeKind) ? "duo" : "anime",
        gender: animeAvatarGender(activeKind),
        language: byId("language")?.value || "fr",
        speaking: speakingNow,
        paused: false,
        level: effective,
        low: lowBand || effective * 0.55,
        mid: midBand || effective * 0.5,
        high: highBand || effective * 0.35,
        currentWord: activeWordEl?.textContent || "",
        followingCourse: Boolean(preview && !byId("reader")?.hidden),
      });
    }

    if (useMultiPose) {
      if (!speakingNow) {
        if (!avatarSilentSince) avatarSilentSince = ts;
        if (ts - avatarSilentSince > 240) setAvatarPoseLayer(0);
      } else {
        avatarSilentSince = 0;
        if (avatarPoseIdx === 0 || ts - avatarLastGestureTs > 1450) {
          seqPos = (seqPos + 1) % gestureSeq.length;
          setAvatarPoseLayer(gestureSeq[seqPos]);
          avatarLastGestureTs = ts;
        }
      }
    }

    const open = level > 0.015
      ? Math.min(3.1, 0.45 + level * 4.4)
      : (hasLiveAudio ? 0.35 : (0.65 + Math.abs(Math.sin(ts * 0.014)) * 1.65));
    mouths.forEach(m => { m.style.transform = "scaleY(" + open.toFixed(2) + ")"; });
    if (eqBars.length) {
      eqBars.forEach((bar, i) => {
        const band = avatarData && level > 0.014
          ? (avatarData[2 + i * 3] || 0) / 255
          : (hasLiveAudio ? 0.06 : Math.abs(Math.sin(ts * 0.012 + i * 1.15)) * 0.72);
        bar.style.height = Math.round(3 + band * 13) + "px";
      });
    }
    avatarRaf = requestAnimationFrame(tick);
  };
  avatarRaf = requestAnimationFrame(tick);
}

function openAvatarDialog() {
  syncAvatarPickerUi();
  byId("avatarPickerDialog")?.showModal();
}

let avatarMicState = null;
let avatarMicStarting = false;
let avatarMicPointerDown = false;
let avatarMicPressStartedAt = 0;

async function resumeInterruptedLesson(resumePlan, myLessonSeq) {
  if (!resumePlan || !state.doc || myLessonSeq !== activeLessonSeq) return;
  const lessonCtx = resumePlan.lessonCtx ? {...resumePlan.lessonCtx, seq: myLessonSeq} : null;
  if (lessonCtx?.guide && lessonCtx.guide !== guidedLesson) return;
  activeLessonRunning = true;
  activeLessonContext = lessonCtx
    ? {...lessonCtx, fullSpoken: resumePlan.remainingText || lessonCtx.fullSpoken || ""}
    : {
        seq: myLessonSeq,
        chapterSpec: null,
        page: selectedPage(),
        title: "",
        language: resumePlan.language || byId("language")?.value || "fr",
        guide: guidedLesson || null,
        visual: null,
        isIllustration: false,
        fullSpoken: resumePlan.remainingText || "",
        quizLaunched: false,
      };
  try {
    const progressive = resumePlan.progressive;
    if (progressive) {
      if (progressive.guide !== guidedLesson || progressive.player.signal.aborted) {
        abandonSuspendedProgressiveLesson(progressive);
        return;
      }
      progressive.owner.seq = myLessonSeq;
      activeProgressiveLesson = progressive;
      if (progressive.boardCheckpoint) window.ProfesseurBoard?.restoreProgressiveCheckpoint?.(progressive.boardCheckpoint);
      notice(t("▶️ Le professeur reprend la leçon là où il s’était arrêté…",
        "▶️ Your teacher is resuming the lesson where it stopped…"));
      progressive.player.resumeFromInterruption();
      const result = await progressive.promise;
      if (!result?.completed || myLessonSeq !== activeLessonSeq) return;
      if (lessonCtx?.quizLaunched) return;
      const quizId = await progressiveQuizId(progressive.guide, progressive.chapter, result);
      if (myLessonSeq !== activeLessonSeq) return;
      if (activeLessonContext?.seq === myLessonSeq) activeLessonContext.quizLaunched = true;
      await launchEndOfChapterQuiz(progressive.chapter, progressive.title, myLessonSeq, progressive.guide || null,
                                   quizId || result.turn?.prepared_quiz_id || null);
      return;
    }
    let completedResume = true;
    const checkpoint = resumePlan.boardCheckpoint;
    if (checkpoint?.documentId === state.doc) {
      completedResume = await playBoardLesson(checkpoint, checkpoint.page, checkpoint.endPage,
                                               checkpoint.scene, checkpoint.step);
      if (!completedResume || myLessonSeq !== activeLessonSeq) return;
      if (lessonCtx?.chapterSpec && !lessonCtx.quizLaunched) {
        const recapped = await playChapterRecap(checkpoint, checkpoint.language || lessonCtx.language);
        if (recapped === false || myLessonSeq !== activeLessonSeq) return;
        await launchEndOfChapterQuiz(lessonCtx.chapterSpec, lessonCtx.title, myLessonSeq, lessonCtx.guide || null,
                                     checkpoint.preparedQuizId);
      }
      return;
    }
    const rem = String(resumePlan.remainingText || "").trim();
    if (rem) {
      const lang = resumePlan.language || byId("language")?.value || "fr";
      const isEn = lang === "en";
      const lead = isEn
        ? "Now let us continue the lesson right where we left off."
        : "Reprenons maintenant le cours exactement là où nous nous étions arrêtés.";
      notice(t("▶️ Le professeur reprend le cours là où il s’était arrêté…", "▶️ Your teacher is resuming the lesson where it stopped…"));
      completedResume = await playTutorReply({
        text: `${lead}\n\n${rem}`,
        language: lang,
      });
      if (myLessonSeq !== activeLessonSeq) return;
    }
    if (completedResume && lessonCtx?.visual) {
      showReaderVisual(lessonCtx.visual, Boolean(lessonCtx.isIllustration));
      await presentFullscreenVisual(lessonCtx.visual, {
        isIllustration: Boolean(lessonCtx.isIllustration),
        language: lessonCtx.language || byId("language")?.value || "fr",
        autoExplain: true,
      });
      if (myLessonSeq !== activeLessonSeq) return;
      showReaderVisual(lessonCtx.visual, Boolean(lessonCtx.isIllustration));
    }
    if (lessonCtx?.chapterSpec && !lessonCtx.quizLaunched) {
      await launchEndOfChapterQuiz(lessonCtx.chapterSpec, lessonCtx.title, myLessonSeq, lessonCtx.guide || null);
    }
  } finally {
    if (myLessonSeq === activeLessonSeq) {
      activeLessonRunning = false;
      if (activeLessonContext?.seq === myLessonSeq) activeLessonContext = null;
    }
  }
}

function stopAvatarMicRecording() {
  if (avatarMicState?.recorder && avatarMicState.recorder.state === "recording") {
    avatarMicState.recorder.stop();
    return true;
  }
  return false;
}

async function startAvatarMicRecording({pressStartedAt = performance.now(), holdMode = false} = {}) {
  const micBtn = byId("avatarMicBtn");
  if (!micBtn || avatarMicStarting) return;
  if (stopAvatarMicRecording()) return;
  if (!state.doc) {
    // If the user is inside the CloudBench lab simulator, auto-attach the first library course if available
    const firstDocOpt = [...(byId("documents")?.options || [])].find(o => o.value);
    if (firstDocOpt && byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden) {
      state.doc = firstDocOpt.value;
    } else {
      notice(t("Sélectionnez d’abord un cours pour poser une question.", "Select a course first to ask a question."));
      return;
    }
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    notice(t("Le micro n’est pas disponible dans ce navigateur.", "Microphone is not available in this browser."));
    return;
  }

  avatarMicStarting = true;
  // Snapshot active lesson state BEFORE interrupting audio so the professor can resume automatically!
  const wasTeachingBeforeMic = Boolean(
    activeLessonRunning
    || state.speech
    || conversationLesson
    || readerHighlightState.speaking
    || !byId("fullscreenVisualStage")?.hidden
  );
  const activeClips = Array.isArray(readerHighlightState.clips) ? readerHighlightState.clips : [];
  const activeIdx = Math.max(0, Number(readerHighlightState.activeClip) || 0);
  let remainingText = activeClips.slice(activeIdx).join(" ").trim();
  const savedCtx = activeLessonContext && activeLessonContext.seq === activeLessonSeq
    ? {...activeLessonContext}
    : null;
  if (!remainingText && savedCtx?.fullSpoken) {
    remainingText = String(savedCtx.fullSpoken).trim();
  }
  // CL-R8-06: a progressive lesson is suspended (not cancelled) and resumed in place.
  const progressiveSuspendToken = {};
  const progressiveLesson = suspendProgressiveLessonForQuestion(progressiveSuspendToken);
  const boardCheckpoint = !progressiveLesson && activeBoardCheckpoint?.documentId === state.doc
    ? {...activeBoardCheckpoint} : null;
  const resumePlan = progressiveLesson
    ? {
        progressive: progressiveLesson,
        remainingText: "",
        boardCheckpoint: null,
        language: savedCtx?.language || progressiveLesson.lang || byId("language")?.value || "fr",
        lessonCtx: savedCtx,
      }
    : wasTeachingBeforeMic && (boardCheckpoint || remainingText || (savedCtx && !savedCtx.quizLaunched))
    ? {
        remainingText,
        boardCheckpoint,
        language: savedCtx?.language || byId("language")?.value || "fr",
        lessonCtx: savedCtx,
      }
    : null;

  // Immediately interrupt the professor so he stops explaining and listens to the student!
  const micResumeSeq = ++activeLessonSeq;
  ++passageExplainSeq;
  activeLessonRunning = false;
  activeLessonContext = null;
  stopConversationLesson();
  stopSpeaking();
  closeFullscreenVisual({stopAudio: false});
  setProfessorAvatar("listening");

  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    micBtn.classList.add("is-recording");
    micBtn.textContent = "⏹";
    micBtn.title = t("Relâcher (ou cliquer) pour envoyer votre question au professeur", "Release (or click) to send your question to the professor");
    notice(holdMode
      ? t("🎤 Le professeur vous écoute… Parlez, puis relâchez 🎤 pour envoyer.", "🎤 Professor is listening… Speak, then release 🎤 to send.")
      : t("🎤 Le professeur vous écoute… Parlez, puis cliquez sur ⏹ pour envoyer.", "🎤 Professor is listening… Speak, then click ⏹ to send."));

    recorder.addEventListener("dataavailable", event => { if (event.data.size) chunks.push(event.data); });
    const safetyTimer = setTimeout(() => {
      if (recorder.state === "recording") recorder.stop();
    }, 25000);

    recorder.addEventListener("stop", async () => {
      try { await handleRecordedQuestion(); }
      finally {
        // A suspended progressive lesson is either resumed or released, never leaked.
        abandonSuspendedProgressiveLesson(progressiveLesson, "question_not_resumed", progressiveSuspendToken);
      }
    });
    const handleRecordedQuestion = async () => {
      clearTimeout(safetyTimer);
      stream.getTracks().forEach(track => track.stop());
      const wasCancelled = Boolean(avatarMicState?.cancelled);
      avatarMicState = null;
      micBtn.classList.remove("is-recording");
      micBtn.textContent = "🎤";
      micBtn.title = t("Maintenir pour poser une question (ou cliquer) — le professeur s’arrête, répond puis reprend le cours", "Hold to ask a question (or click) — professor stops, answers, then resumes the lesson");
      if (wasCancelled) {
        if (progressiveLesson && resumePlan && micResumeSeq === activeLessonSeq) {
          await resumeInterruptedLesson(resumePlan, micResumeSeq);
          return;
        }
        setProfessorAvatar("hidden");
        return;
      }
      const blob = new Blob(chunks, {type: recorder.mimeType || "audio/webm"});
      if (!blob.size) {
        if (resumePlan && micResumeSeq === activeLessonSeq) {
          await resumeInterruptedLesson(resumePlan, micResumeSeq);
        } else {
          setProfessorAvatar("hidden");
        }
        return;
      }
      const badge = byId("avatarStateBadge");
      if (badge) badge.textContent = t("🧠 Transcription…", "🧠 Transcribing…");
      try {
        const fd = new FormData();
        const ext = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
        fd.append("file", blob, "avatar-question." + ext);
        fd.append("language", byId("language")?.value || "fr");
        if (state.doc) fd.append("document_id", state.doc);
        const {text} = await api("/transcribe", {data: fd});
        const heard = String(text || "").trim();
        if (!heard) {
          notice(t("Aucune parole détectée. Maintenez 🎤 pour poser votre question.", "No speech detected. Hold 🎤 to ask your question."));
          if (resumePlan && micResumeSeq === activeLessonSeq) {
            await resumeInterruptedLesson(resumePlan, micResumeSeq);
          } else {
            setProfessorAvatar("hidden");
          }
          return;
        }
        if (byId("question")) byId("question").value = heard;
        const quizOffer = byId("boardQuizChoice");
        if (chapterQuestions && quizOffer && !quizOffer.hidden && wantsQuiz(heard)) {
          setProfessorAvatar("hidden");
          quizOffer.click();
          return;
        }
        if (wantsToMoveOn(heard) && !(byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden)) {
          notice(t("▶️ D'accord, on continue le cours.", "▶️ All right, let's continue the course."));
          if (resumePlan && micResumeSeq === activeLessonSeq) {
            await resumeInterruptedLesson(resumePlan, micResumeSeq);
            return;
          }
          const questionsBox = byId("boardUnderstanding");
          if (chapterQuestions && questionsBox && !questionsBox.hidden) {
            setProfessorAvatar("hidden");
            await continueToNextChapter(byId("boardNextScene"));
            return;
          }
          if (guidedLesson) {
            setProfessorAvatar("hidden");
            await nextChapter();
            return;
          }
        }
        const inCloudLab = Boolean(byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden);
        const effectivePrompt = inCloudLab ? buildCloudbenchCoachPrompt(heard) : heard;
        await explainSelectedPassage(heard, {
          customPrompt: effectivePrompt,
          customNotice: t(`🎙️ Question posée : « ${heard.slice(0, 72)} »…`, `🎙️ Question asked: "${heard.slice(0, 72)}"…`),
          preserveLessonSeq: true,
          onBoard: Boolean(boardCheckpoint || progressiveLesson),
        });
        if (resumePlan && micResumeSeq === activeLessonSeq) {
          await resumeInterruptedLesson(resumePlan, micResumeSeq);
        }
      } catch (err) {
        setProfessorAvatar("hidden");
        notice(err?.message || t("Impossible de transcrire la question.", "Could not transcribe your question."));
        if (resumePlan && micResumeSeq === activeLessonSeq) {
          await resumeInterruptedLesson(resumePlan, micResumeSeq);
        }
      }
    };

    avatarMicState = {recorder, stream, pressStartedAt, holdMode, micResumeSeq};
    recorder.start(100);
    // If user held & released while getUserMedia was initializing, flush cleanly after a short capture buffer
    if (holdMode && !avatarMicPointerDown && (performance.now() - pressStartedAt) >= 320) {
      setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 220);
    }
  } catch (err) {
    stream?.getTracks().forEach(track => track.stop());
    avatarMicState = null;
    micBtn.classList.remove("is-recording");
    micBtn.textContent = "🎤";
    setProfessorAvatar("hidden");
    notice(err?.message || t("Accès au micro refusé ou indisponible.", "Microphone access denied or unavailable."));
    if (resumePlan && micResumeSeq === activeLessonSeq) {
      void resumeInterruptedLesson(resumePlan, micResumeSeq)
        .catch(error => notice(error.message))
        .finally(() => abandonSuspendedProgressiveLesson(progressiveLesson, "question_not_resumed", progressiveSuspendToken));
    } else {
      abandonSuspendedProgressiveLesson(progressiveLesson, "question_not_resumed", progressiveSuspendToken);
    }
  } finally {
    avatarMicStarting = false;
  }
}

const avatarMicBtnEl = byId("avatarMicBtn");
if (avatarMicBtnEl) {
  avatarMicBtnEl.addEventListener("pointerdown", event => {
    if (event.button !== undefined && event.button !== 0) return;
    event.preventDefault();
    if (avatarMicState?.recorder?.state === "recording") {
      stopAvatarMicRecording();
      return;
    }
    avatarMicPointerDown = true;
    avatarMicPressStartedAt = performance.now();
    try { avatarMicBtnEl.setPointerCapture?.(event.pointerId); } catch {}
    void startAvatarMicRecording({pressStartedAt: avatarMicPressStartedAt, holdMode: true});
  });
  const onMicPointerRelease = () => {
    if (!avatarMicPointerDown) return;
    avatarMicPointerDown = false;
    const heldMs = performance.now() - avatarMicPressStartedAt;
    if (heldMs >= 320) {
      // Push-to-Talk: releasing after holding immediately sends the question!
      stopAvatarMicRecording();
    } else if (avatarMicState?.recorder?.state === "recording") {
      // Quick tap (<320ms): stay in toggle recording mode until a 2nd click
      notice(t("🎤 Micro ouvert — parlez puis cliquez sur ⏹ pour envoyer (ou maintenez 🎤 pour parler).", "🎤 Mic open — speak then click ⏹ to send (or hold 🎤 to talk)."));
    }
  };
  avatarMicBtnEl.addEventListener("pointerup", onMicPointerRelease);
  avatarMicBtnEl.addEventListener("pointercancel", onMicPointerRelease);
  avatarMicBtnEl.addEventListener("keydown", event => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    if (avatarMicState?.recorder?.state === "recording") {
      stopAvatarMicRecording();
    } else {
      void startAvatarMicRecording({pressStartedAt: performance.now(), holdMode: false});
    }
  });
}
byId("openAvatarPicker")?.addEventListener("click", openAvatarDialog);
byId("closeAvatarDialog")?.addEventListener("click", () => byId("avatarPickerDialog")?.close());
byId("avatarStyleBtn")?.addEventListener("click", openAvatarDialog);
byId("avatarUploadBtn")?.addEventListener("click", () => byId("avatarMediaInput")?.click());
byId("avatarDialogUploadBtn")?.addEventListener("click", () => byId("avatarMediaInput")?.click());
byId("avatarDialogPreviewBtn")?.addEventListener("click", () => {
  byId("avatarPickerDialog")?.close();
  if (avatarStyle === "off") return;
  clearTimeout(avatarPreviewTimer);
  setProfessorAvatar("speaking");
  avatarPreviewTimer = setTimeout(() => {
    if (!state.speech && player.paused) setProfessorAvatar("hidden");
  }, 5200);
});
document.querySelectorAll("[data-avatar-choice]").forEach(card => {
  card.addEventListener("click", () => {
    const choice = card.dataset.avatarChoice;
    if (choice === "custom" && !avatarMediaUrl) {
      byId("avatarMediaInput")?.click();
      return;
    }
    // An explicit voice answer in the student profile wins over the Atlas -> Rémy rule.
    if (localStorage.getItem(preference("professorVoiceExplicit")) !== "yes") matchVoiceToProfessor(avatarChoiceGender(choice));
    applyAvatarStyle(choice);
    const badge = byId("avatarStateBadge");
    if (badge && byId("professorAvatarDock")?.classList.contains("is-speaking")) {
      badge.textContent = avatarSpeakingLabel();
    }
  });
});
byId("avatarMediaInput")?.addEventListener("change", () => {
  const file = byId("avatarMediaInput")?.files?.[0];
  if (!file) return;
  if (avatarMediaUrl) URL.revokeObjectURL(avatarMediaUrl);
  avatarMediaUrl = URL.createObjectURL(file);
  avatarCustomType = /^video\//i.test(file.type) ? "video" : "image";
  avatarCustomName = file.name.replace(/\.[^.]+$/, "").slice(0, 14);
  const hint = byId("customAvatarHint");
  if (hint) hint.textContent = file.name.slice(0, 26);
  applyAvatarStyle("custom");
  if (byId("professorAvatarDock")?.classList.contains("is-speaking")) {
    const vid = byId("profAvatarVideo");
    if (avatarStyle === "custom" && avatarCustomType === "video" && vid) void vid.play().catch(() => {});
  }
});

player.addEventListener("timeupdate", updateKaraokeProgress);
player.addEventListener("seeked", updateKaraokeProgress);
player.addEventListener("playing", () => {
  updateKaraokeProgress();
  startKaraokeLoop();
  setProfessorAvatar("speaking");
});
player.addEventListener("pause", () => {
  stopKaraokeLoop();
  if (player.getAttribute("src") && !player.ended && state.speech) {
    setProfessorAvatar("paused");
  }
});
player.addEventListener("ended", () => {
  stopKaraokeLoop();
  if (karaokeState.words.length) {
    karaokeState.words.forEach(el => {
      el.classList.add("is-word-spoken");
      el.classList.remove("is-word-current");
    });
  }
  document.querySelectorAll(".prof-mouth").forEach(m => { m.style.transform = "scaleY(0.32)"; });
});
byId("avatarPlayPauseBtn")?.addEventListener("click", () => {
  if (!player.getAttribute("src")) return;
  if (player.paused) void player.play().catch(() => {});
  else player.pause();
});
byId("avatarStopBtn")?.addEventListener("click", () => {
  ++activeLessonSeq;
  ++passageExplainSeq;
  activeLessonRunning = false;
  activeLessonContext = null;
  if (avatarMicState?.recorder && avatarMicState.recorder.state === "recording") {
    avatarMicState.cancelled = true;
    avatarMicState.recorder.stop();
  }
  stopConversationLesson();
  stopSpeaking();
  closeFullscreenVisual({stopAudio: false});
});
byId("toggleTeachingBanner")?.addEventListener("click", () => {
  const banner = byId("readerTeachingBanner");
  const btn = byId("toggleTeachingBanner");
  if (!banner || !btn) return;
  const compact = banner.classList.toggle("is-compact");
  btn.setAttribute("aria-expanded", String(!compact));
  btn.textContent = compact ? t("Agrandir", "Expand") : t("Réduire", "Compact");
});
function stopSpeaking() {
  stopKaraokeLoop();
  byId("activeVoicePill")?.classList.remove("is-speaking");
  state.speech?.abort();
  state.speech = null;
  player.pause();
  player.removeAttribute("src");
  player.hidden = true;
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  audioUrl = undefined;
  if (byId("readerStopAudio")) byId("readerStopAudio").hidden = true;
  readerHighlightState.speaking = false;
  readerHighlightState.timing = null;
  karaokeState.words.forEach(el => el.classList.remove("is-word-current"));
  setProfessorAvatar("hidden");
}

function selectedVoice(language) {
  return localStorage.getItem(preference("voice:" + language)) || "";
}

function playTutorReply(entry) {
  if (!entry?.text) return;
  const audioStatus = byId("tutorAudioStatus");
  audioStatus.textContent = t("Préparation de la voix…", "Preparing audio…");
  return play({...entry, mount: byId("tutorAudio"), audioStatus}, (clipText, clipIdx, totalClips, allClips, timing) => {
    if (clipText) {
      highlightReaderSection(clipText, selectedPage(), {
        caption: clipText, speaking: true, clips: allClips, activeClip: clipIdx, timing
      });
    }
  }).finally(() => {
    if (audioStatus.textContent === t("Préparation de la voix…", "Preparing audio…")) audioStatus.textContent = "";
    if (byId("readerStopAudio")) byId("readerStopAudio").hidden = true;
    readerHighlightState.speaking = false;
  });
}

function spokenText(text) {
  return text
    .replace(/^\s{0,3}#{1,6}[ \t]+/gm, "")
    .replace(/^([ \t]*)\*[ \t]+/gm, "$1")
    .replace(/\*{1,3}([^*\n]+?)\*{1,3}/g, "$1")
    // With the space before it: "central [Page 2]." left a lone "." counted as a spoken word.
    .replace(/\s*\[\s*(?:page|p\.)\s*\d+(?:\s*[-–,]\s*\d+)*\s*\]/gi, "")
    .replace(/\s*\[\s*web\s*:[^\]]+\]/gi, "")
    .replace(/`/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}
function speechClips(text, language, maxChunkChars = 160) {
  const clips = [];
  let current = "";
  const sentences = new Intl.Segmenter(language, {granularity: "sentence"}).segment(text);
  const minFlush = maxChunkChars > 220 ? Math.round(maxChunkChars * 0.55) : 28;
  for (const {segment} of sentences) {
    const sentence = segment.trim();
    if (!sentence) continue;
    // Short sentence-group clips re-anchor timing cleanly to 0.00s and start speaking in ~1-2 s
    // while the next clip pre-fetches in parallel without audible gaps.
    if (current && (current.length >= minFlush || current.length + sentence.length + 1 > maxChunkChars)) {
      clips.push(current);
      current = "";
    }
    if (sentence.length > 3800) {
      const parts = sentence.match(/.{1,3800}(?:\s|$)|.{1,3800}/gs);
      clips.push(...parts.map(part => part.trim()).filter(Boolean));
    } else {
      current = current ? current + " " + sentence : sentence;
    }
  }
  if (current) clips.push(current);
  return clips;
}
function shortSpeechClips(text, language, maxChunkChars = 110) {
  // Round 8 Loop 1: a long sentence must not delay the first sound. One sentence
  // is cut at clause boundaries into short clips (<= ~110 chars) that are
  // synthesized and played in order, so the first clip starts in ~1 s while the
  // next one is already being prepared.
  const base = speechClips(text, language, Math.max(maxChunkChars, 160));
  const clips = [];
  for (const clip of base) {
    if (clip.length <= maxChunkChars) {
      clips.push(clip);
      continue;
    }
    const clauses = clip.split(/(?<=[,;:])\s+|(?<=\.)\s+(?=[A-ZÀ-Ý])/).filter(part => part && part.trim());
    let current = "";
    const flush = () => { if (current.trim()) clips.push(current.trim()); current = ""; };
    for (const clause of clauses) {
      if (current && current.length + clause.length + 1 > maxChunkChars) flush();
      current = current ? current + " " + clause : clause;
      while (current.length > maxChunkChars) {
        const words = current.split(/\s+/);
        let piece = "";
        let index = 0;
        for (; index < words.length; index += 1) {
          const candidate = piece ? piece + " " + words[index] : words[index];
          if (piece && candidate.length > maxChunkChars) break;
          piece = candidate;
        }
        if (piece.trim()) clips.push(piece.trim());
        current = words.slice(index).join(" ");
      }
    }
    flush();
  }
  return clips.filter(Boolean);
}
async function play(entry, onClip = null) {
  const hasSegments = Array.isArray(entry?.segments) && entry.segments.length > 0;
  if (!hasSegments && !entry?.text) return;
  const text = hasSegments
    ? entry.segments.map(s => spokenText(s.text || "")).filter(Boolean).join(" ")
    : spokenText(entry.text);
  if (!text) return;
  stopSpeaking();
  const controller = new AbortController();
  state.speech = controller;
  const {engine, sendRemote, remoteVoice, localOnly} = readingOptions();
  const maxClipChars = (engine === "local" || entry.oneSentenceClips) ? 160 : 480;
  const clips = [];
  const clipMetas = [];
  if (hasSegments) {
    for (const seg of entry.segments) {
      const segText = spokenText(seg?.text || "");
      if (!segText) continue;
      const segClips = speechClips(segText, entry.language, maxClipChars);
      const segmentLength = segClips.reduce((length, clip) => length + clip.length, 0);
      let segmentOffset = 0;
      for (const c of segClips) {
        clips.push(c);
        clipMetas.push({zoneIdx: seg.zoneIdx, phase: seg.phase, segmentOffset, segmentLength});
        segmentOffset += c.length;
      }
    }
  } else {
    clips.push(...speechClips(text, entry.language, maxClipChars));
  }
  if (!clips.length) return;
  const allClips = [...clips];
  let clipIndex = 0;
  const voice = entry.voice || (remoteVoice !== undefined ? remoteVoice : selectedVoice(entry.language));
  const rate = entry.rate ?? (entry.continuous ? 1 : 0.9);
  const fetchClip = text => fetchSpeechBlob({text, language: entry.language, voice, rate, engine,
    sendRemote, localOnly, signal: controller.signal}).then(
      ({blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason}) =>
        ({blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason, text}),
      error => ({error})
    );
  const startedAudioBar = !entry.quiet && !processingBar.isActive();
  if (startedAudioBar) processingBar.start(t("🎙️ Préparation de la voix du professeur…", "🎙️ Preparing professor voice…"), "audio", 4);
  else if (!entry.quiet) processingBar.stage(t("🎙️ Génération de la voix du professeur…", "🎙️ Generating professor voice…"), 74, "audio", 4);
  let pending = fetchClip(clips.shift());
  try {
    while (!controller.signal.aborted && pending) {
      const {blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason, error, text: clipText} = await pending;
      if (error) {
        if (startedAudioBar) processingBar.stop();
        throw error;
      }
      if (controller.signal.aborted) break;
      const currentIndex = clipIndex++;
      const currentMeta = clipMetas[currentIndex] || null;
      if (currentIndex === 0 && !entry.quiet) {
        processingBar.done(t("🎙️ Lecture prête", "🎙️ Audio ready"));
      }
      if ((currentIndex === 0 && !entry.quiet) || fallback) {
        showVoiceNotification({
          engine: speechEngine || engine,
          voice: speechVoice || voice,
          fallback,
          fallbackReason,
          requestedEngine: engine,
          speaking: true,
          forceToast: currentIndex === 0 || fallback,
        });
      }
      pending = clips.length ? fetchClip(clips.shift()) : null;
      const timing = wordTimes?.length
        ? {wordTimes, exact: Boolean(wordTimesExact), duration: wordTimes[wordTimes.length - 1]?.end || 0}
        : await analyzeSpeechTiming(blob, clipText);
      if (controller.signal.aborted) break;
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      audioUrl = URL.createObjectURL(blob);
      (entry.mount || audioHome).append(player);
      player.src = audioUrl;
      player.playbackRate = engine === "local" && voice === "Pocket TTS Estelle" ? 0.85 : 1;
      player.hidden = false;
      const keepPlaying = new Promise(resolve => {
        player.addEventListener("ended", resolve, {once: true, signal: controller.signal});
        controller.signal.addEventListener("abort", resolve, {once: true});
      });
      try {
        if (entry.audioStatus) entry.audioStatus.textContent = "";
        if (entry.boardNarration) {
          player.addEventListener("playing", () => {
            onClip?.(clipText, currentIndex, allClips.length, allClips, timing, currentMeta);
          }, {once: true, signal: controller.signal});
        } else {
          onClip?.(clipText, currentIndex, allClips.length, allClips, timing, currentMeta);
        }
        await player.play();
        clientLog("AUDIO_PLAY", `clip=${currentIndex} engine=${speechEngine || engine} chars=${String(clipText || "").length}`);
        updateKaraokeProgress();
        startKaraokeLoop();
      } catch (error) {
        clientLog("AUDIO_BLOCKED", `${error?.name || "Error"} ${String(error?.message || "").slice(0, 120)}`, "warn");
        if (!entry.mount || error.name !== "NotAllowedError") throw error;
        entry.audioStatus.textContent = t("Audio prêt. Cliquez sur Lecture dans le lecteur.",
          "Audio ready. Press Play in the player.");
        player.addEventListener("playing", () => {
          entry.audioStatus.textContent = "";
          if (!entry.boardNarration) onClip?.(clipText, currentIndex, allClips.length, allClips, timing, currentMeta);
          updateKaraokeProgress();
          startKaraokeLoop();
        }, {once: true, signal: controller.signal});
      }
      await keepPlaying;
    }
    return !controller.signal.aborted;
  } catch (error) {
    if (!controller.signal.aborted) {
      if (entry.audioStatus) entry.audioStatus.textContent = error.message;
      else notice(error.message);
    }
  } finally {
    if (state.speech === controller) stopSpeaking();
  }
}

let recording;
let micPending = false;
async function dictate(control, done) {
  if (recording) {
    if (recording.control === control && recording.recorder.state === "recording") recording.recorder.stop();
    return;
  }
  if (state.busy || micPending) return;
  micPending = true;
  let stream;
  try {
    stopSpeaking();
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    const label = control.textContent;
    const origin = selection() + "/" + state.doc;
    recorder.addEventListener("dataavailable", event => { if (event.data.size) chunks.push(event.data); });
    recorder.addEventListener("stop", () => {
      clearTimeout(timer);
      stream.getTracks().forEach(track => track.stop());
      recording = null;
      control.textContent = label;
      if (origin !== selection() + "/" + state.doc) return;
      run(async () => {
        const blob = new Blob(chunks, {type: recorder.mimeType});
        const extension = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
        const data = new FormData();
        data.append("file", blob, "recording." + extension);
        data.append("language", byId("language").value);
        if (state.doc) data.append("document_id", state.doc);
        const {text} = await api("/transcribe", {data});
        if (!text) throw Error(t("Aucune parole reconnue.", "No speech detected."));
        await done(text);
      });
    }, {once: true});
    recorder.start();
    const timer = setTimeout(() => { if (recorder.state === "recording") recorder.stop(); }, 60000);
    recording = {recorder, control};
    control.textContent = t("Terminer l’enregistrement", "Finish recording");
  } catch (error) {
    stream?.getTracks().forEach(track => track.stop());
    notice(t("Microphone inaccessible.", "Microphone unavailable.") + " " + error.message);
  } finally {
    micPending = false;
  }
}

let voiceSession = null;
let courseVoiceSessionId = "";
function courseVoiceSession() {
  if (!courseVoiceSessionId) courseVoiceSessionId = "course-" + newTutorRequestId();
  return courseVoiceSessionId;
}
const voiceButton = byId("voiceConversation");
const voiceState = byId("voiceState");
const voiceLabel = byId("voiceLabel");
const voicePreparation = byId("voicePreparation");
const voiceInterrupt = byId("voiceInterrupt");
voiceInterrupt.addEventListener("click", () => {
  stopConversationLesson();
  stopSpeaking();
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && voiceSession && !voiceInterrupt.hidden) {
    stopConversationLesson();
    stopSpeaking();
  }
});

let conversationLesson;
const followLessonButton = byId("followConversationLesson");

function selectedPage() {
  return preview ? Math.min(preview.pages, Math.max(1, Number(byId("pageNumber").value) || 1)) : 1;
}

function asksToExplainCourse(question) {
  const words = question.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return /\b(?:explique(?:[- ]moi)?|presente(?:[- ]moi)?|commence(?:[- ]moi)?|continue(?:[- ]moi)?|poursuis|fais(?:[- ]moi)?) (?:le|ce|mon) cours\b|\b(?:explain|teach|start|continue|walk me through) (?:me )?(?:the|this|my) (?:course|lesson)\b/.test(words);
}

function isContinueReply(text) {
  const words = text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  return /^(?:non|non merci|pas de question\w*|aucune question|continue\w*|poursui\w*|suivant\w*|vas[- ]y|ok|d['’]accord|oui|go|next|no|no questions?|keep going)[\s.!?,]*$/.test(words);
}

// Owner video 12 (22 Dec): « OK, on peut continuer, on continue le cours, j'ai pas de
// questions » was sent to the professor as an answer and the lesson stayed blocked. A spoken
// request to move on (without a question in it) moves the course on instead.
function wantsToMoveOn(text) {
  const words = String(text || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  if (!words || words.includes("?") || words.split(/\s+/).length > 22) return false;
  if (/\b(?:pourquoi|comment|qu['’]est|c['’]est quoi|explique|why|how|what is|explain)\b/.test(words)) return false;
  return /\b(?:on (?:peut )?continu\w*|continu(?:e|ons|ez|er)\b|passons|passe(?:z)? (?:a la suite|au (?:chapitre|cours) suivant)|chapitre suivant|(?:on )?passe a la suite|(?:j['’]?ai |je n['’]ai )?(?:pas|aucune?) (?:de )?questions?|no (?:more )?questions?|let['’]?s (?:continue|move on|go on)|keep going|move on|next chapter|go on)\b/.test(words);
}

// Owner (23 Dec, 04:08 UTC): "on continue le cours, j'ai pas de questions" means: go on to
// the next chapter and keep explaining (the chapter quiz stays available in the course).
function wantsQuiz(text) {
  // "je veux faire le quiz", "teste-moi", "quiz please"; not a question about a quiz answer.
  const words = String(text || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  if (/\b(?:reponse|answer|mal repondu|wrong|trompe|faux)\b/.test(words)) return false;
  return /\b(?:quiz+|questionnaire|teste[- ]?moi|interroge[- ]?moi|test me|quiz me)\b/.test(words) && words.split(/\s+/).length <= 10;
}

async function continueToNextChapter(nextButton) {
  if (guidedLesson) {
    chapterQuestions?.abort();
    stopSpeaking();
    guidedLesson.quiz = null;
    await nextChapter();
    return;
  }
  nextButton?.click();
}

function isStopCourseReply(text) {
  const words = text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  return /\b(?:stop|arrete\w*|pause|attends?|termine\w*)\b/.test(words);
}

function stopConversationLesson() {
  if (!conversationLesson) return;
  conversationLesson.abort();
  stopSpeaking();
}

async function followConversationLesson(question, parentSignal, mic = null) {
  if (conversationLesson) return;
  if (!preview || !state.doc) {
    notice(t("Sélectionnez un support.", "Select a source."));
    return;
  }
  const controller = new AbortController();
  const abort = () => stopConversationLesson();
  parentSignal?.addEventListener("abort", abort, {once: true});
  conversationLesson = controller;
  followLessonButton.textContent = t("Arrêter le suivi", "Stop following");
  voiceInterrupt.hidden = !parentSignal;
  const stop = preview.pages;
  try {
    window.enterCourseFocusMode?.();
    const first = selectedPage();
    for (let page = first; page <= stop && !controller.signal.aborted; page++) {
      clearReaderHighlight();
      await displayPage(page);
      scrollReaderToTop();
      if (controller.signal.aborted) break;
      const progress = t("Page ", "Page ") + page + " / " + stop;
      voiceState.textContent = progress;
      let playback;
      let pageVisual = null;
      let pageVisualIsIllus = false;
      let pageReplyLang = byId("language")?.value || "fr";
      await sendTutor("question", (page === first && question ? question + " " : "") + t(
        "Explique uniquement la page " + page + " en mots simples, comme à l’oral, en deux à trois phrases fluides. Commence directement par l’idée principale.",
        "Explain only page " + page + " in plain spoken language, in two to three smooth sentences. Start directly with the main point."
      ), [page], false, true, false, controller.signal, true, reply => {
        voiceState.textContent = progress;
        if (reply.visual) {
          pageVisual = reply.visual;
          pageVisualIsIllus = Boolean(reply.illustration || reply.visual.kind !== "bars");
          pageReplyLang = reply.language || pageReplyLang;
          showReaderVisual(reply.visual, pageVisualIsIllus);
        }
        highlightReaderSection(reply.answer, page, {caption: spokenText(reply.answer), speaking: false});
        playback = play({text: reply.answer, language: reply.language, continuous: false,
          mount: byId("voicePlayer"), audioStatus: voiceState}, (clipText, clipIdx, totalClips, allClips, timing) => {
            voiceState.textContent = progress;
            if (clipText) {
              highlightReaderSection(clipText, page, {
                caption: clipText, speaking: true, clips: allClips, activeClip: clipIdx, timing
              });
            }
          });
      });
      if (!await playback) break;
      if (pageVisual && !controller.signal.aborted) {
        await presentFullscreenVisual(pageVisual, {
          isIllustration: pageVisualIsIllus,
          language: pageReplyLang,
          autoExplain: true,
        });
        if (controller.signal.aborted) break;
      }
      // When live mic is active, briefly listen (2.2 s) for a question; silence or "non/continue" auto-advances!
      if (mic && !controller.signal.aborted && page < stop) {
        mic.stream.getAudioTracks().forEach(track => { track.enabled = true; });
        voiceState.textContent = t(
          progress + " · Une question ? (Sinon le cours continue automatiquement…)",
          progress + " · Any question? (Otherwise the lesson continues automatically…)"
        );
        const clip = await listenForTurn(mic.stream, mic.analyser, controller.signal, 2200);
        mic.stream.getAudioTracks().forEach(track => { track.enabled = false; });
        if (controller.signal.aborted) break;
        if (clip) {
          const fd = new FormData();
          const ext = clip.type.includes("ogg") ? "ogg" : clip.type.includes("mp4") ? "m4a" : "webm";
          fd.append("file", clip, "checkin." + ext);
          fd.append("language", byId("language").value);
          if (state.doc) fd.append("document_id", state.doc);
          const {text: heard} = await api("/transcribe", {data: fd, signal: controller.signal});
          if (controller.signal.aborted) break;
          if (heard?.trim()) {
            if (isStopCourseReply(heard)) {
              voiceState.textContent = t("Cours mis en pause.", "Lesson paused.");
              break;
            }
            if (!isContinueReply(heard)) {
              voiceState.textContent = t("Tu as dit : ", "You said: ") + heard;
              let qPlay;
              await sendTutorStream(heard, [page], controller.signal, streamer => { qPlay = streamer.done; });
              if (qPlay) await qPlay;
              if (controller.signal.aborted) break;
            }
          }
        }
      }
    }
  } catch (error) {
    if (!controller.signal.aborted) throw error;
  } finally {
    parentSignal?.removeEventListener("abort", abort);
    conversationLesson = undefined;
    voiceInterrupt.hidden = true;
    followLessonButton.textContent = t("Expliquer le cours page par page", "Explain the course page by page");
  }
}

followLessonButton.addEventListener("click", () => {
  if (conversationLesson) {
    stopConversationLesson();
    return;
  }
  if (state.busy) return;
  endVoiceConversation();
  void run(() => followConversationLesson());
});

bind("voiceQuestionForm", async () => {
  const input = byId("voiceQuestion");
  const question = input.value.trim();
  if (!question) return;
  endVoiceConversation();
  if (asksToExplainCourse(question)) await followConversationLesson(question);
  else if (preview && window.ProfesseurBoard) {
    await sendTutor("question", lessonWithBoardPrompt(question), [selectedPage()], false, true, false, undefined, true, reply => {
      window.ProfesseurBoard.narrateLesson({
        title: t("Réponse du professeur", "Professor’s answer"),
        answer: reply.answer, visual: reply.visual, language: reply.language,
      });
    }, undefined, true);
  } else await sendTutor("question", question, [], false, true, false, undefined, true);
  input.value = "";
}, "submit");

const voiceEngine = byId("voiceEngine");
const liveConsent = byId("liveConsent");
voiceEngine.addEventListener("change", () => {
  liveConsent.checked = false;
  byId("liveConsentRow").hidden = voiceEngine.value !== "gemini";
});

async function playGeminiTurn(data, audioContext, sessionSignal) {
  const turn = new AbortController();
  const abort = () => turn.abort();
  sessionSignal.addEventListener("abort", abort, {once: true});
  voiceInterrupt.addEventListener("click", abort);
  voiceInterrupt.hidden = false;
  const gain = audioContext.createGain();
  gain.connect(audioContext.destination);
  let next = audioContext.currentTime;
  let reader;
  try {
    const response = await fetch("/study/tutor/live", {
      method: "POST", body: data, signal: turn.signal,
      headers: {"X-Study-Profile": selection()}
    });
    if (!response.ok) {
      const error = await response.json();
      throw Error(error.detail || "Gemini Live");
    }
    reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let pending = "";
    let question = "";
    let complete = false;
    while (!turn.signal.aborted) {
      const {value, done} = await reader.read();
      if (done) break;
      const lines = (pending + value).split("\n");
      pending = lines.pop();
      for (const line of lines) {
        const message = JSON.parse(line);
        if (message.type === "error") throw Error(message.value);
        if (message.type === "complete") {
          complete = true;
          if (message.value) state.session = message.value;
        }
        if (message.type === "question") {
          question += message.value;
          if (asksToExplainCourse(question)) {
            turn.abort();
            return question;
          }
          voiceState.textContent = t("Tu as dit : ", "You said: ") + question;
        }
        if (message.type === "audio" && !turn.signal.aborted) {
          const pcm = atob(message.value);
          const buffer = audioContext.createBuffer(1, pcm.length / 2, 24000);
          const target = buffer.getChannelData(0);
          for (let i = 0; i < target.length; i++) {
            const unsigned = pcm.charCodeAt(i * 2) | (pcm.charCodeAt(i * 2 + 1) << 8);
            target[i] = (unsigned >= 32768 ? unsigned - 65536 : unsigned) / 32768;
          }
          const source = audioContext.createBufferSource();
          source.buffer = buffer;
          source.connect(gain);
          next = Math.max(next, audioContext.currentTime + 0.04);
          source.start(next);
          next += buffer.duration;
          voiceState.textContent = t("Gemini Live répond…", "Gemini Live is replying…");
          showVoiceNotification({engine: "gemini", voice: "Gemini Live", speaking: true});
        }
      }
    }
    if (!complete && !turn.signal.aborted) throw Error(t("Réponse Gemini Live incomplète.", "Incomplete Gemini Live response."));
    if (complete) await loadDashboard();
    if (!turn.signal.aborted && next > audioContext.currentTime) {
      await new Promise(resolve => {
        const timer = setTimeout(resolve, (next - audioContext.currentTime) * 1000);
        turn.signal.addEventListener("abort", () => { clearTimeout(timer); resolve(); }, {once: true});
      });
    }
  } catch (error) {
    if (!turn.signal.aborted) throw error;
  } finally {
    gain.disconnect();
    if (reader) void reader.cancel().catch(() => {});
    sessionSignal.removeEventListener("abort", abort);
    voiceInterrupt.removeEventListener("click", abort);
    voiceInterrupt.hidden = true;
  }
}

function endVoiceConversation() {
  if (!voiceSession) return;
  voiceSession.abort();
  voiceSession = null;
  stopSpeaking();
  voicePreparation.value = 0;
  voiceEngine.disabled = false;
  liveConsent.disabled = false;
  liveConsent.checked = false;
  voiceInterrupt.hidden = true;
  voiceState.textContent = t("Conversation terminée.", "Conversation ended.");
  voiceButton.setAttribute("aria-pressed", "false");
  voiceLabel.textContent = t("Démarrer la conversation", "Start conversation");
  byId("mic").disabled = false;
}

function listenForTurn(stream, analyser, signal, idleLimitMs = 12000) {
  return new Promise(resolve => {
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    const samples = new Float32Array(analyser.fftSize);
    const started = performance.now();
    let lastSpeech = started;
    let speechFrames = 0;
    let heard = false;
    const stop = () => {
      if (recorder.state === "recording") recorder.stop();
    };
    const timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const energy = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
      const now = performance.now();
      if (energy >= 0.012) {
        speechFrames++;
        if (speechFrames >= 3) heard = true;
        lastSpeech = now;
      } else if (!heard) {
        speechFrames = 0;
      }
      if ((heard && now - lastSpeech >= 600) || now - started >= (heard ? 30000 : idleLimitMs)) stop();
    }, 50);
    recorder.addEventListener("dataavailable", event => { if (event.data.size) chunks.push(event.data); });
    recorder.addEventListener("stop", () => {
      clearInterval(timer);
      signal.removeEventListener("abort", stop);
      resolve(!signal.aborted && heard ? new Blob(chunks, {type: recorder.mimeType}) : null);
    }, {once: true});
    signal.addEventListener("abort", stop, {once: true});
    recorder.start();
  });
}

function showCitedPage(text, sources) {
  if (!preview || !sources.length) return;
  const reference = [...text.matchAll(/\[(?:page|p\.)\s*(\d+)\]/gi)]
    .map(match => Number(match[1])).find(page => sources.includes(page));
  const page = reference || sources[0];
  if (page <= preview.pages && (byId("reader").hidden || Number(byId("pageNumber").value) !== page)) {
    readerLayout(true);
    void displayPage(page);
  }
}

function newTutorRequestId() {
  try { if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID(); } catch {}
  return "req-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}

let activeTutorRequest = null;
let tutorUiEpoch = 0;
function nextTutorEpoch() { tutorUiEpoch += 1; return tutorUiEpoch; }

function reportTutorPlayback(requestId, event, {clipIndex = 0, totalClips = 0, elapsedMs = null, session = null} = {}) {
  const sid = session || state.session;
  if (!requestId || !state.doc || !sid) return;
  try {
    const headers = {"Content-Type": "application/json", "X-Study-Profile": selection()};
    const body = JSON.stringify({
      document_id: state.doc, session: sid, request_id: requestId, event,
      clip_index: Number(clipIndex) || 0, total_clips: Number(totalClips) || 0,
      elapsed_ms: Number.isFinite(elapsedMs) ? Math.max(0, Math.round(elapsedMs)) : null,
    });
    void fetch("/study/tutor/playback", {method: "POST", headers, body, keepalive: true}).catch(() => {});
  } catch {}
}

function cancelTutorRequestOnServer(requestId) {
  if (!requestId) return;
  try {
    const headers = {"Content-Type": "application/json", "X-Study-Profile": selection()};
    void fetch("/study/tutor/cancel", {method: "POST", headers, body: JSON.stringify({request_id: requestId}), keepalive: true}).catch(() => {});
  } catch {}
}

function supersedeTutorRequest(previous, reason = "cancelled") {
  if (!previous || previous.superseded) return;
  previous.superseded = true;
  try { previous.streamer?.abort(reason); } catch {}
  try { previous.controller?.abort(); } catch {}
  try { previous.reader?.cancel?.(); } catch {}
  try { window.ProfesseurBoard?.handleSpeechStop?.(); } catch {}
  if (previous.liveBlock && !previous.completed) previous.liveBlock.remove();
  if (!previous.completed) cancelTutorRequestOnServer(previous.requestId);
}

function createVoiceStreamPlayer(language, mount, audioStatus, onClip, playback = {}) {
  stopSpeaking();
  const controller = new AbortController();
  state.speech = controller;
  const {engine, sendRemote, remoteVoice, localOnly} = readingOptions();
  const voice = remoteVoice !== undefined ? remoteVoice : selectedVoice(language);
  const queue = [];
  const allClips = [];
  let clipIndex = 0;
  let finished = false;
  let wake = null;
  let started = false;
  let playbackStarted = false;
  let playingClip = false;
  let completedReported = false;
  let queuedReported = false;
  let interruptedReported = false;
  let abortReason = "";
  const startedAt = performance.now();
  const isCurrent = () => !playback.isCurrent || playback.isCurrent();
  const report = (event, extra = {}) => {
    if (typeof playback.report !== "function") return;
    if (!isCurrent() && !["playback_interrupted", "playback_cancelled"].includes(event)) return;
    try {
      playback.report(event, {clipIndex, totalClips: allClips.length,
        elapsedMs: Math.round(performance.now() - startedAt), ...extra});
    } catch {}
  };
  const reportAbort = () => {
    if (interruptedReported || completedReported) return;
    interruptedReported = true;
    const cancelled = !playbackStarted || abortReason === "cancelled" || abortReason === "superseded";
    report(cancelled ? "playback_cancelled" : "playback_interrupted");
  };
  controller.signal.addEventListener("abort", reportAbort, {once: true});
  const notify = () => { if (wake) { const fn = wake; wake = null; fn(); } };
  const reportStarted = () => {
    if (playbackStarted) return;
    playbackStarted = true;
    report("playback_started");
  };
  const maybeComplete = () => {
    if (completedReported || controller.signal.aborted || !finished || queue.length || playingClip || !playbackStarted) return;
    completedReported = true;
    report("playback_completed");
  };

  function push(rawText) {
    if (controller.signal.aborted || !isCurrent()) return;
    const text = spokenText(rawText);
    if (!text) return;
    started = true;
    if (!queuedReported) { queuedReported = true; report("queued"); }
    // Short clause clips: the first clip is synthesized while the rest of the
    // sentence is still being prepared, so audible speech starts immediately.
    for (const clip of shortSpeechClips(text, language, 110)) {
      allClips.push(clip);
      const promise = fetchSpeechBlob({
        text: clip, language, voice, rate: 0.9, engine, sendRemote, localOnly, signal: controller.signal
      }).then(
        ({blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason}) =>
          ({blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason, text: clip}),
        error => ({error})
      );
      queue.push(promise);
    }
    notify();
  }

  function finish() {
    finished = true;
    maybeComplete();
    notify();
  }

  function abort(reason = "cancelled") {
    if (controller.signal.aborted) return;
    abortReason = reason;
    controller.abort();
  }

  const done = (async () => {
    try {
      while (!controller.signal.aborted) {
        if (!queue.length) {
          if (finished) break;
          await new Promise(resolve => {
            wake = resolve;
            controller.signal.addEventListener("abort", resolve, {once: true});
          });
          continue;
        }
        const {blob, wordTimes, wordTimesExact, speechEngine, speechVoice, fallback, fallbackReason, error, text: clipText} = await queue.shift();
        if (error) { if (!controller.signal.aborted && isCurrent()) throw error; break; }
        if (controller.signal.aborted || !isCurrent()) break;
        const currentIndex = clipIndex++;
        if (currentIndex === 0 || fallback) {
          showVoiceNotification({
            engine: speechEngine || engine,
            voice: speechVoice || voice,
            fallback,
            fallbackReason,
            requestedEngine: engine,
            speaking: true,
            forceToast: currentIndex === 0 || fallback,
          });
        }
        const timing = wordTimes?.length
          ? {wordTimes, exact: Boolean(wordTimesExact), duration: wordTimes[wordTimes.length - 1]?.end || 0}
          : await analyzeSpeechTiming(blob, clipText);
        if (controller.signal.aborted || !isCurrent()) break;
        if (audioUrl) URL.revokeObjectURL(audioUrl);
        audioUrl = URL.createObjectURL(blob);
        (mount || audioHome).append(player);
        player.src = audioUrl;
        player.playbackRate = engine === "local" && voice === "Pocket TTS Estelle" ? 0.85 : 1;
        player.hidden = false;
        const keepPlaying = new Promise(resolve => {
          player.addEventListener("ended", resolve, {once: true, signal: controller.signal});
          controller.signal.addEventListener("abort", resolve, {once: true});
        });
        playingClip = true;
        try {
          if (audioStatus) audioStatus.textContent = "";
          if (isCurrent()) onClip?.(clipText, currentIndex, allClips.length, [...allClips], timing);
          await player.play();
          reportStarted();
          updateKaraokeProgress();
          startKaraokeLoop();
        } catch (error) {
          if (error?.name === "AbortError" || controller.signal.aborted) { playingClip = false; break; }
          if (!mount || error.name !== "NotAllowedError") throw error;
          audioStatus.textContent = t("Audio prêt. Cliquez sur Lecture dans le lecteur.",
            "Audio ready. Press Play in the player.");
          player.addEventListener("playing", () => {
            audioStatus.textContent = "";
            if (!isCurrent()) return;
            reportStarted();
            onClip?.(clipText, currentIndex, allClips.length, [...allClips], timing);
            updateKaraokeProgress();
            startKaraokeLoop();
          }, {once: true, signal: controller.signal});
        }
        await keepPlaying;
        playingClip = false;
        if (controller.signal.aborted || !isCurrent()) break;
        maybeComplete();
      }
      return !controller.signal.aborted && started && isCurrent();
    } catch (error) {
      if (!controller.signal.aborted && isCurrent()) {
        if (audioStatus) audioStatus.textContent = error.message;
        else notice(error.message);
      }
      return false;
    } finally {
      maybeComplete();
      if (state.speech === controller) stopSpeaking();
    }
  })();

  return {push, finish, done, hasAudio: () => started, abort};
}

// Round 10 (owner video test 2026-12-21): board cards showed labels cut inside a word
// ("C'est comme un système de surveillance pou"). A card now names the notion (the subject
// of the first sentence) or shows whole words followed by an ellipsis, never a cut word.
function wordSafeLabel(text, max) {
  const clean = String(text || "").trim();
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max + 1).replace(/\s+\S*$/, "").replace(/[\s,;:.!?'’-]+$/, "");
  return (cut || clean.slice(0, max)) + "…";
}

function progressiveStepLabel(text, order) {
  const clean = spokenText(text).replace(/^[-*#\d.)\s]+/, "");
  const first = (clean.split(/(?<=[.!?])\s+/)[0] || "").replace(/[.!?]+$/, "");
  if (!first) return t("Étape " + (order + 1), "Step " + (order + 1));
  const subject = first.match(/^((?:l['’]|la |le |les |the )?[^,;:]{3,48}?)\s+(?:est|sont|permet|permettent|utilise|se concentre|s['’]exécute|fonctionne|applique|is|are|allows|runs)\b/i);
  if (subject && !/^(?:vous|nous|tu|il|elle|on|ils|elles|cela|ce|c['’]|you|we|it|this)\b/i.test(subject[1])) {
    return wordSafeLabel(subject[1], 48);
  }
  return wordSafeLabel(first, 40);
}

function createProgressiveBoardPlayer({language, title, requestId, documentId = "", chapter = null}) {
  stopSpeaking();
  const controller = new AbortController();
  state.speech = controller;
  const board = window.ProfesseurBoard;
  const {engine, sendRemote, remoteVoice, localOnly} = readingOptions();
  const voice = remoteVoice !== undefined ? remoteVoice : selectedVoice(language);
  const mount = byId("boardAudioMount") || audioHome;
  const audioStatus = byId("boardAudioStatus");
  const queue = [];
  const MAX_QUEUE = 2;
  const seen = new Set();
  const startWall = performance.now();
  let lastOrder = -1;
  let finished = false;
  let wake = null;
  let spaceWaiters = [];
  let started = false;
  let fallbackNotified = false;
  let prefetch = null;
  let segmentIndex = 0;
  // CL-R8-06: interruption checkpoint. While suspended the lesson keeps its stream,
  // queue and prefetched audio; the shared <audio> element is lent to the answer.
  let suspended = false;
  let resumeWake = null;
  let segmentControl = null;
  let current = null;
  const announced = new Set();
  const metrics = {
    requestId, title, language, startedAt: new Date().toISOString(), startedEpochMs: Date.now(),
    startPerfMs: startWall, queueMaxObserved: 0, segments: [], completed: false, aborted: false, error: "",
  };
  const click = window.__R8_LESSON_CLICK__;
  if (click && startWall - click.atPerfMs >= 0 && startWall - click.atPerfMs < 120000) {
    metrics.click_to_player_ms = Math.round(startWall - click.atPerfMs);
    metrics.clickPerfMs = click.atPerfMs;
  }
  window.__R8_PROGRESSIVE__ = metrics;
  const sinceStart = () => performance.now() - startWall;
  // CL-R8-03/04: "audible" = the element's media clock has really advanced (sound is
  // coming out), back-dated by the played duration; "visible" = the board itself shows
  // the segment (board-owned caption) and a frame has been painted after it.
  function watchAudible(signal, onAudible, limitMs = 10000) {
    const begun = sinceStart();
    const tick = () => {
      if (signal.aborted) return;
      if (player.currentTime > 0 && !player.paused) {
        const rate = player.playbackRate || 1;
        onAudible(Math.max(0, Math.round(sinceStart() - (player.currentTime * 1000) / rate)));
        return;
      }
      if (sinceStart() - begun > limitMs) return;
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  function watchBoardVisible(text, signal, onVisible, limitMs = 10000) {
    const begun = sinceStart();
    const expected = String(text || "").trim();
    const tick = () => {
      if (signal.aborted) return;
      if ((byId("boardNarrationCaption")?.textContent || "").trim() === expected) {
        requestAnimationFrame(() => onVisible(Math.round(sinceStart())));
        return;
      }
      if (sinceStart() - begun > limitMs) return;
      requestAnimationFrame(tick);
    };
    tick();
  }
  function finalizeSync(record) {
    if (record.audible_at_ms == null || record.board_visible_at_ms == null) return;
    record.sync_delta_ms = record.board_visible_at_ms - record.audible_at_ms;
    record.sync_abs_ms = Math.abs(record.sync_delta_ms);
    if (record.sync_abs_ms > 500) clientLog("PROGRESSIVE_SYNC", `delta_ms=${record.sync_delta_ms}`, "warn");
  }
  controller.signal.addEventListener("abort", () => {
    if (!metrics.completed) {
      metrics.aborted = true;
      metrics.abortReason = metrics.abortReason || "interrupted";
      metrics.abortedAtMs = Math.round(performance.now() - startWall);
    }
  }, {once: true});
  const isCurrent = () => !controller.signal.aborted;
  const notify = () => { if (wake) { const fn = wake; wake = null; fn(); } };
  const releaseSpace = () => { while (spaceWaiters.length) spaceWaiters.shift()(); };
  const fetchSegment = item => {
    if (metrics.first_audio_request_at_ms == null) {
      metrics.first_audio_request_at_ms = Math.round(performance.now() - startWall);
    }
    // CL-R8-03 (mission §7): each stage is timed on its own event: request sent,
    // audio available, decoded, playback started, media clock advancing, board visible.
    const requestedAt = Math.round(sinceStart());
    return fetchSpeechBlob({
      text: item.text, language, voice, rate: 0.9, engine, sendRemote, localOnly, signal: controller.signal,
      // Owner video 7: a new voice session per chapter gave each chapter's first
      // sentence the short first-clip window, and Vivienne dropped at chapter 2. One
      // voice session per page keeps the lesson voice for the whole course.
      voiceSession: courseVoiceSession(),
    }).then(result => ({...result, item, requestedAt, availableAt: Math.round(sinceStart())}),
            error => ({error, item}));
  };

  async function push(raw) {
    if (!isCurrent()) return false;
    const text = spokenText(raw?.text || "");
    if (!text) return false;
    const key = raw?.segment_id || `${raw?.revision || "rev"}:${Number.isInteger(raw?.order) ? raw.order : raw?.index}:${text}`;
    if (seen.has(key)) return false;
    seen.add(key);
    if (Number.isInteger(raw?.order)) {
      if (raw.order < lastOrder) return false;
      lastOrder = raw.order;
    }
    while (queue.length >= MAX_QUEUE && isCurrent()) {
      await new Promise(resolve => {
        spaceWaiters.push(resolve);
        controller.signal.addEventListener("abort", resolve, {once: true});
      });
    }
    if (!isCurrent()) return false;
    started = true;
    let boardSentences = null;
    if (Array.isArray(raw.board_sentences) && raw.board_sentences.length) {
      const mapped = raw.board_sentences.map(row => ({...row, text: spokenText(row.text)}))
        .filter(row => row.text);
      const rows = mapped.map(row => row.text).join(" ") === text
        ? mapped
        : Array.from(new Intl.Segmenter(language, {granularity: "sentence"}).segment(text),
          row => ({text: row.segment.trim()})).filter(row => row.text);
      let offset = 0;
      boardSentences = rows.map(row => {
        const count = row.text.split(/\s+/).length;
        const entry = {...row, first_word: offset, word_count: count};
        offset += count;
        return entry;
      });
    }
    queue.push({...raw, text, key, board_sentences: boardSentences, receivedAt: raw?.receivedAt || performance.now()});
    metrics.queueMaxObserved = Math.max(metrics.queueMaxObserved, queue.length);
    notify();
    return true;
  }

  // A picture may be finished after its segment was sent: ask again when the segment is
  // spoken. The voice never waits for the answer.
  async function refreshPictures(item) {
    const waiting = (item.board_sentences || []).filter(row => !row.image_url);
    if (!waiting.length || !documentId || !chapter || state.settings?.lesson_images !== true) return;
    try {
      const {images} = await api("/study/illustrations/match", {signal: controller.signal, data: {
        document_id: documentId, start: chapter.start, end: chapter.end, sentences: waiting.map(row => row.text)}});
      waiting.forEach((row, i) => { if (images?.[i]) Object.assign(row, images[i]); });
      if (isCurrent()) board?.refreshSentencePicture?.();
    } catch { /* the verified drawing stays on the board */ }
  }

  function finish() { finished = true; notify(); releaseSpace(); }
  function abort(reason = "cancelled") {
    if (controller.signal.aborted) return;
    metrics.aborted = true;
    metrics.abortReason = reason;
    suspended = false;
    controller.abort();
    releaseSpace();
    notify();
    if (resumeWake) { const fn = resumeWake; resumeWake = null; fn(); }
  }
  function pauseForInterruption() {
    if (controller.signal.aborted || metrics.completed || suspended) return false;
    suspended = true;
    metrics.interruptions = (metrics.interruptions || 0) + 1;
    metrics.suspendedAtMs = Math.round(performance.now() - startWall);
    if (current) {
      current.positionS = Number(player.currentTime) || 0;
      // Round 10 owner test (video 5): a question asked as a sentence was ending replayed
      // the whole sentence after the answer ("Cette méthode permet…" said twice). A
      // sentence already heard to its last ~0.8 s is counted as said.
      const duration = Number(player.duration) || 0;
      current.heard = duration > 0 && current.positionS >= Math.max(duration * 0.9, duration - 0.8);
    }
    // Detach this segment's listeners first so the answer's playback on the shared
    // element can never be taken for the end of the lesson segment.
    segmentControl?.abort();
    segmentControl = null;
    if (state.speech === controller) state.speech = null;
    player.pause();
    stopKaraokeLoop?.();
    return true;
  }
  function resumeFromInterruption() {
    if (controller.signal.aborted || !suspended) return false;
    suspended = false;
    metrics.resumes = (metrics.resumes || 0) + 1;
    metrics.resumedAtMs = Math.round(performance.now() - startWall);
    if (state.speech !== controller) {
      stopSpeaking();
      state.speech = controller;
    }
    if (resumeWake) { const fn = resumeWake; resumeWake = null; fn(); }
    return true;
  }
  function waitForResume() {
    if (!suspended || controller.signal.aborted) return Promise.resolve();
    return new Promise(resolve => { resumeWake = resolve; });
  }

  // The classroom shows this lesson as narrating and its Pause button drives this voice
  // (the board's own narration state only covers board-driven clips).
  let boardNarrating = false;
  function markBoardNarrating() {
    if (boardNarrating) { board?.setExternalNarrationState?.("playing"); return; }
    boardNarrating = true;
    board?.beginExternalNarration?.({
      pause: () => player.pause(),
      resume: () => player.play(),
    });
  }
  function releaseBoardNarration() {
    if (!boardNarrating) return;
    boardNarrating = false;
    board?.endExternalNarration?.();
  }

  async function playSegment(item, blob, {speechEngine, speechVoice, fallback, marks}) {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    audioUrl = URL.createObjectURL(blob);
    mount.append(player);
    let decodedAt = null;
    player.addEventListener("loadeddata", () => { decodedAt = Math.round(sinceStart()); }, {once: true});
    player.src = audioUrl;
    player.playbackRate = engine === "local" && voice === "Pocket TTS Estelle" ? 0.85 : 1;
    player.hidden = false;
    if (audioStatus) audioStatus.textContent = "";
    const segCtl = new AbortController();
    segmentControl = segCtl;
    const ended = new Promise(resolve => {
      player.addEventListener("ended", () => resolve("ended"), {once: true, signal: segCtl.signal});
      segCtl.signal.addEventListener("abort", () => resolve(controller.signal.aborted ? "aborted" : "suspended"), {once: true});
      controller.signal.addEventListener("abort", () => resolve("aborted"), {once: true});
    });
    let boardStep = -1;
    let clock = 0;
    let wordTimes = item.boardWordTimes || marks || null;
    const wordCount = item.text.trim().split(/\s+/).length;
    const updateBoardSentence = () => {
      if (segCtl.signal.aborted || !isCurrent() || suspended) return;
      if (!player.paused && boardStep >= 0) {
        const time = player.currentTime;
        const ratio = player.duration > 0 ? time / player.duration : 0;
        const word = wordTimes?.length === wordCount
          ? Math.max(0, wordTimes.findLastIndex(mark => mark.start <= time))
          : Math.max(0, Math.min(wordCount - 1, Math.floor(ratio * wordCount)));
        board?.setSentencePlayback?.(boardStep, word);
      }
      clock = requestAnimationFrame(updateBoardSentence);
    };
    segCtl.signal.addEventListener("abort", () => cancelAnimationFrame(clock), {once: true});
    const onPlaying = () => {
      if (!isCurrent() || suspended) return;
      markBoardNarrating();
      const actionStart = performance.now();
      const order = Number.isInteger(item.order) ? item.order : segmentIndex;
      if (announced.has(item.key)) {
        // Restore the existing step and its clock after an interruption.
        if (Number.isInteger(item.boardStep)) {
          boardStep = item.boardStep;
          clock = requestAnimationFrame(updateBoardSentence);
          player.addEventListener("ended", () => cancelAnimationFrame(clock), {once: true, signal: segCtl.signal});
        }
        const caption = byId("boardNarrationCaption");
        if (caption) caption.textContent = item.text;
        board?.markProgressivePlan?.(order, "active");
        metrics.resumePlayingAtMs = Math.round(actionStart - startWall);
        watchAudible(segCtl.signal, at => { metrics.resumeAudibleAtMs = at; });
        startKaraokeLoop?.();
        return;
      }
      announced.add(item.key);
      const label = progressiveStepLabel(item.text, order);
      let appended = false;
      try {
        const stepIndex = item.illustration && board?.appendIllustratedStep
          ? board.appendIllustratedStep({text: item.text, illustration: item.illustration, blocks: item.board_blocks, sentences: item.board_sentences, conceptMap: item.concept_map, accent: "#2563eb"})
          : board?.appendNarrationStep?.({text: item.text, label, detail: item.text, accent: "#2563eb"});
        appended = Number.isInteger(stepIndex) && stepIndex >= 0;
        if (appended && item.board_sentences?.length) {
          boardStep = stepIndex;
          item.boardStep = stepIndex;
          void refreshPictures(item);
          if (wordTimes?.length !== wordCount) analyzeSpeechTiming(blob, item.text).then(timing => {
            if (!segCtl.signal.aborted && timing) {
              wordTimes = buildAudioWordTimings(item.text.trim().split(/\s+/), timing);
              item.boardWordTimes = wordTimes;
            }
          });
          clock = requestAnimationFrame(updateBoardSentence);
          player.addEventListener("ended", () => cancelAnimationFrame(clock), {once: true, signal: segCtl.signal});
        }
      } catch (error) {
        clientLog("PROGRESSIVE_BOARD", String(error?.message || error).slice(0, 120), "warn");
      }
      board?.markProgressivePlan?.(order, "active");
      byId("interactiveBoard")?.dispatchEvent(new CustomEvent("board-narration-clip", {
        detail: {text: item.text, step: order, segmentId: item.segment_id || null,
          requestId, order, validated: true},
      }));
      const actionEnd = performance.now();
      const record = {
        segment_id: item.segment_id || null, order, key: item.key, chars: item.text.length,
        validated_at_ms: item.receivedAt != null ? Math.round(item.receivedAt - startWall) : null,
        audio_requested_at_ms: item.timing?.audio_requested_at_ms ?? null,
        audio_available_at_ms: item.timing?.audio_available_at_ms ?? null,
        decoded_at_ms: decodedAt,
        playing_at_ms: Math.round(actionStart - startWall),
        physically_audible: "NOT_TESTED",
        audio_started_at_ms: Math.round(actionStart - startWall),
        board_action_ms: Math.round(actionEnd - actionStart),
        audible_at_ms: null, board_visible_at_ms: null,
        sync_delta_ms: null, sync_abs_ms: null, appended,
        speech_engine: speechEngine || engine, speech_voice: speechVoice || voice,
        fallback: Boolean(fallback),
      };
      current.record = record;
      metrics.segments.push(record);
      if (metrics.first_playing_ms == null) metrics.first_playing_ms = record.playing_at_ms;
      watchAudible(segCtl.signal, at => {
        record.audible_at_ms = at;
        if (metrics.first_audible_ms == null) {
          metrics.first_audible_ms = at;
          if (metrics.clickPerfMs != null) {
            metrics.click_to_first_audible_ms = Math.round(startWall + at - metrics.clickPerfMs);
          }
          if (item.receivedAt != null) {
            metrics.first_validated_to_audible_ms = Math.max(0, Math.round(startWall + at - item.receivedAt));
          }
        }
        finalizeSync(record);
      });
      watchBoardVisible(item.text, segCtl.signal, at => {
        record.board_visible_at_ms = at;
        finalizeSync(record);
      });
      segmentIndex += 1;
      updateKaraokeProgress?.();
      startKaraokeLoop?.();
    };
    player.addEventListener("playing", onPlaying, {once: true, signal: segCtl.signal});
    try {
      await player.play();
      if (current?.record && current.record.play_promise_resolved_ms == null) {
        current.record.play_promise_resolved_ms = Math.round(performance.now() - startWall);
      }
    } catch (error) {
      if (segCtl.signal.aborted) return ended;
      if (error?.name === "AbortError" || controller.signal.aborted) return "aborted";
      if (!mount || error.name !== "NotAllowedError") throw error;
      if (audioStatus) audioStatus.textContent = t("Audio prêt. Cliquez sur Lecture dans le lecteur.",
        "Audio ready. Press Play in the player.");
    }
    const outcome = await ended;
    if (segmentControl === segCtl) segmentControl = null;
    return outcome;
  }

  const done = (async () => {
    try {
      while (isCurrent()) {
        if (!queue.length) {
          if (finished) {
            // Never complete (and never let the quiz start) while the learner is
            // being answered: completion waits for the resumption.
            if (suspended) { await waitForResume(); continue; }
            break;
          }
          await new Promise(resolve => {
            wake = resolve;
            controller.signal.addEventListener("abort", resolve, {once: true});
          });
          continue;
        }
        const item = queue.shift();
        releaseSpace();
        let prep;
        if (prefetch && prefetch.key === item.key) { prep = prefetch.promise; prefetch = null; }
        else prep = fetchSegment(item);
        if (!prefetch && queue[0] && isCurrent()) {
          prefetch = {key: queue[0].key, promise: fetchSegment(queue[0])};
        }
        const result = await prep;
        if (!isCurrent()) break;
        if (result.error) throw result.error;
        const {blob, speechEngine, speechVoice, fallback, fallbackReason, requestedAt, availableAt} = result;
        item.timing = {audio_requested_at_ms: requestedAt ?? null, audio_available_at_ms: availableAt ?? null};
        if (!fallbackNotified || fallback) {
          fallbackNotified = true;
          showVoiceNotification({engine: speechEngine || engine, voice: speechVoice || voice,
            fallback, fallbackReason, requestedEngine: engine, speaking: true, forceToast: true});
        }
        // Play the segment; an interruption suspends it and the same blob is replayed
        // from the start of the segment (sentence) once the learner's answer is over.
        current = {item, blob, positionS: 0};
        let outcome = "suspended";
        while (outcome === "suspended" && isCurrent()) {
          if (suspended) await waitForResume();
          if (!isCurrent()) break;
          if (current?.heard) { outcome = "done"; break; }
          outcome = await playSegment(item, blob, {speechEngine, speechVoice, fallback, marks: result.wordTimes});
        }
        // A check question the learner has actually heard (see lessonPendingHeard).
        if (/\?\s*$/.test(String(item.text || ""))) metrics.askedQuestion = true;
        current = null;
        if (!isCurrent()) break;
        board?.markProgressivePlan?.(Number.isInteger(item.order) ? item.order : -1, "done");
      }
      if (isCurrent() && !controller.signal.aborted) metrics.completed = true;
      return isCurrent() && started && metrics.completed;
    } catch (error) {
      metrics.error = String(error?.message || error).slice(0, 240);
      if (!controller.signal.aborted) {
        clientLog("PROGRESSIVE_AUDIO", metrics.error, "warn");
        if (audioStatus) audioStatus.textContent = error.message;
      }
      return false;
    } finally {
      releaseBoardNarration();
      if (prefetch?.promise) prefetch.promise.catch(() => {});
      if (state.speech === controller) stopSpeaking();
      if (audioStatus) audioStatus.textContent = "";
    }
  })();

  return {
    push, finish, done, abort, signal: controller.signal, metrics,
    pauseForInterruption, resumeFromInterruption,
    get suspended() { return suspended; },
    get streamFinished() { return finished; },
  };
}

async function sendTutorStream(question, pages, signal, onStartPlayer) {
  const requestId = newTutorRequestId();
  const internal = new AbortController();
  const epoch = nextTutorEpoch();
  const token = {requestId, controller: internal, streamer: null, reader: null,
    liveBlock: null, session: null, superseded: false, completed: false, startedAt: performance.now()};
  const previous = activeTutorRequest;
  if (previous) supersedeTutorRequest(previous, "cancelled");
  activeTutorRequest = token;
  const forwardAbort = () => { if (!internal.signal.aborted) internal.abort(); };
  if (signal?.aborted) forwardAbort();
  else signal?.addEventListener("abort", forwardAbort, {once: true});
  const isCurrent = () => !token.superseded && activeTutorRequest === token && !internal.signal.aborted;
  const sendRemote = remote();
  const headers = {"X-Study-Profile": selection(), "Content-Type": "application/json",
    "X-Study-Request-Id": requestId};
  if (applied("model")) headers["X-Study-Model"] = applied("model");
  if (sendRemote) {
    headers["X-Study-Remote-Consent"] = "yes";
    headers["X-Study-Provider"] = applied("onlineProvider") || "ollama";
  }
  const body = JSON.stringify({
    ...context(), mode: "question", question, pages,
    visual: false, illustration: false, conversational: true, stream: true,
    request_id: requestId,
    web_fallback: Boolean(byId("allowWebFallback")?.checked),
    session: state.session || null,
    pending_heard: lessonPendingHeard(),
  });
  let response;
  try {
    response = await fetch("/study/tutor", {method: "POST", headers, body, signal: internal.signal});
  } catch (error) {
    signal?.removeEventListener("abort", forwardAbort);
    if (activeTutorRequest === token) activeTutorRequest = null;
    if (internal.signal.aborted || epoch !== tutorUiEpoch) return null;
    throw error;
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    signal?.removeEventListener("abort", forwardAbort);
    if (activeTutorRequest === token) activeTutorRequest = null;
    if (!isCurrent()) return null;
    throw Error(typeof error.detail === "string" && byId("language").value === "fr"
      ? error.detail : t("Cette opération a échoué.", "The operation failed.") + " (" + response.status + ")");
  }
  if (!isCurrent()) {
    try { void response.body?.cancel?.()?.catch?.(() => {}); } catch {}
    return null;
  }
  const lang = byId("language").value;
  const transcript = byId("voiceTranscript");
  const liveBlock = node("article", undefined, "turn");
  const liveAnswer = node("div", "", "answer");
  liveBlock.append(node("p", question, "learner"), liveAnswer);
  token.liveBlock = liveBlock;
  transcript.append(liveBlock);
  renderTurnPager("voiceTranscript", "voicePager", true);
  liveBlock.scrollIntoView({block: "start", inline: "nearest"});

  let streamSources = pages.length ? [...pages] : [];
  const streamer = createVoiceStreamPlayer(lang, byId("voicePlayer"), voiceState, (clipText, clipIdx, totalClips, allClips, timing) => {
    if (!isCurrent()) return;
    voiceState.textContent = t("Le professeur répond. Clique sur « Interrompre et parler » pour reprendre la parole.",
      "The tutor is replying. Select Interrupt and speak to take your turn.");
    showCitedPage(clipText, streamSources);
    if (clipText) {
      highlightReaderSection(clipText, streamSources[0] || selectedPage(), {
        caption: clipText, speaking: true, clips: allClips, activeClip: clipIdx, timing
      });
    }
  }, {
    isCurrent,
    report: (event, meta) => reportTutorPlayback(requestId, event, {...meta, session: token.session || state.session}),
  });
  token.streamer = streamer;
  onStartPlayer?.(streamer);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  token.reader = reader;
  let pending = "";
  let completedTurn = null;
  let dashboardRefresh = null;

  try {
    while (isCurrent()) {
      const {value, done} = await reader.read();
      if (done) break;
      if (!isCurrent()) break;
      const lines = (pending + value).split("\n");
      pending = lines.pop();
      for (const line of lines) {
        if (!isCurrent()) break;
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.request_id && event.request_id !== requestId) continue;
        if (event.session) token.session = event.session;
        if (event.type === "error") {
          if (["state_update_rejected", "superseded", "cancelled"].includes(event.value)) {
            token.superseded = true;
            if (!token.completed) liveBlock.remove();
            streamer.abort("cancelled");
            return null;
          }
          throw Error(event.value);
        }
        if (!isCurrent()) break;
        if (event.type === "delta") {
          liveAnswer.textContent += event.value;
        } else if (event.type === "sentence") {
          if (!dashboardRefresh) dashboardRefresh = loadDashboard();
          if (!streamer.hasAudio()) {
            voiceState.textContent = t("Préparation de la voix…", "Preparing the voice…");
            voiceInterrupt.hidden = false;
          }
          streamer.push(event.value);
        } else if (event.type === "complete") {
          completedTurn = event.turn;
          token.completed = true;
          if (completedTurn?.request_id && completedTurn.request_id !== requestId) continue;
          streamSources = completedTurn.sources || streamSources;
          state.session = completedTurn.session;
          token.session = state.session || token.session;
          persistSessionState({doc_id: state.doc, session_id: state.session}, {immediate: true});
          if (!streamer.hasAudio() && completedTurn.answer) {
            voiceInterrupt.hidden = false;
            streamer.push(completedTurn.answer);
          }
          if (completedTurn.visual?.image_url) {
            showReaderVisual(completedTurn.visual, true);
            void presentFullscreenVisual(completedTurn.visual, {
              isIllustration: true,
              narration: completedTurn.answer || "",
              language: completedTurn.language || byId("language")?.value || "fr",
              autoExplain: false,
            });
          }
          if (typeof updateProfessorProviderStatus === "function") updateProfessorProviderStatus(completedTurn);
          if (!dashboardRefresh) dashboardRefresh = loadDashboard();
        }
      }
    }
    if (!isCurrent()) {
      streamer.abort("cancelled");
      return null;
    }
    streamer.finish();
    if (dashboardRefresh) await dashboardRefresh;
    return completedTurn;
  } catch (error) {
    if (!completedTurn) liveBlock.remove();
    if (!isCurrent() || error?.name === "AbortError") {
      streamer.abort("cancelled");
      return null;
    }
    streamer.abort("interrupted");
    throw error;
  } finally {
    signal?.removeEventListener("abort", forwardAbort);
    if (activeTutorRequest === token && !token.completed) activeTutorRequest = null;
    try { void reader.cancel().catch(() => {}); } catch {}
  }
}

voiceButton.addEventListener("click", async () => {
  if (voiceSession) {
    endVoiceConversation();
    return;
  }
  if (!state.doc || state.busy || recording || micPending) {
    notice(t("Sélectionnez un support et attendez la fin de la tâche en cours.",
      "Select a source and wait for the current task to finish."));
    return;
  }
  const live = voiceEngine.value === "gemini";
  if (live && (!state.settings.online?.gemini || !liveConsent.checked)) {
    voiceState.textContent = !state.settings.online?.gemini
      ? t("Configure la clé Gemini sur le serveur.", "Configure the Gemini key on the server.")
      : t("Autorise l’envoi de l’audio avant de démarrer.", "Allow sending audio before starting.");
    return;
  }
  const controller = new AbortController();
  voiceSession = controller;
  voiceEngine.disabled = liveConsent.disabled = true;
  voiceButton.setAttribute("aria-pressed", "true");
  voiceLabel.textContent = t("Terminer la conversation", "End conversation");
  byId("mic").disabled = true;
  voicePreparation.value = 0;
  voiceState.textContent = t("Vérification du professeur local…", "Checking the local tutor…");
  stopSpeaking();
  let stream, audioContext;
  try {
    audioContext = new AudioContext();
    await audioContext.resume();
    if (!live) await api("/study/tutor/ready", {data: context(), signal: controller.signal});
    if (controller.signal.aborted) return;
    voicePreparation.value = 1;
    voiceState.textContent = live ? t("Activation du microphone…", "Starting microphone…") :
      t("Professeur vérifié. Activation du microphone…", "Tutor checked. Starting microphone…");
    stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    if (controller.signal.aborted) return;
    voicePreparation.value = 2;
    const source = audioContext.createMediaStreamSource(stream);
    const analyser = audioContext.createAnalyser();
    source.connect(analyser);
    while (!controller.signal.aborted) {
      stream.getAudioTracks().forEach(track => { track.enabled = true; });
      voiceState.textContent = live ? t("Je vous écoute. Gemini se connecte au premier envoi.", "Listening. Gemini connects on the first turn.") :
        t("Professeur prêt. Je vous écoute…", "Tutor ready. Listening…");
      const clip = await listenForTurn(stream, analyser, controller.signal);
      if (controller.signal.aborted) break;
      if (!clip) continue;
      stream.getAudioTracks().forEach(track => { track.enabled = false; });
      voiceState.textContent = t("Transcription et préparation de la réponse…", "Transcribing and preparing a reply…");
      const data = new FormData();
      const extension = clip.type.includes("ogg") ? "ogg" : clip.type.includes("mp4") ? "m4a" : "webm";
      data.append("file", clip, "conversation." + extension);
      data.append("language", byId("language").value);
      if (!live && state.doc) data.append("document_id", state.doc);
      if (live) {
        data.append("document_id", state.doc);
        data.append("page", String(selectedPage()));
        data.append("session", state.session);
        data.append("consent", "true");
        voiceState.textContent = t("Connexion à Gemini Live…", "Connecting to Gemini Live…");
        const courseRequest = await playGeminiTurn(data, audioContext, controller.signal);
        if (courseRequest && !controller.signal.aborted) {
          await run(() => followConversationLesson(courseRequest, controller.signal));
        }
        continue;
      }

      let playback;
      await run(async () => {
        const {text} = await api("/transcribe", {data, signal: controller.signal});
        if (text?.trim() && !controller.signal.aborted) {
          voiceState.textContent = t("Tu as dit : ", "You said: ") + text;
          if (asksToExplainCourse(text)) {
            await followConversationLesson(text, controller.signal, {stream, analyser});
            playback = Promise.resolve();
          } else {
            await sendTutorStream(text, preview ? [selectedPage()] : [], controller.signal, streamer => {
              playback = streamer.done;
            });
          }
        }
      });
      if (controller.signal.aborted) break;
      if (!playback) {
        voiceState.textContent = t("Je n’ai rien compris. Essaie de reformuler.", "I didn’t catch that. Try saying it again.");
        continue;
      }
      await playback;
      voiceInterrupt.hidden = true;
    }
  } catch (error) {
    if (!controller.signal.aborted) notice(error.message);
  } finally {
    stream?.getTracks().forEach(track => track.stop());
    await audioContext?.close();
    if (voiceSession === controller) endVoiceConversation();
  }
});
function download(data, name) {
  const url = URL.createObjectURL(data);
  const link = node("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function bind(id, task, eventType = "click") {
  byId(id).addEventListener(eventType, event => { event.preventDefault(); run(task); });
}

bind("uploadForm", async () => {
  const file = byId("file").files[0];
  const data = new FormData();
  data.append("file", file);
  data.append("language", byId("language").value);
  const result = await api("/upload", {data});
  byId("uploadForm").reset();
  await loadLibrary(result.id);
  const imported = t("Support importé", "Source imported") + " · " + result.name;
  const messages = [imported, ...(result.warnings || [])];
  if (/\.pdf$/i.test(file.name)) {
    showPanel("tutor");
    byId("level").value = "beginner";
    notice([...messages, t("Préparation de la leçon débutant…", "Preparing the beginner lesson…")].join(" "));
    try {
      await sendTutor("lesson", t(
        "Présente ce cours à une personne qui part de zéro, puis explique la première idée.",
        "Introduce this subject to someone starting from scratch, then explain the first idea."
      ), [], false, true);
    } catch (error) {
      messages.push(error.message);
    }
  }
  notice(messages.join(" "));
}, "submit");
byId("learnUnits").addEventListener("change", () => void navigateReaderPage(byId("learnUnits").value));
function parseYouTubeUrl(rawUrl) {
  if (!rawUrl) return null;
  let u;
  try {
    u = new URL(rawUrl, window.location.href);
  } catch {
    return null;
  }
  const host = u.hostname.toLowerCase().replace(/^www\./, "").replace(/^m\./, "");
  let videoId = "";
  let listId = u.searchParams.get("list") || "";
  if (host === "youtu.be") {
    videoId = u.pathname.replace(/^\/+/, "").split("/")[0];
  } else if (host === "youtube.com" || host === "youtube-nocookie.com") {
    if (u.pathname === "/watch") {
      videoId = u.searchParams.get("v") || "";
    } else {
      const m = u.pathname.match(/^\/(?:embed|shorts|live|v)\/([A-Za-z0-9_-]{11})/);
      if (m) videoId = m[1];
    }
  } else {
    return null;
  }
  if (videoId && !/^[A-Za-z0-9_-]{11}$/.test(videoId)) videoId = "";
  if (!videoId && !listId) return null;
  const startRaw = u.searchParams.get("t") || u.searchParams.get("start") || "";
  const startSec = Number.parseInt(startRaw, 10) || 0;
  const params = new URLSearchParams({autoplay: "1", rel: "0"});
  if (startSec > 0) params.set("start", String(startSec));
  if (listId && /^[A-Za-z0-9_-]+$/.test(listId)) params.set("list", listId);
  const embedUrl = videoId
    ? `https://www.youtube-nocookie.com/embed/${videoId}?${params.toString()}`
    : `https://www.youtube-nocookie.com/embed/videoseries?${params.toString()}`;
  const watchUrl = videoId
    ? `https://www.youtube.com/watch?v=${videoId}${listId ? "&list=" + encodeURIComponent(listId) : ""}`
    : u.href;
  return {videoId, listId, embedUrl, watchUrl};
}

let activeInlineYouTube = null;

function openYouTubeInApp(rawUrl, title = "") {
  const parsed = typeof rawUrl === "object" && rawUrl?.embed_url
    ? {embedUrl: rawUrl.embed_url, watchUrl: rawUrl.url || rawUrl.embed_url}
    : parseYouTubeUrl(rawUrl);
  if (!parsed) return false;
  const dock = byId("readerYoutubeDock");
  const iframe = byId("readerYoutubeIframe");
  const titleEl = byId("readerYoutubeTitle");
  const extLink = byId("readerYoutubeExtLink");
  if (!dock || !iframe) return false;
  readerLayout(true);
  const src = parsed.embedUrl.includes("autoplay=")
    ? parsed.embedUrl
    : parsed.embedUrl + (parsed.embedUrl.includes("?") ? "&" : "?") + "autoplay=1&rel=0";
  // enablejsapi lets our own Pause button and the size buttons talk to the YouTube player
  iframe.src = /enablejsapi=/.test(src) ? src : src + "&enablejsapi=1&origin=" + encodeURIComponent(location.origin);
  youTubePlayback.playing = true;
  youTubePlayback.time = Number(new URL(src).searchParams.get("start")) || 0;
  syncYouTubePauseButton();
  if (titleEl) titleEl.textContent = "▶ " + (title || t("Vidéo YouTube sur Professeur IA", "YouTube video in Professeur IA"));
  if (extLink) extLink.href = parsed.watchUrl;
  dock.hidden = false;
  activeInlineYouTube = {embed_url: src, url: parsed.watchUrl, title};
  scrollReaderToTop();
  return true;
}

const youTubePlayback = {playing: false, time: 0};
const YOUTUBE_ORIGINS = ["https://www.youtube-nocookie.com", "https://www.youtube.com"];

function youTubeCommand(func) {
  const iframe = byId("readerYoutubeIframe");
  if (!iframe?.contentWindow || !/^https:\/\/www\.youtube(-nocookie)?\.com\//.test(iframe.src)) return;
  const target = new URL(iframe.src).origin;
  iframe.contentWindow.postMessage(JSON.stringify({event: "command", func, args: []}), target);
}

function syncYouTubePauseButton() {
  const btn = byId("readerYoutubePauseBtn");
  if (btn) btn.textContent = youTubePlayback.playing ? t("⏸ Pause", "⏸ Pause") : t("▶ Lecture", "▶ Play");
}

byId("readerYoutubePauseBtn")?.addEventListener("click", () => {
  youTubeCommand(youTubePlayback.playing ? "pauseVideo" : "playVideo");
  youTubePlayback.playing = !youTubePlayback.playing;
  syncYouTubePauseButton();
});

// Keep the button right when the video is paused or played from YouTube's own controls.
byId("readerYoutubeIframe")?.addEventListener("load", () => {
  const iframe = byId("readerYoutubeIframe");
  if (!/^https:\/\/www\.youtube(-nocookie)?\.com\//.test(iframe?.src || "")) return;
  iframe.contentWindow?.postMessage(JSON.stringify({event: "listening", id: "readerYoutube"}), new URL(iframe.src).origin);
});
window.addEventListener("message", event => {
  if (!YOUTUBE_ORIGINS.includes(event.origin) || event.source !== byId("readerYoutubeIframe")?.contentWindow) return;
  let data;
  try { data = typeof event.data === "string" ? JSON.parse(event.data) : event.data; } catch { return; }
  if (typeof data?.info?.currentTime === "number") youTubePlayback.time = data.info.currentTime;
  const playerState = data?.info?.playerState ?? (data?.event === "onStateChange" ? data.info : undefined);
  if (typeof playerState !== "number") return;
  if (playerState === 1) youTubePlayback.playing = true;
  else if (playerState === 2 || playerState === 0) youTubePlayback.playing = false;
  else return;
  syncYouTubePauseButton();
});

function setYouTubeEnlarged(on) {
  const dock = byId("readerYoutubeDock");
  const btn = byId("readerYoutubeEnlargeBtn");
  if (!dock) return;
  dock.classList.toggle("is-enlarged", Boolean(on));
  document.body.classList.toggle("youtube-enlarged", Boolean(on));
  if (btn) {
    btn.setAttribute("aria-pressed", String(Boolean(on)));
    btn.textContent = on ? t("⤡ Réduire", "⤡ Shrink") : t("⤢ Agrandir", "⤢ Enlarge");
  }
}

async function youTubeFullscreen() {
  const box = document.querySelector("#readerYoutubeDock .reader-youtube-frame-box");
  if (!box) return;
  try {
    if (document.fullscreenElement === box) await document.exitFullscreen();
    else await box.requestFullscreen();
  } catch {
    setYouTubeEnlarged(true);
    notice(t("Le plein écran est refusé par le navigateur : la vidéo est agrandie sur la page.", "The browser refused full screen: the video is enlarged on the page instead."));
  }
}

byId("readerYoutubeEnlargeBtn")?.addEventListener("click", () => setYouTubeEnlarged(!byId("readerYoutubeDock")?.classList.contains("is-enlarged")));
byId("readerYoutubeFullscreenBtn")?.addEventListener("click", () => void youTubeFullscreen());
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && byId("readerYoutubeDock")?.classList.contains("is-enlarged")) setYouTubeEnlarged(false);
});

function closeYouTubeInApp() {
  setYouTubeEnlarged(false);
  youTubePlayback.playing = false;
  if (document.fullscreenElement?.closest?.("#readerYoutubeDock")) void document.exitFullscreen().catch(() => {});
  const dock = byId("readerYoutubeDock");
  const iframe = byId("readerYoutubeIframe");
  if (iframe) iframe.src = "";
  if (dock) dock.hidden = true;
  activeInlineYouTube = null;
}

byId("closeReaderYoutubeBtn")?.addEventListener("click", closeYouTubeInApp);

document.addEventListener("click", event => {
  const link = event.target?.closest?.("a[href]");
  if (!link || link.dataset.externalYoutube === "1") return;
  const parsed = parseYouTubeUrl(link.href);
  if (!parsed) return;
  event.preventDefault();
  openYouTubeInApp(link.href, link.textContent?.trim() || "");
});

bind("linkForm", async () => {
  const rawUrl = byId("link").value.trim();
  if (parseYouTubeUrl(rawUrl)) {
    openYouTubeInApp(rawUrl, t("Vidéo YouTube", "YouTube video"));
    byId("linkForm").reset();
    notice(t("Vidéo YouTube ouverte directement dans Professeur IA.", "YouTube video opened directly in Professeur IA."));
    return;
  }
  const submit = byId("linkForm").querySelector("button");
  submit.disabled = true;
  notice(t("Import du cours en cours…", "Importing the course…"));
  try {
    const result = await api("/links", {data: {url: byId("link").value.trim(),
      authorized: byId("authorized").checked, language: byId("language").value}});
    byId("linkForm").reset();
    learnCatalog.stale = true;
    await loadLibrary(result.id);
    notice([t("Support importé.", "Source imported."), ...(result.warnings || [])].join(" "));
  } finally {
    submit.disabled = false;
  }
}, "submit");
bind("documents", loadDocument, "change");
bind("sessions", async () => {
  state.session = byId("sessions").value;
  persistSessionState({doc_id:state.doc, session_id:state.session},{immediate:true});
  stopSpeaking();
  showConversation(state.data?.sessions.find(s => s.id === state.session)?.turns || []);
}, "change");
bind("quizHistory", async () => {
  state.quiz = byId("quizHistory").value;
  showQuiz(state.data?.quizzes.find(q => q.id === state.quiz));
}, "change");
bind("webQuestionForm", async () => {
  const question = byId("webQuestion").value.trim();
  if (question.length < 3) return;
  const provider = byId("webProvider").value;
  const consent = provider === "google" ? t(
    "Envoyer cette question à Google ? La recherche peut être facturée selon ton forfait.",
    "Send this question to Google? Search may be billed under your plan."
  ) : t("Envoyer uniquement cette question à Wikipédia ?", "Send only this question to Wikipedia?");
  if (!window.confirm(consent)) return;
  const panel = byId("webAnswer");
  panel.hidden = false;
  panel.replaceChildren(node("p", t("Recherche et préparation de l’explication…", "Searching and preparing the explanation…")));
  try {
    const reply = await api("/study/web", {data: {question, provider, language: byId("language").value, consent: true}});
    panel.replaceChildren(node("h3", t("Explication à partir du Web", "Explanation from the web")),
      node("p", reply.answer, "script"));
    for (const [heading, links] of [
      [t("Sources", "Sources"), reply.sources],
      [t("Suggestions Google", "Google suggestions"), reply.suggestions]
    ]) {
      if (!links.length) continue;
      const list = node("ul");
      for (const item of links) {
        const link = node("a", item.title);
        link.href = item.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        const row = node("li");
        row.append(link);
        list.append(row);
      }
      panel.append(node("h4", heading), list);
    }
  } catch (error) {
    panel.replaceChildren(node("p", error.message));
  }
}, "submit");
bind("questionForm", async () => {
  const question = byId("question").value.trim();
  if (!question) return;
  if (!preview || state.sourceMode !== "source" || !window.ProfesseurBoard) {
    await sendTutor("question", question);
    return;
  }
  const autoplay = byId("autoRead").checked;
  await sendTutor("question", lessonWithBoardPrompt(question), [], false, false, false, undefined, false, reply => {
    window.ProfesseurBoard.narrateLesson({
      title: t("Réponse du professeur", "Professor’s answer"),
      answer: reply.answer, visual: reply.visual, language: reply.language, autoplay,
    });
  }, undefined, true);
}, "submit");
function requestVisual() {
  const question = byId("question").value.trim();
  const page = Number(byId("pageNumber").value);
  const pages = preview && page >= 1 && page <= preview.pages ? [page] : [];
  const prompt = t("Explique la notion principale de la page affichée.", "Explain the main idea of the selected page.");
  const task = () => sendTutor("question", question || prompt, pages, true);
  if (state.busy) {
    queuedVisual = task;
    notice(t("Visuel demandé. Il sera généré après la réponse en cours.",
      "Visual requested. It will be generated after the current reply."));
    return;
  }
  void run(task);
}
async function generateContextualAiImage({prompt = "", page = null, forceRefresh = false, autoExplain = true} = {}) {
  const docId = requireDoc();
  const targetPage = page || (preview ? selectedPage() : 1);
  notice(t("🎨 Création d’une image contextuelle IA en cours…", "🎨 Creating contextual AI image…"));
  processingBar.stage(t("🎨 Création de l’image contextuelle IA…", "🎨 Creating contextual AI image…"), 22, "image", 16);
  const res = await api("/study/images/generate", {
    data: {
      document_id: docId,
      language: byId("language")?.value || "fr",
      level: byId("level")?.value || "beginner",
      prompt: String(prompt || "").trim(),
      page: targetPage,
      pages: preview && targetPage ? [targetPage] : [],
      style: "editorial",
      force_refresh: Boolean(forceRefresh),
    },
    sendRemote: remote(),
  });
  if (res?.visual) {
    notice(t("✨ Image contextuelle prête (", "✨ Contextual image ready (") + (res.image_engine || "IA") + ")");
    await presentFullscreenVisual(res.visual, {
      isIllustration: true,
      narration: res.caption || buildVisualNarration(res.visual, byId("language")?.value || "fr"),
      language: byId("language")?.value || "fr",
      autoExplain: Boolean(autoExplain),
    });
  }
  return res;
}

byId("requestVisual").addEventListener("click", requestVisual);
byId("requestAiImage")?.addEventListener("click", () => {
  const prompt = byId("question")?.value.trim() || "";
  const page = Number(byId("pageNumber")?.value) || 1;
  void run(() => generateContextualAiImage({prompt, page, autoExplain: true}));
});
function isCourseContents(title) {
  const heading = String(title || "").trim().replace(/^\d+[.)]\s+/, "");
  return /^(?:table\s+(?:des\s+matières|of\s+contents)|sommaire|contents|índice|plan du cours|course outline)(?:\s*[:(·–—-].*)?$/iu.test(heading);
}

// Owner test 2026-12-21 (SQL course, applies to every course): presentation, certificate,
// career, enrolment, exam and feature pages were taught as lessons with a quiz. Pages whose
// heading names such promotional or administrative matter are not lessons.
function isAdministrativeHeading(title) {
  const heading = String(title || "").trim().replace(/^\d+[.)]\s+/, "").replace(/^#{1,6}\s+/, "").replace(/\*\*/g, "");
  return /^(?:pr[ée]sentation\s+du\s+(?:cours|programme|module)|caract[ée]ristiques\s+du\s+(?:cours|programme)|(?:pourquoi\s+un\s+)?certificats?\s+(?:en\s+\d+\s+langues|de\s+r[ée]ussite|officiel|de\s+(?:fin\s+de\s+)?(?:formation|cours))|avantages?\s+(?:de|pour\s+(?:ta|votre))\s+carri[èe]re|boost(?:ez|e)\s+(?:votre|ta)\s+carri[èe]re|examen\s+officiel|examen\s*[–—:-]|inscription\b|tarifs?\b|t[ée]moignages?\b|mentions\s+l[ée]gales|droits?\s+d.auteur|copyright|remerciements|[àa]\s+propos\s+(?:de\s+(?:ce|notre)\s+cours|de\s+nous)|questions\s+fr[ée]quentes\s*\(faq\)|faq$|course\s+(?:overview|features)|certificates?\s+(?:of\s+(?:completion|achievement)|in\s+\d+\s+languages)|career\s+(?:benefits?|boost)|official\s+exam|enrol(?:l)?ment|pricing|testimonials|acknowledg(?:e)?ments|about\s+(?:this\s+course|us))/iu.test(heading);
}

async function isImportedFrontMatterPage(documentId, page) {
  if (!preview || preview.units?.length) return false;
  try {
    const {text} = await api("/documents/" + documentId + "/pages/" + page);
    const lines = String(text || "").split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    const heading = lines[0]?.replace(/^#{1,6}\s+/, "").replace(/\*\*/g, "");
    if (isAdministrativeHeading(heading)) return true;
    if (page === 1 && lines.length <= 5
      && /^(?:page de couverture|page de titre|couverture|cover page|title page)$/iu.test(heading || "")
      && lines.slice(1).every(line => line.length <= 130 && !/[.!?]$/.test(line))) return true;
    if (!isCourseContents(heading)) return false;
    return lines.slice(1).filter(line =>
      /^(?:[-*]\s+|\d+[.)]\s+)|\.{2,}\s*\d+\s*$|\s+\d+\s*$/.test(line)
    ).length >= 2;
  } catch {
    return false;
  }
}

async function loadCourseOutlineSommaire() {
  const docId = state.doc;
  courseOutlineChapters = [];
  if (!docId) {
    renderCourseRoadmap([], 0);
    return;
  }
  if (preview?.units?.length) {
    courseOutlineChapters = preview.units.map((u, idx) => ({
      start: idx + 1,
      end: idx + 1,
      title: String(u?.title || t(`Unité ${idx + 1}`, `Unit ${idx + 1}`)).trim(),
    }));
    renderCourseRoadmap(courseOutlineChapters, Math.max(0, selectedPage() - 1));
    return;
  }
  try {
    const chapters = await api("/documents/" + docId + "/chapters");
    if (state.doc !== docId) return;
    courseOutlineChapters = Array.isArray(chapters) ? chapters : [];
    const curPage = selectedPage();
    const activeIdx = Math.max(0, courseOutlineChapters.findIndex(ch => curPage >= ch.start && curPage <= ch.end));
    renderCourseRoadmap(courseOutlineChapters, activeIdx);
  } catch {
    renderCourseRoadmap([], 0);
  }
}

function renderCourseRoadmap(chapters, activeIndex = 0) {
  const dock = byId("readerRoadmapDock");
  const list = byId("readerRoadmapList");
  const prog = byId("readerRoadmapProgress");
  if (!dock || !list) return;
  if (!Array.isArray(chapters) || !chapters.length) {
    dock.hidden = true;
    list.replaceChildren();
    return;
  }
  const total = chapters.length;
  const current = Math.min(total - 1, Math.max(0, activeIndex));
  if (prog) {
    prog.textContent = t(`${current + 1} / ${total} étapes`, `${current + 1} / ${total} steps`);
  }
  list.replaceChildren(...chapters.map((ch, idx) => {
    const li = node("li");
    const title = String(ch?.title || t(`Leçon ${idx + 1}`, `Lesson ${idx + 1}`)).trim();
    const isDone = Boolean(guidedLesson) && idx < current;
    const isCurrent = idx === current;
    const btn = node("button", undefined, "roadmap-step-btn" + (isCurrent ? " is-current" : isDone ? " is-done" : ""));
    btn.type = "button";
    btn.setAttribute("aria-current", isCurrent ? "step" : "false");
    const num = node("span", isDone ? "✓" : String(idx + 1), "roadmap-step-num");
    const pageHint = ch?.start && ch?.end && ch.end > ch.start ? ` (p. ${ch.start}–${ch.end})` : ch?.start ? ` (p. ${ch.start})` : "";
    const lbl = node("span", t(`Leçon ${idx + 1} : `, `Lesson ${idx + 1}: `) + title + pageHint, "roadmap-step-label");
    btn.append(num, lbl);
    btn.addEventListener("click", () => {
      if (ch?.start && preview) {
        void navigateReaderPage(ch.start, {forceTeach: Boolean(guidedLesson)});
      } else if (guidedLesson) {
        guidedLesson.index = idx;
        guidedLesson.firstPage = null;
        void run(teachChapter, t("Préparation de la leçon sélectionnée…", "Preparing selected lesson…"));
      }
    });
    li.append(btn);
    return li;
  }));
  dock.hidden = false;
  list.querySelector(".is-current")?.scrollIntoView({block: "nearest", inline: "nearest"});
}

function setRoadmapCompact(compact) {
  const dock = byId("readerRoadmapDock");
  const btn = byId("toggleRoadmapListBtn");
  if (!dock || !btn) return;
  dock.classList.toggle("is-compact", compact);
  btn.setAttribute("aria-expanded", String(!compact));
  btn.textContent = compact ? t("Agrandir", "Expand") : t("Réduire", "Collapse");
  btn.dataset.en = compact ? "Expand" : "Collapse";
}
byId("toggleRoadmapListBtn")?.addEventListener("click", () => {
  setRoadmapCompact(!byId("readerRoadmapDock")?.classList.contains("is-compact"));
});
byId("closeRoadmapDockBtn")?.addEventListener("click", () => {
  const dock = byId("readerRoadmapDock");
  if (dock) dock.hidden = true;
});
byId("readerShowRoadmapBtn")?.addEventListener("click", () => {
  const dock = byId("readerRoadmapDock");
  if (!dock) return;
  if (dock.hidden) {
    if (guidedLesson?.chapters?.length) {
      renderCourseRoadmap(guidedLesson.chapters, guidedLesson.index);
    } else if (courseOutlineChapters.length) {
      const cur = selectedPage();
      const idx = Math.max(0, courseOutlineChapters.findIndex(ch => cur >= ch.start && cur <= ch.end));
      renderCourseRoadmap(courseOutlineChapters, idx);
    }
    dock.hidden = false;
    dock.scrollIntoView({behavior: "smooth", block: "nearest"});
  } else {
    dock.hidden = true;
  }
});

function setBoardPreparation(label, cancellable = false) {
  byId("boardPreparationStatus").textContent = label;
  byId("boardPreparation").hidden = !label;
  byId("cancelCoursePreparation").hidden = !cancellable;
  boardPanel.classList.toggle("is-preparing-classroom", Boolean(label));
}

function chapterLessonPrompt(title) {
  return lessonWithBoardPrompt(t(
    "Commence par la première notion sans réciter le sommaire. Explique le mécanisme puis donne un cas concret. Termine avec une question qui change un détail du cas et demande à l’élève de justifier sa prédiction. Chapitre : ",
    "Start with the first concept and skip the outline. Explain how it works through a concrete example. Change one detail and ask the learner to predict and explain the outcome. Chapter: "
  ) + title);
}

async function nextTeachingChapter(chapters, index, firstPage, documentId, isCurrent) {
  while (index < chapters.length && isCurrent()) {
    const candidate = chapters[index];
    const page = firstPage ?? candidate.start;
    const contentsTitle = isCourseContents(candidate.title)
      || (candidate.start === candidate.end && isAdministrativeHeading(candidate.title));
    const contentsPage = isCourseContents(preview?.units?.[page - 1]?.title)
      || isAdministrativeHeading(preview?.units?.[page - 1]?.title)
      || await isImportedFrontMatterPage(documentId, page);
    if (!isCurrent()) return null;
    if (!contentsTitle && !contentsPage) {
      return {index, chapter: {...candidate, start: page}};
    }
    if (!contentsTitle && page < candidate.end) firstPage = page + 1;
    else { index++; firstPage = null; }
  }
  return {index, chapter: null};
}

function chapterPlanTitle(chapter, index) {
  return chapter.title || t("Section " + index, "Section " + index);
}

function registerPlan(guide, chapter, promise) {
  guide.planPromises = guide.planPromises || new Map();
  if (!guide.planPromises.has(chapter.start)) guide.planPromises.set(chapter.start, promise);
  return guide.planPromises.get(chapter.start);
}

async function prepareChapterPlan(guide, documentId, language, chapter, index, isCurrent, signal, withQuiz = false) {
  const title = chapterPlanTitle(chapter, index);
  const ready = guide.preparedLessons?.get(chapter.start);
  if (!withQuiz && ready) return ready;
  if (withQuiz && !ready) return null;
  const result = await api("/study/tutor", {data: {
    ...context(), document_id: documentId, language, mode: "lesson", source_mode: "source",
    question: chapterLessonPrompt(title), chapter, prepared_source_id: guide.preparedSourceId,
    prepare_only: true, prepare_quiz: withQuiz, prepared_lesson_id: withQuiz ? ready : null,
  }, signal, sendRemote: Boolean(guide.allowFirstChapter && !withQuiz && !guide.preparedLessons.size)});
  if (!result?.prepared_lesson_id) return null;
  if (!withQuiz) guide.preparedLessons.set(chapter.start, result.prepared_lesson_id);
  if (result.prepared_quiz_id) guide.preparedQuizzes.set(chapter.start, result.prepared_quiz_id);
  clientLog("COURSE_PREPARATION",
    `${withQuiz ? "quiz" : "narration"} chapter=${chapter.start} cached=${Boolean(result.cached)} quiz_ready=${Boolean(result.quiz_ready)}`);
  return result;
}

async function prepareProgramme(guide, documentId, language, isCurrent, signal) {
  // Le cours démarre dès que la narration du premier chapitre est prête ; le reste suit en fond.
  // Round 8: when the learner authorized the online provider for this first chapter,
  // the narration is streamed live through /study/tutor/stream-chapter as validated
  // segments instead of a pre-generated local lesson, so the authorized provider is
  // the one teaching and the first audible segment arrives without a full generation wait.
  if (guide.allowFirstChapter) {
    clientLog("COURSE_PREPARATION", "première leçon en lecture progressive en ligne (consentement ponctuel)");
    guide.streamedChapter = true;
    return true;
  }
  let firstPage = guide.firstPage;
  let index = guide.index;
  while (index < guide.chapters.length && isCurrent()) {
    const entry = await nextTeachingChapter(guide.chapters, index, firstPage, documentId, isCurrent);
    if (!entry?.chapter || !isCurrent()) return false;
    const {chapter} = entry;
    index = entry.index + 1;
    firstPage = null;
    const title = chapterPlanTitle(chapter, index);
    if (isKnowledgeCheckUnit(chapter.start, title)) continue;
    const label = t(`Préparation de la leçon ${index} / ${guide.chapters.length} · ${title}`,
      `Preparing lesson ${index} of ${guide.chapters.length} · ${title}`);
    notice(label);
    setBoardPreparation(label, true);
    processingBar.stage(label, Math.min(98, 10 + 87 * index / guide.chapters.length), "lesson");
    const result = await registerPlan(guide, chapter,
      prepareChapterPlan(guide, documentId, language, chapter, index, isCurrent, signal, false));
    return Boolean(result);
  }
  return false;
}

// Owner decision 2026-12-21 (video 6): with a cloud teacher, background preparation ran
// through 34 steps in 8 minutes, paying for lessons nobody had reached. With a cloud
// provider routed, at most CLOUD_PREPARE_AHEAD chapters are prepared ahead of the one
// being taught; preparation resumes as the learner advances. Local preparation is free
// and keeps running ahead.
const CLOUD_PREPARE_AHEAD = 3;
function cloudTeacherRouted() {
  const gov = state.aiGovernance || {};
  const routed = gov.remote_authorized && gov.mode && gov.mode !== "local"
    ? (gov.agent_routing || {}).pedagogy : "";
  return Boolean(routed && routed !== "ollama" && ((gov.providers || {})[routed] || {}).enabled);
}
async function waitForCloudPreparationWindow(guide, chapterIndex, isCurrent, signal) {
  while (cloudTeacherRouted() && isCurrent() && !signal?.aborted
         && chapterIndex - (Number(guide.index) || 0) > CLOUD_PREPARE_AHEAD) {
    await new Promise(resolve => setTimeout(resolve, 3000));
  }
}

async function prepareRemainingChapters(guide, documentId, language, isCurrent, signal, startIndex = null) {
  // Quiz du chapitre courant d'abord, puis narration et quiz des chapitres suivants.
  // Un seul appel de modèle à la fois : la charge reste bornée pendant l'enseignement.
  // When the first chapter is streamed live (one-shot online consent), the local
  // prefetch starts at the next chapter so it never duplicates the live narration.
  let index = startIndex === null ? guide.index : startIndex;
  let firstPage = startIndex === null ? guide.firstPage : null;
  try {
    while (index < guide.chapters.length && isCurrent()) {
      const entry = await nextTeachingChapter(guide.chapters, index, firstPage, documentId, isCurrent);
      if (!entry?.chapter || !isCurrent()) return;
      const {chapter} = entry;
      index = entry.index + 1;
      firstPage = null;
      const title = chapterPlanTitle(chapter, index);
      if (isKnowledgeCheckUnit(chapter.start, title)) continue;
      await waitForCloudPreparationWindow(guide, entry.index, isCurrent, signal);
      if (!isCurrent()) return;
      await registerPlan(guide, chapter,
        prepareChapterPlan(guide, documentId, language, chapter, index, isCurrent, signal, false)).catch(() => null);
      if (!isCurrent()) return;
      const quiz = await prepareChapterPlan(guide, documentId, language, chapter, index, isCurrent, signal, true)
        .catch(() => null);
      if (!isCurrent()) return;
      if (quiz?.quiz_ready) {
        notice(t(`Chapitre ${index} prêt · quiz vérifié.`, `Chapter ${index} ready · quiz checked.`));
      }
    }
  } catch (error) {
    if (!signal?.aborted) clientLog("COURSE_PREPARATION", `arrière-plan arrêté : ${error?.message || error}`, "warn");
  }
}


// Pictures of the whole course: drawn on this computer, in the background, and kept.
let courseImages = null;
async function refreshCourseImages(result = null) {
  const host = byId("readerImagesBtn");
  if (!host) return;
  host.hidden = state.settings?.lesson_images !== true || !state.doc;
  if (host.hidden || document.hidden || (!result && !host.offsetParent)) return;
  const documentId = state.doc;
  try {
    const status = result || await api(`/study/illustrations/status?document_id=${encodeURIComponent(documentId)}`);
    if (state.doc !== documentId) return;
    courseImages = status;
  } catch { return; }
  const busy = courseImages.working || courseImages.waiting_pages > 0;
  const {images, pages_done: done, pages_total: total} = courseImages;
  host.disabled = !courseImages.installed;
  host.setAttribute("aria-pressed", String(busy));
  byId("readerImagesLabel").textContent = busy
    ? t(`Images : ${done} / ${total} pages · arrêter`, `Pictures: ${done} / ${total} pages · stop`)
    : done >= total && total ? t(`Images prêtes (${images})`, `Pictures ready (${images})`)
      : images ? t(`Images : ${done} / ${total} pages · continuer`, `Pictures: ${done} / ${total} pages · continue`)
        : t("Préparer les images", "Prepare pictures");
}

async function toggleCourseImages() {
  if (!state.doc) return;
  const busy = courseImages && (courseImages.working || courseImages.waiting_pages > 0);
  const result = await api(`/study/illustrations/${busy ? "stop" : "prepare"}`,
    {data: {document_id: state.doc}, sendRemote: remote()});
  await refreshCourseImages(result);
}

async function streamChapterProgressive(payload, {onSequence, onComplete, onPlan, onQuizReady, signal} = {}) {
  const requestId = payload?.request_id || newTutorRequestId();
  const response = await fetch("/study/tutor/stream-chapter", {
    method: "POST",
    headers: studyHeaders(requestId),
    body: JSON.stringify({...payload, request_id: requestId}),
    signal,
  });
  if (!response.ok || !response.body) return null;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResult = null;
  const handleLine = async rawLine => {
    const line = rawLine.trim();
    if (!line) return;
    let evt;
    try { evt = JSON.parse(line); } catch { return; }
    evt.receivedAt = performance.now();
    if (evt.type === "cached" && evt.turn) {
      finalResult = evt;
      await onComplete?.(evt);
      return;
    }
    if (evt.type === "sequence") {
      if (payload?.request_id) evt.request_id = evt.request_id || payload.request_id;
      await onSequence?.(evt);
    } else if (evt.type === "complete") {
      finalResult = evt;
      await onComplete?.(evt);
    } else if (evt.type === "plan") {
      await onPlan?.(evt);
    } else if (evt.type === "quiz_ready") {
      if (finalResult) finalResult.prepared_quiz_id = evt.prepared_quiz_id || finalResult.prepared_quiz_id || null;
      await onQuizReady?.(evt);
    } else if (evt.type === "error") {
      throw new Error(evt.value || "Erreur de narration progressive");
    }
  };
  while (true) {
    const {done, value} = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, {stream: true});
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const rawLine of lines) await handleLine(rawLine);
  }
  if (buffer.trim()) await handleLine(buffer);
  return finalResult;
}

// CL-R8-06: the progressive lesson currently on the board. A microphone question
// suspends it (stream, queue and board kept) instead of aborting it; the resume path
// adopts it by moving `owner.seq` to the resume sequence.
let activeProgressiveLesson = null;

// Owner video 6: a question asked mid-lesson got "pour revenir à ma question en attente…"
// for a check question the lesson had not spoken yet. While a lesson is still playing,
// tell the server whether one of its questions has been heard.
function lessonPendingHeard() {
  const metrics = activeProgressiveLesson?.player?.metrics;
  if (!metrics || metrics.completed || activeProgressiveLesson.player.signal?.aborted) return undefined;
  return Boolean(metrics.askedQuestion);
}

async function teachChapterProgressive({guide, chapter, title, lang, preparedLessonId, transitionBrief, isCurrent: callerIsCurrent, myLessonSeq}) {
  const board = window.ProfesseurBoard;
  if (state.settings?.progressive_lessons !== true) return {handled: false};
  if (!board?.beginProgressiveLesson || !board?.presentProgressiveLesson || !board?.appendNarrationStep) {
    return {handled: false};
  }
  const requestId = newTutorRequestId();
  const streamAbort = new AbortController();
  const owner = {seq: myLessonSeq};
  const isCurrent = () => owner.seq === activeLessonSeq && guide === guidedLesson
    && (owner.seq !== myLessonSeq || callerIsCurrent());
  const player = createProgressiveBoardPlayer({language: lang, title, requestId, documentId: state.doc, chapter});
  let resolveQuiz;
  const quizReady = new Promise(resolve => { resolveQuiz = resolve; });
  const lesson = {owner, player, requestId, guide, chapter, title, lang, quizReady,
                  promise: null, boardCheckpoint: null};
  player.signal.addEventListener("abort", () => {
    if (!player.metrics.completed) {
      if (!streamAbort.signal.aborted) streamAbort.abort();
      cancelTutorRequestOnServer(requestId);
    }
  }, {once: true});
  board.beginProgressiveLesson({title, language: lang});
  setBoardPreparation(t("Lecture progressive : premier segment validé en préparation…",
    "Progressive lesson: preparing first validated segment…"), true);
  const lessonPrompt = chapterLessonPrompt(title);
  let turn = null;
  let segmentCount = 0;
  let firstValidatedAt = null;
  let resolveComplete;
  const completeSeen = new Promise(resolve => { resolveComplete = resolve; });
  lesson.promise = (async () => {
  try {
    const streamDone = streamChapterProgressive({
      ...context(), mode: "lesson", source_mode: "source", question: lessonPrompt,
      pages: [], visual: false, illustration: false, generate_image: false,
      conversational: false, web_fallback: false, chapter, prepare_quiz: true,
      prepared_source_id: guide.preparedSourceId, prepared_lesson_id: preparedLessonId,
      request_id: requestId, session: state.session || null,
    }, {
      signal: streamAbort.signal,
      onPlan: async evt => {
        player.metrics.plan_received_at_ms = Math.round(performance.now() - player.metrics.startPerfMs);
        player.metrics.plan_items = Array.isArray(evt.segments) ? evt.segments.length : 0;
        player.metrics.plan_revision = String(evt.revision || "");
        if (isCurrent() || player.suspended) {
          player.metrics.plan_shown = Number(board.showProgressivePlan?.(evt.segments || []) || 0);
        }
      },
      onQuizReady: async evt => { resolveQuiz(evt.prepared_quiz_id || null); },
      onSequence: async evt => {
        if (!isCurrent() && !player.suspended) {
          player.abort("superseded");
          throw new Error("superseded");
        }
        if (firstValidatedAt == null) {
          firstValidatedAt = performance.now();
          if (player.metrics.first_validated_at_ms == null) {
            player.metrics.first_validated_at_ms = Math.round(performance.now() - player.metrics.startPerfMs);
          }
          setBoardPreparation("");
          processingBar.done(t("🎙️ Lecture progressive du premier segment validé", "🎙️ Progressive playback of first validated segment"));
        }
        segmentCount += 1;
        await player.push(evt);
      },
      onComplete: async evt => {
        player.metrics.stream_complete_at_ms = Math.round(performance.now() - player.metrics.startPerfMs);
        turn = evt.turn || evt;
        // The lesson ends with its last segment; the quiz follows on the same stream
        // (quiz_ready) without delaying the end of the lesson (CL-R8-15).
        resolveComplete({evt});
      },
    });
    streamDone.then(finalEvt => {
      resolveComplete({evt: finalEvt});
      resolveQuiz(finalEvt?.prepared_quiz_id || finalEvt?.turn?.prepared_quiz_id || null);
    }, error => {
      resolveComplete({error});
      resolveQuiz(null);
    });
    const completion = await completeSeen;
    if (completion.error) throw completion.error;
    const finalEvt = completion.evt;
    if (!finalEvt) {
      player.abort("stream_unavailable");
      try { await player.done; } catch {}
      return {handled: false};
    }
    if (finalEvt.turn) turn = finalEvt.turn;
    if (!turn) return {handled: false};
    if (!segmentCount && String(turn.answer || "").trim()) {
      setBoardPreparation("");  // a very short page arrives without segments: the board must open too
      await player.push({text: turn.answer, order: 0, segment_id: "final-answer", revision: "final"});
      if (firstValidatedAt == null) firstValidatedAt = performance.now();
    }
    player.finish();
    const completedAudio = await player.done;
    if (!isCurrent() || !completedAudio) return {handled: true, completed: false, turn};
    state.session = turn.session || state.session;
    persistSessionState({doc_id: state.doc, session_id: state.session}, {immediate: true});
    if (typeof updateProfessorProviderStatus === "function") updateProfessorProviderStatus(turn);
    renderBoardSourceFigures(guide, chapter);
    renderBoardSourceTables(guide, chapter);
    if (activeLessonContext && activeLessonContext.seq === owner.seq) {
      activeLessonContext.fullSpoken = turn.answer || "";
      activeLessonContext.language = turn.language || lang;
      activeLessonContext.visual = turn.visual || null;
      activeLessonContext.isIllustration = Boolean(turn.illustration || turn.visual?.kind !== "bars");
    }
    board.presentProgressiveLesson({
      title, answer: turn.answer || "", visual: turn.visual, composition: turn.composition || null,
      language: turn.language || lang, lessonSegments: turn.lesson_segments || [],
    });
    rememberExplainedChapter(title, chapter.start, turn);
    return {handled: true, completed: true, turn, requestId, quizReady};
  } catch (error) {
    player.abort("stream_error");
    try { await player.done; } catch {}
    resolveQuiz(null);
    if (!isCurrent()) return {handled: true, completed: false, turn};
    clientLog("PROGRESSIVE_LESSON", String(error?.message || error).slice(0, 160), "warn");
    return {handled: segmentCount > 0 || player.metrics.segments.length > 0, completed: false, turn, error};
  } finally {
    if (activeProgressiveLesson === lesson) activeProgressiveLesson = null;
  }
  })();
  activeProgressiveLesson = lesson;
  return lesson.promise;
}

// The end-of-chapter quiz id: prepared earlier, carried by the turn, or delivered by the
// deferred quiz_ready event. Waiting avoids a second, redundant quiz generation.
async function progressiveQuizId(guide, chapter, result, timeoutMs = 90000) {
  const known = guide?.preparedQuizzes?.get(chapter.start) || result?.turn?.prepared_quiz_id;
  if (known || !result?.quizReady) return known || null;
  let timer;
  const timeout = new Promise(resolve => { timer = setTimeout(() => resolve(null), timeoutMs); });
  try { return await Promise.race([result.quizReady, timeout]); }
  finally { clearTimeout(timer); }
}

function suspendProgressiveLessonForQuestion(token) {
  const lesson = activeProgressiveLesson;
  if (!lesson || lesson.player.signal.aborted) return null;
  if (lesson.player.suspended) {
    // A second question while the first is being answered: the newer question
    // takes over the pending resumption (the board checkpoint is kept).
    lesson.suspendToken = token;
    return lesson;
  }
  if (!lesson.player.pauseForInterruption()) return null;
  lesson.suspendToken = token;
  lesson.boardCheckpoint = window.ProfesseurBoard?.progressiveCheckpoint?.() || null;
  return lesson;
}

function abandonSuspendedProgressiveLesson(lesson, reason = "superseded", token = undefined) {
  if (!lesson || !lesson.player.suspended) return;
  if (token !== undefined && lesson.suspendToken !== token) return;
  lesson.player.abort(reason);
}

async function teachChapter() {
  // Starting another lesson releases a lesson still suspended for a question.
  abandonSuspendedProgressiveLesson(activeProgressiveLesson, "superseded");
  const myLessonSeq = ++activeLessonSeq;
  activeLessonRunning = true;
  try {
  const guide = guidedLesson;
  const isCurrent = () => myLessonSeq === activeLessonSeq && guide === guidedLesson;
  const entry = await nextTeachingChapter(guide.chapters, guide.index, guide.firstPage, state.doc, isCurrent);
  if (!entry || !isCurrent()) return;
  guide.index = entry.index;
  if (entry.chapter) guide.firstPage = entry.chapter.start;
  const current = entry.chapter;
  if (!current) {
    dismissReaderQuiz();
    renderCourseRoadmap(guide.chapters, guide.chapters.length);
    refreshCourseMemoryDock();
    showPanel("progress");
    notice(t("🎓 Cours terminé ! Voici le bilan complet de vos forces et faiblesses.", "🎓 Course complete! Here is your full strengths and weaknesses summary."));
    if (!navigator.webdriver) void speakCourseMemoryBriefing();
    return;
  }
  renderCourseRoadmap(guide.chapters, guide.index);
  const chapter = current;
  const title = chapter.title || t("Section " + (guide.index + 1), "Section " + (guide.index + 1));
  const transitionBrief = buildChapterTransitionBriefing(title, chapter.start, byId("language")?.value || "fr");
  guide.quiz = "";
  processingBar.stage(
    t(`🧠 Traitement de la leçon ${guide.index + 1} / ${guide.chapters.length} : ${title}…`, `🧠 Processing lesson ${guide.index + 1} / ${guide.chapters.length}: ${title}…`),
    22, "lesson", 12
  );
  window.enterCourseFocusMode?.();
  showReaderVisual(null);
  dismissReaderQuiz();
  closeFullscreenVisual({stopAudio: false});
  clearReaderHighlight();
  closeBoardQuiz();
  dismissReaderQuiz();
  // Owner 2026-12-22: when a course or lesson starts, the summary is hidden; « Sommaire » opens it.
  boardPanel.classList.add("is-guided-board", "board-plan-hidden");
  syncBoardPlanToggle();
  setBoardPreparation(t("Ouverture du chapitre…", "Opening the chapter…"));
  showPanel("interactiveBoard");
  if (preview) await displayPage(chapter.start);
  if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
  scrollReaderToTop();
  // If this unit is an interactive Knowledge Check (e.g. MS Learn page 7), launch the REAL official questions instead of lecturing!
  if (isKnowledgeCheckUnit(chapter.start, title)) {
    setBoardPreparation("");
    await launchInteractiveKnowledgeCheck(chapter.start, title, {announce: true, guide});
    return;
  }
  const lang = byId("language")?.value || "fr";
  let preparedLessonId = guide.preparedLessons?.get(chapter.start) || null;
  if (!preparedLessonId && guide.planPromises?.has(chapter.start)) {
    setBoardPreparation(t("Préparation du chapitre…", "Preparing the chapter…"), true);
    preparedLessonId = await guide.planPromises.get(chapter.start).catch(() => null);
    if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
    setBoardPreparation("");
  }
  activeLessonContext = {
    seq: myLessonSeq,
    chapterSpec: chapter,
    page: chapter.start,
    title,
    language: lang,
    guide,
    visual: null,
    isIllustration: false,
    fullSpoken: "",
    quizLaunched: false,
  };
  const progressive = await teachChapterProgressive({
    guide, chapter, title, lang, preparedLessonId, transitionBrief, isCurrent, myLessonSeq,
  });
  if (progressive?.handled) {
    if (!progressive.completed || myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
    const reply = progressive.turn;
    // Progressive playback already narrated the validated lesson and preserved
    // every board step; a full recap replay would replace the board and repeat audio.
    const quizId = await progressiveQuizId(guide, chapter, progressive);
    if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
    if (activeLessonContext?.seq === myLessonSeq) activeLessonContext.quizLaunched = true;
    await launchEndOfChapterQuiz(chapter, title, myLessonSeq, guide, quizId || reply?.prepared_quiz_id || null);
    return;
  }
  let audio;
  let boardPlayback;
  let lessonReply = null;
  const lessonPrompt = chapterLessonPrompt(title);
  const onReply = reply => {
    if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
    setBoardPreparation("");
    renderBoardSourceFigures(guide, chapter);
    renderBoardSourceTables(guide, chapter);
    const prefix = transitionBrief;
    const fullSpoken = prefix ? `${prefix}\n\n${reply.answer}` : reply.answer;
    if (activeLessonContext && activeLessonContext.seq === myLessonSeq) {
      activeLessonContext.fullSpoken = fullSpoken;
      activeLessonContext.language = reply.language || lang;
    }
    boardPlayback = playBoardLesson({
      title, answer: reply.answer, preparedQuizId: reply.prepared_quiz_id, sourceFigures: (guide.sourceFigures || [])
        .filter(figure => figure.page >= chapter.start && figure.page <= chapter.end),
      visual: reply.visual, composition: reply.composition || null, lessonSegments: reply.lesson_segments, prefix, language: reply.language || lang,
    }, chapter.start, chapter.end);
    audio = boardPlayback ?? playTutorReply({text: fullSpoken, language: reply.language || lang});
  };
  try {
    lessonReply = await sendTutor("lesson", lessonPrompt, [], false, false, false, undefined, false, onReply, chapter, true, false, true, guide.preparedSourceId, preparedLessonId);
  } catch {
    if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
    // Automatic fallback to local AI if online provider fails (502/503/429)
    lessonReply = await sendTutor("lesson", lessonPrompt, [], false, true, false, undefined, false, onReply, chapter, true, false, true, guide.preparedSourceId);
  }
  if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
  if (activeLessonContext && activeLessonContext.seq === myLessonSeq && lessonReply?.visual) {
    activeLessonContext.visual = lessonReply.visual;
    activeLessonContext.isIllustration = Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars");
  }
  const completedText = await audio;
  if (boardPlayback && completedText !== true) return;
  if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
  rememberExplainedChapter(title, chapter.start, lessonReply);
  if (!boardPlayback && lessonReply?.visual) {
    // Keep the contextual illustration pinned and prominently visible once the live reading finishes
    showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
    if (completedText) {
      await presentFullscreenVisual(lessonReply.visual, {
        isIllustration: Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"),
        language: lessonReply.language || lang,
        autoExplain: true,
      });
      if (myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
      // Re-ensure illustration stays displayed in the reader dock after fullscreen narration finishes
      showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
    }
  }
  if (boardPlayback) {
    const completed = await playChapterRecap(lessonReply, lessonReply.language || lang);
    if (completed === false || myLessonSeq !== activeLessonSeq || guide !== guidedLesson) return;
  }
  await launchEndOfChapterQuiz(chapter, title, myLessonSeq, guide,
    guide.preparedQuizzes?.get(chapter.start) || lessonReply?.prepared_quiz_id);
  } finally {
    if (myLessonSeq === activeLessonSeq) {
      setBoardPreparation("");
      activeLessonRunning = false;
      if (activeLessonContext?.seq === myLessonSeq) activeLessonContext = null;
    }
  }
}

function lessonStart(chapters, page) {
  if (page <= 1) {
    const intro = chapters.findIndex(chapter => /^(?:[0-9]+[. ):-]+)?(?:introduction|avant-propos)\b/i.test(chapter.title));
    return {index: Math.max(0, intro), firstPage: null};
  }
  const index = chapters.findIndex(chapter => chapter.end >= page);
  if (index < 0) return {index: chapters.length, firstPage: null};
  return {index, firstPage: Math.max(page, chapters[index].start)};
}

async function startLesson() {
  lessonStarting = true;
  noteLessonStartForDailyTime();
  const controller = new AbortController();
  programmePreparation = controller;
  setRoadmapCompact(true);
  try {
    const doc = requireDoc();
    // Owner 2026-12-22: when a course or lesson starts, the summary is hidden; « Sommaire » opens it.
    boardPanel.classList.add("is-guided-board", "board-plan-hidden");
    syncBoardPlanToggle();
    setBoardPreparation(t("Préparation du support de cours…", "Preparing the course material…"), true);
    showPanel("interactiveBoard");
    if (document.fullscreenEnabled && !document.fullscreenElement && navigator.userActivation?.isActive) {
      void boardPanel.requestFullscreen().catch(() => {});
    }
    const sequence = activeLessonSeq;
    const isCurrent = () => doc === state.doc && sequence === activeLessonSeq && !controller.signal.aborted;
    const language = byId("language")?.value || "fr";
    const label = t("Préparation du support de cours…", "Preparing the course material…");
    notice(label);
    processingBar.start(label, "lesson", 10);
    const chapters = await api("/documents/" + doc + "/chapters", {signal: controller.signal});
    const preparation = await api("/documents/" + doc + "/prepare", {data: {language}, signal: controller.signal});
    if (!isCurrent()) return;
    const page = preview ? Number(byId("pageNumber").value) : 1;
    // Only the first requested chapter may use this one-shot consent. Prefetch stays local.
    const allowFirstChapter = byId("remote").checked && remote();
    const guide = {chapters, ...lessonStart(chapters, page), quiz: "", allowFirstChapter, preparedSourceId: preparation.id,
      sourceFigures: preparation.figures, sourceTables: preparation.tables,
      preparedLessons: new Map(), preparedQuizzes: new Map()};
    const ready = await prepareProgramme(guide, doc, language, isCurrent, controller.signal);
    if (!isCurrent()) return;
    guidedLesson = guide;
    const backgroundCurrent = () => guide === guidedLesson && !controller.signal.aborted;
    if (ready) void prepareRemainingChapters(guide, doc, language, backgroundCurrent, controller.signal,
      allowFirstChapter ? guide.index + 1 : null);
    await teachChapter();
  } catch (error) {
    if (controller.signal.aborted) {
      processingBar.stop();
      notice(t("Préparation arrêtée. Les chapitres prêts sont conservés.", "Preparation stopped. Completed chapters are saved."));
      showPanel("tutor");
    } else {
      showPanel("tutor");
      throw error;
    }
  } finally {
    if (programmePreparation === controller) programmePreparation = null;
    setBoardPreparation("");
    lessonStarting = false;
  }
}

byId("cancelCoursePreparation").addEventListener("click", () => programmePreparation?.abort());

byId("lesson").addEventListener("click", () => {
  // CL-R8-03: the lesson-start latency is measured from this click to audible sound.
  window.__R8_LESSON_CLICK__ = {atPerfMs: performance.now(), epochMs: Date.now()};
  if (lessonStarting) return;
  if (!state.busy) {
    void run(startLesson);
    return;
  }
  queuedLesson = startLesson;
  notice(t("La leçon démarrera dès que le traitement en cours sera terminé.",
    "The lesson will start as soon as the current task finishes."));
});

async function continueFromCenterScreen() {
  window.enterCourseFocusMode?.();
  dismissReaderQuiz();
  if (guidedLesson) {
    await nextChapter();
    return;
  }
  const resume = preview && savedBoardLesson();
  if (resume?.answer && resume.page >= selectedPage() && resume.page <= preview.pages) {
    const seq = ++activeLessonSeq;
    await displayPage(resume.page);
    if (seq !== activeLessonSeq) return;
    if (await playBoardLesson(resume, resume.page, resume.endPage, resume.scene, resume.step || 0)) {
      await launchEndOfChapterQuiz({start: resume.page, end: resume.endPage || resume.page}, resume.title, seq, null,
                                   resume.preparedQuizId);
    }
    return;
  }
  if (preview && selectedPage() < preview.pages) {
    const myLessonSeq = ++activeLessonSeq;
    activeLessonRunning = true;
    try {
    const nextPage = selectedPage() + 1;
    const matchedCh = courseOutlineChapters.find(ch => nextPage >= ch.start && nextPage <= ch.end);
    const pageTitle = matchedCh?.title || preview.units?.[nextPage - 1]?.title || t("Page " + nextPage, "Page " + nextPage);
    const transitionBrief = buildChapterTransitionBriefing(pageTitle, nextPage, byId("language")?.value || "fr");
    showReaderVisual(null);
    dismissReaderQuiz();
    closeFullscreenVisual({stopAudio: false});
    clearReaderHighlight();
    await displayPage(nextPage);
    if (myLessonSeq !== activeLessonSeq) return;
    scrollReaderToTop();
    // If nextPage is an interactive Knowledge Check unit (e.g. MS Learn page 7), launch the REAL official quiz instead of lecturing!
    if (isKnowledgeCheckUnit(nextPage, pageTitle)) {
      await launchInteractiveKnowledgeCheck(nextPage, pageTitle, {announce: true});
      return;
    }
    const pageChapter = matchedCh
      ? {start: matchedCh.start, end: matchedCh.end, title: pageTitle}
      : {start: nextPage, end: nextPage, title: pageTitle};
    const lang = byId("language")?.value || "fr";
    activeLessonContext = {
      seq: myLessonSeq,
      chapterSpec: pageChapter,
      page: nextPage,
      title: pageTitle,
      language: lang,
      guide: null,
      visual: null,
      isIllustration: false,
      fullSpoken: "",
      quizLaunched: false,
    };
    let audio;
    let boardPlayback;
    let lessonReply = null;
    const continuePrompt = lessonWithBoardPrompt(t("Explique clairement cette partie du cours en mots simples avec un exemple concret.", "Explain this section of the course clearly with a concrete example."));
    const onReply = reply => {
      if (myLessonSeq !== activeLessonSeq) return;
      const fullSpoken = transitionBrief ? `${transitionBrief}\n\n${reply.answer}` : reply.answer;
      if (activeLessonContext && activeLessonContext.seq === myLessonSeq) {
        activeLessonContext.fullSpoken = fullSpoken;
        activeLessonContext.language = reply.language || lang;
      }
      boardPlayback = playBoardLesson({
        title: pageTitle, answer: reply.answer, visual: reply.visual, composition: reply.composition, lessonSegments: reply.lesson_segments, prefix: transitionBrief, language: reply.language || lang,
      }, nextPage);
      audio = boardPlayback ?? playTutorReply({text: fullSpoken, language: reply.language || lang});
    };
    try {
      lessonReply = await sendTutor("lesson", continuePrompt, [nextPage], false, false, false, undefined, false, onReply, undefined, true);
    } catch {
      if (myLessonSeq !== activeLessonSeq) return;
      // Automatic fallback to local AI if online provider fails (502/503/429)
      lessonReply = await sendTutor("lesson", continuePrompt, [nextPage], false, true, false, undefined, false, onReply, undefined, true);
    }
    if (myLessonSeq !== activeLessonSeq) return;
    if (activeLessonContext && activeLessonContext.seq === myLessonSeq && lessonReply?.visual) {
      activeLessonContext.visual = lessonReply.visual;
      activeLessonContext.isIllustration = Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars");
    }
    const completedText = await audio;
    if (boardPlayback && completedText !== true) return;
    if (myLessonSeq !== activeLessonSeq) return;
    rememberExplainedChapter(pageTitle, nextPage, lessonReply);
    if (!boardPlayback && lessonReply?.visual) {
      showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
      if (completedText) {
        await presentFullscreenVisual(lessonReply.visual, {
          isIllustration: Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"),
          language: lessonReply.language || lang,
          autoExplain: true,
        });
        if (myLessonSeq !== activeLessonSeq) return;
        showReaderVisual(lessonReply.visual, Boolean(lessonReply.illustration || lessonReply.visual.kind !== "bars"));
      }
    }
    // Automatically show end-of-chapter mini-quiz after explaining the chapter/page
    await launchEndOfChapterQuiz(pageChapter, pageTitle, myLessonSeq, null);
    } finally {
      if (myLessonSeq === activeLessonSeq) {
        activeLessonRunning = false;
        if (activeLessonContext?.seq === myLessonSeq) activeLessonContext = null;
      }
    }
    return;
  }
  await nextChapter();
}

async function previousStep() {
  if (!state.doc) return;
  showReaderQuiz(null);
  if (guidedLesson?.chapters?.length) {
    if (guidedLesson.index <= 0) {
      notice(t("Vous êtes déjà à la première étape du cours.", "You are already on the first step of the course."));
      return;
    }
    const prevIdx = guidedLesson.index - 1;
    const prevCh = guidedLesson.chapters[prevIdx];
    guidedLesson.index = prevIdx;
    guidedLesson.firstPage = prevCh?.start ?? null;
    guidedLesson.quiz = "";
    if (preview && prevCh?.start) {
      await navigateReaderPage(prevCh.start, {forceTeach: true});
    } else {
      await teachChapter();
    }
    return;
  }
  if (preview) {
    const cur = selectedPage();
    if (cur <= 1) {
      notice(t("Vous êtes déjà à la première étape du cours.", "You are already on the first step of the course."));
      return;
    }
    let targetPage = cur - 1;
    if (courseOutlineChapters.length) {
      const curIdx = courseOutlineChapters.findIndex(ch => cur >= ch.start && cur <= ch.end);
      if (curIdx > 0) {
        const prevStart = courseOutlineChapters[curIdx - 1].start;
        if (prevStart && prevStart < cur) targetPage = prevStart;
      }
    }
    await navigateReaderPage(targetPage, {forceTeach: true});
    return;
  }
  notice(t("Vous êtes déjà à la première étape du cours.", "You are already on the first step of the course."));
}

async function nextChapter() {
  if (!guidedLesson) {
    await sendTutor("next", t("Passons à la prochaine étape.", "Let's move to the next step."));
    return;
  }
  const quiz = state.data?.quizzes.find(item => item.id === guidedLesson.quiz);
  if (quiz && !quiz.result) {
    state.quiz = quiz.id;
    showQuiz(quiz);
    showPanel("quiz");
    return;
  }
  guidedLesson.index++;
  guidedLesson.firstPage = null;
  await teachChapter();
}
byId("prevStep")?.addEventListener("click", () => void previousStep());
bind("next", nextChapter);
bind("continueLesson", nextChapter);
bind("generateSummary", () => generateStudyAid("summary"));
bind("generateMindmap", () => generateStudyAid("mindmap"));
bind("summary", () => sendTutor("summary", t("Fais une fiche de synthèse.", "Create a study summary.")));
bind("createQuiz", () => {
  const scope = selectedScopeInfo("quizScopeList");
  return newQuiz(false, {pages: scope.pages.length ? scope.pages : null});
});
bind("createChapterQuiz", () => newChapterQuiz(Number(byId("quizChapter").value)));
bind("nextChapterQuiz", async () => {
  const index = chapterQuizIds.get(state.quiz);
  if (index !== undefined) await newChapterQuiz(index + 1);
});
bind("createExam", () => {
  const scope = selectedScopeInfo("quizScopeList");
  return newQuiz(true, {pages: scope.pages.length ? scope.pages : null});
});
bind("quizForm", async () => {
  stopExamTimers();
  const submittedId = state.quiz;
  const answers = collectQuizAnswers(byId("quizForm").quizEntries || []);
  await api("/study/" + requireDoc() + "/quizzes/" + submittedId + "/submit", {data: {answers}});
  await loadDashboard();
  const graded = state.data?.quizzes.find(q => q.id === submittedId);
  if (graded?.result) {
    void syncQuizMistakesToSpacedRepetition(graded);
    if (!navigator.webdriver || window.__testAllowAutoQuizVoice) {
      void speakQuizDebrief(graded);
    }
  }
}, "submit");
bind("createCards", async () => {
  const scope = selectedScopeInfo("cardsScopeList");
  const payload = {...context(), count: 4};
  if (scope.pages.length) payload.pages = scope.pages;
  await api("/study/cards", {data: payload, sendRemote: remote()});
  await loadDashboard();
  if (scope.titles.length) {
    notice(t(`✅ Fiches générées sur ${scope.titles.length} chapitre(s) sélectionné(s) !`, `✅ Flashcards generated for ${scope.titles.length} selected chapter(s)!`));
  }
});
for (const [id, format] of [["createPodcast", "podcast"], ["createAudioLesson", "lesson"]]) {
  bind(id, async () => {
    const checked = [...(byId("podcastChapterList")?.querySelectorAll("input:checked") || [])]
      .map(input => quizChapters[Number(input.value)])
      .filter(Boolean);
    const chapters = checked.map(ch => ({start: ch.start, end: ch.end}));
    const chapter_titles = checked.map(ch => ch.title || (t("Pages ", "Pages ") + ch.start + "–" + ch.end));
    await api("/study/podcasts", {
      data: {...context(), format, duration: state.podcastDuration, chapters, chapter_titles},
      sendRemote: remote(),
    });
    await loadDashboard();
  });
}
byId("mic").addEventListener("click", () => dictate(byId("mic"), async text => {
  byId("question").value = text;
  if (byId("autoRead").checked) await sendTutor("question", text);
}));
byId("repeat").addEventListener("click", () => playTutorReply(state.lastSpeech));
byId("stopSpeak").addEventListener("click", stopSpeaking);
byId("stopPodcast").addEventListener("click", stopSpeaking);
document.querySelectorAll("[data-panel]").forEach(item => item.addEventListener("click", () => {
  if (item.dataset.panel === "msLearn" && learnCatalog.platform === "google") {
    setLearnPlatform("microsoft", {reload: false});
    learnCatalog.stale = true;
  }
  // Owner 2026-12-22: an option chosen on the right opens in the large middle area, not in
  // the narrow column under the menu; the document comes back with « Vue document ».
  if (!byId("reader").hidden) readerLayout(false);
  showPanel(item.dataset.panel);
}));
byId("openInteractiveBoard")?.addEventListener("click", () => {
  boardPanel?.classList.remove("is-guided-board", "board-plan-hidden");
  syncBoardPlanToggle();
  showPanel("interactiveBoard");
  byId("boardReturn")?.focus();
});
byId("boardTogglePlanBtn")?.addEventListener("click", () => {
  setBoardPlanVisible(boardPanel?.classList.contains("board-plan-hidden"));
});
byId("boardReturn")?.addEventListener("click", () => {
  programmePreparation?.abort();
  if (byId("boardAudioMount")?.contains(player)) {
    window.ProfesseurBoard?.handleSpeechStop();
    stopSpeaking();
  }
  showPanel("tutor");
  byId("openInteractiveBoard")?.focus();
});
bind("indexDocument", async () => {
  const result = await api("/study/" + requireDoc() + "/index", {data: {}});
  notice(t("Passages indexés", "Passages indexed") + " · " + result.chunks);
});
bind("deleteDocument", async () => {
  if (!confirm(t("Supprimer ce support et ses activités ?", "Delete this source and its activities?"))) return;
  const resumeKey = preference("board-resume:" + requireDoc());
  await api("/documents/" + requireDoc(), {method: "DELETE"});
  for (const cache of [localStorage,sessionStorage]) cache.removeItem(resumeKey);
  learnCatalog.stale = true;
  await loadLibrary("");
});
bind("exportData", async () => {
  const data = await api("/export");
  download(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}), "professeur-ia.json");
});
bind("newProfile", async () => {
  const name = prompt(t("Nom du profil", "Profile name"))?.trim().slice(0, 50);
  if (!name) return;
  const key = freshProfile();
  window.markNewProfileTheme?.(key);
  profiles.push({key, name});
  localStorage.setItem("studyProfiles", JSON.stringify(profiles));
  optionList(byId("profile"), profiles.map(p => [p.key, p.name]), key);
  window.applyProfileTheme?.();
  await changeProfile();
});
// Owner 24 Dec 2026: a profile can be deleted. The main profile cannot. The student must type the
// profile's name to confirm; the server moves its files to a "deleted" folder rather than erasing them.
function syncDeleteProfileButton() {
  const button = byId("deleteProfile");
  if (!button) return;
  const main = !selection();
  button.disabled = main;
  button.title = main ? t("Le profil principal ne peut pas être supprimé.", "The main profile cannot be deleted.")
    : t("Supprime ce profil et toutes ses données d'étude.", "Deletes this profile and all its study data.");
}
bind("deleteProfile", async () => {
  const key = selection();
  const entry = profiles.find(item => item.key === key);
  if (!key || !entry) return;
  const typed = prompt(t(
    `Supprimer le profil « ${entry.name} » ? Ses réponses, sa progression, ses quiz et son historique seront retirés de l'application.\n\nPour confirmer, écris le nom du profil :`,
    `Delete the profile "${entry.name}"? Its answers, progress, quizzes and history will be removed from the app.\n\nTo confirm, type the profile's name:`));
  if (typed === null) return;
  if (typed.trim() !== entry.name.trim()) {
    notice(t("Nom différent : le profil n'a pas été supprimé.", "The name did not match: the profile was not deleted."));
    return;
  }
  await api("/study-profile", {method: "DELETE"});
  for (let index = localStorage.length - 1; index >= 0; index -= 1) {
    const name = localStorage.key(index);
    if (name && (name.startsWith("professeur:" + key + ":") || name === "studyWelcomeProfile_v1:" + key)) localStorage.removeItem(name);
  }
  profiles.splice(profiles.indexOf(entry), 1);
  localStorage.setItem("studyProfiles", JSON.stringify(profiles));
  optionList(byId("profile"), profiles.map(p => [p.key, p.name]), "");
  byId("profile").value = "";
  await changeProfile();
  notice(t(`Profil « ${entry.name} » supprimé.`, `Profile "${entry.name}" deleted.`));
});
async function changeProfile() {
  syncDeleteProfileButton();
  clearTimeout(sessionSaveTimer);
  cachedSessionState = null;
  byId("remote").checked = false;
  localStorage.setItem("studyActive", selection());
  refreshSettings();
  syncConfiguredVoicePill({notify: false});
  await loadLibrary("");
  learnCatalog.stale = true;
  if (!byId("msLearn").hidden) void loadLearnCatalog({page: 1});
  if (!navigator.webdriver || /[?&]welcome=1/.test(location.search)) void openStudentWelcome();
  void loadStudentProfileAnswers();
}
bind("profile", changeProfile, "change");
bind("language", async () => {
  localStorage.setItem("studyLanguage", byId("language").value);
  refreshLanguage();
  const {documents} = await api("/documents");
  optionList(byId("documents"), [["", t("Choisir un support", "Select a source")],
    ...documents.map(doc => [doc.id, doc.name])], state.doc);
  if (!state.doc) byId("sourceMeta").textContent = t("Importez un support pour commencer.", "Import a source to get started.");
  await loadDashboard();
  learnCatalog.stale = true;
  learnCatalog.filtersLocale = "";
  if (!byId("msLearn").hidden) void loadLearnCatalog({page: 1});
}, "change");

const learnCatalog = {
  loaded: false,
  stale: false,
  platform: "microsoft",
  language: "",
  filtersLocale: "",
  page: 1,
  pathUid: "",
  request: null,
  timer: null,
};

function ensureOpenLevelOptions() {
  const select = byId("msLearnLevel");
  if (!select || select.options.length > 1) return;
  optionList(select, [
    ["", t("Tous les niveaux", "All levels")],
    ["Débutant", t("Débutant", "Beginner")],
    ["Intermédiaire", t("Intermédiaire", "Intermediate")],
    ["Avancé", t("Avancé", "Advanced")],
  ], select.value);
}

function setLearnPlatform(platform, {reload = true} = {}) {
  const valid = ["microsoft", "google", "aws", "comptia", "open", "all-open"].includes(platform) ? platform : "microsoft";
  const changed = learnCatalog.platform !== valid;
  learnCatalog.platform = valid;
  learnCatalog.pathUid = "";
  const isMs = valid === "microsoft";
  const isAws = valid === "aws";
  const isComptia = valid === "comptia";

  document.querySelectorAll("#learnPlatformTabs [data-learn-platform]").forEach(btn => {
    const active = btn.dataset.learnPlatform === valid;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });

  const titleEl = byId("msLearnTitle");
  if (titleEl) {
    if (valid === "microsoft") titleEl.textContent = t("Formation Microsoft Learn (100 % gratuit)", "Microsoft Learn Training (Free)");
    else if (valid === "google") titleEl.textContent = t("Formation Google (100 % gratuit)", "Google Training (100% Free)");
    else if (valid === "aws") titleEl.textContent = t("Formation Amazon AWS (100 % gratuit)", "Amazon AWS Training (100% Free)");
    else if (valid === "comptia") titleEl.textContent = t("Formation CompTIA — A+, Network+, Security+, Cloud+, Linux+… (100 % gratuit)", "CompTIA Training — A+, Network+, Security+, Cloud+, Linux+… (100% Free)");
    else if (valid === "open") titleEl.textContent = t("Formations Open Source · Python, MDN, Kubernetes & Git", "Open Source Courses · Python, MDN, Kubernetes & Git");
    else titleEl.textContent = t("Formations Google, AWS, CompTIA & Open Source (100 % gratuit)", "Google, AWS, CompTIA & Open Source Courses (100% Free)");
  }

  if (byId("msLearnRefresh")) byId("msLearnRefresh").hidden = !isMs;
  if (byId("msLearnProductWrap")) byId("msLearnProductWrap").hidden = !isMs;
  if (byId("msLearnRoleWrap")) byId("msLearnRoleWrap").hidden = !isMs;
  if (byId("msLearnChips")) byId("msLearnChips").hidden = !isMs;
  if (byId("awsLearnChips")) byId("awsLearnChips").hidden = !isAws;
  if (byId("comptiaLearnChips")) byId("comptiaLearnChips").hidden = !isComptia;
  if (byId("openLearnChips")) byId("openLearnChips").hidden = isMs || isAws || isComptia;
  if (!isMs) ensureOpenLevelOptions();

  if (changed) {
    byId("msLearnQuery").value = "";
    byId("msLearnKind").value = "all";
    byId("msLearnLevel").value = "";
    if (isMs) {
      byId("msLearnProduct").value = "";
      byId("msLearnRole").value = "";
    }
    document.querySelectorAll("#msLearnChips .ms-chip").forEach((c, i) => c.classList.toggle("is-active", i === 0));
    document.querySelectorAll("#openLearnChips .ms-chip").forEach((c, i) => c.classList.toggle("is-active", i === 0));
    document.querySelectorAll("#awsLearnChips .ms-chip").forEach((c, i) => c.classList.toggle("is-active", i === 0));
    document.querySelectorAll("#comptiaLearnChips .ms-chip").forEach((c, i) => c.classList.toggle("is-active", i === 0));
  }
  const navGoogle = byId("navGoogleLearn");
  const navAws = byId("navAwsLearn");
  const navComptia = byId("navComptiaLearn");
  if (!byId("msLearn").hidden) {
    if (navGoogle) navGoogle.setAttribute("aria-pressed", String(valid === "google"));
    if (navAws) navAws.setAttribute("aria-pressed", String(valid === "aws"));
    if (navComptia) navComptia.setAttribute("aria-pressed", String(valid === "comptia"));
    document.querySelector('[data-panel="msLearn"]')?.setAttribute("aria-pressed", String(!["google", "aws", "comptia"].includes(valid)));
  }
  if (reload) void loadLearnCatalog({page: 1});
  renderExternalProfileBox();
}

const externalProfiles = {loaded: false, microsoft: null, google: null};

function isCourseCompletedExternally(item) {
  if (!item) return false;
  const uid = String(item.uid || "").trim().toLowerCase();
  const title = String(item.title || "").trim().toLowerCase();
  const ms = externalProfiles.microsoft;
  const gg = externalProfiles.google;
  if (ms?.connected) {
    if (uid && (ms.completed_uids || []).includes(uid)) return "Microsoft Learn";
    if (title && (ms.completed_titles || []).some(t => t === title || (t.length >= 12 && (title.includes(t) || t.includes(title))))) {
      return "Microsoft Learn";
    }
  }
  if (gg?.connected && title) {
    if ((gg.completed_titles || []).some(t => t === title || (t.length >= 12 && (title.includes(t) || t.includes(title))))) {
      return gg.source || "Google";
    }
  }
  return false;
}

function renderExternalProfileBox() {
  const box = byId("learnProfileSyncBox");
  if (!box) return;
  const isMs = learnCatalog.platform === "microsoft";
  const isGoogleOrAws = ["google", "aws", "comptia", "all-open"].includes(learnCatalog.platform);
  box.hidden = !isMs && !isGoogleOrAws;
  if (box.hidden) return;

  const msForm = byId("msProfileSyncForm");
  const ggForm = byId("googleProfileSyncForm");
  if (msForm) msForm.hidden = !isMs;
  if (ggForm) ggForm.hidden = isMs;

  const active = isMs ? externalProfiles.microsoft : externalProfiles.google;
  const sumTxt = byId("learnProfileSyncSummaryText");
  const pill = byId("learnProfileSyncPill");
  const result = byId("learnProfileBadgesResult");
  if (sumTxt) {
    sumTxt.textContent = isMs
      ? t("🏅 Mon profil & Mes badges Microsoft Learn", "🏅 My Microsoft Learn Profile & Badges")
      : (learnCatalog.platform === "aws"
        ? t("🏅 Mon profil & Mes badges AWS (Credly / Skill Builder)", "🏅 My AWS Profile & Badges (Credly / Skill Builder)")
        : (learnCatalog.platform === "comptia"
          ? t("🏅 Mon profil & Mes badges CompTIA (Credly)", "🏅 My CompTIA Profile & Badges (Credly)")
          : t("🏅 Mon profil & Mes badges Google / Credly", "🏅 My Google / Credly Profile & Badges")));
  }
  if (pill) {
    if (active?.connected) {
      const countTxt = `${active.badge_count || 0} ${t("badges", "badges")}`
        + (active.certification_count ? ` · ${active.certification_count} ${t("certif.", "certs")}` : "");
      pill.textContent = `✓ ${active.display_name || t("Connecté", "Connected")} (${countTxt})`;
      pill.classList.add("is-connected");
    } else {
      pill.textContent = t("Non connecté", "Not connected");
      pill.classList.remove("is-connected");
    }
  }

  if (isMs) {
    if (byId("msProfileUrl") && !byId("msProfileUrl").value && active?.profile_url) byId("msProfileUrl").value = active.profile_url;
    if (byId("msTranscriptUrl") && !byId("msTranscriptUrl").value && active?.transcript_url) byId("msTranscriptUrl").value = active.transcript_url;
    if (byId("msProfileRefreshBtn")) byId("msProfileRefreshBtn").hidden = !active?.connected;
    if (byId("msProfileDisconnectBtn")) byId("msProfileDisconnectBtn").hidden = !active?.connected;
  } else {
    if (byId("googleProfileUrl") && !byId("googleProfileUrl").value && active?.profile_url) byId("googleProfileUrl").value = active.profile_url;
    if (byId("googleProfileRefreshBtn")) byId("googleProfileRefreshBtn").hidden = !active?.connected;
    if (byId("googleProfileDisconnectBtn")) byId("googleProfileDisconnectBtn").hidden = !active?.connected;
  }

  if (!result) return;
  if (!active?.connected) {
    result.hidden = true;
    result.replaceChildren();
    return;
  }

  const metrics = node("div", undefined, "profile-metrics-row");
  if (active.level) metrics.append(node("span", `${t("Niveau", "Level")} ${active.level}`, "profile-metric-pill"));
  if (active.xp) metrics.append(node("span", `${Number(active.xp).toLocaleString()} XP`, "profile-metric-pill"));
  metrics.append(node("span", `🏅 ${active.badge_count || 0} ${t("badges", "badges")}`, "profile-metric-pill"));
  if (active.certification_count) {
    metrics.append(node("span", `🎓 ${active.certification_count} ${t("certifications", "certifications")}`, "profile-metric-pill"));
  }
  if (active.synced_at) {
    metrics.append(node("span", `${t("Synchro", "Synced")} · ${active.synced_at.slice(0, 16).replace("T", " ")} UTC`, "profile-metric-pill"));
  }

  const frag = document.createDocumentFragment();
  frag.append(metrics);

  if (active.certifications?.length) {
    const certGrid = node("div", undefined, "profile-badges-grid");
    active.certifications.forEach(c => {
      const a = node("a", `🎓 ${c.title}` + (c.earned_at ? ` (${c.earned_at})` : "") + " ↗", "profile-badge-chip profile-cert-chip");
      a.href = c.url || active.profile_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      certGrid.append(a);
    });
    frag.append(certGrid);
  }
  if (active.badges?.length) {
    const bGrid = node("div", undefined, "profile-badges-grid");
    active.badges.slice(0, 40).forEach(b => {
      const a = node("a", `🏅 ${b.title}` + (b.earned_at ? ` · ${b.earned_at}` : ""), "profile-badge-chip");
      a.href = b.url || active.profile_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      bGrid.append(a);
    });
    frag.append(bGrid);
  } else if (!active.certifications?.length) {
    frag.append(node("p", t("Profil connecté. Aucun badge public trouvé pour le moment (vérifiez que vos badges sont publics).", "Profile connected. No public badges found yet."), "profile-sync-note"));
  }

  result.replaceChildren(frag);
  result.hidden = false;
}

async function loadExternalProfiles() {
  try {
    const data = await api("/profiles/badges");
    externalProfiles.microsoft = data?.microsoft || null;
    externalProfiles.google = data?.google || null;
    externalProfiles.loaded = true;
    renderExternalProfileBox();
  } catch {
    renderExternalProfileBox();
  }
}

byId("msProfileSyncForm")?.addEventListener("submit", event => {
  event.preventDefault();
  const profile_url = byId("msProfileUrl")?.value.trim() || "";
  const transcript_url = byId("msTranscriptUrl")?.value.trim() || "";
  const statusEl = byId("learnProfileSyncStatus");
  if (!profile_url && !transcript_url) {
    if (statusEl) statusEl.textContent = t("Saisissez votre profil public ou lien de relevé Microsoft Learn.", "Enter your Microsoft Learn public profile or transcript link.");
    return;
  }
  void run(async () => {
    if (statusEl) statusEl.textContent = t("Synchronisation du profil Microsoft Learn…", "Syncing Microsoft Learn profile…");
    const res = await api("/profiles/microsoft/sync", {
      data: {profile_url, transcript_url, language: byId("language")?.value || "fr"},
    });
    externalProfiles.microsoft = res.microsoft || null;
    renderExternalProfileBox();
    if (statusEl) statusEl.textContent = t("✓ Profil Microsoft Learn synchronisé !", "✓ Microsoft Learn profile synced!");
    if (learnCatalog.loaded) void loadLearnCatalog({page: learnCatalog.page});
  }, t("🏅 Synchronisation Microsoft Learn…", "🏅 Syncing Microsoft Learn…"));
});

byId("msProfileRefreshBtn")?.addEventListener("click", () => {
  byId("msProfileSyncForm")?.requestSubmit();
});
byId("msProfileDisconnectBtn")?.addEventListener("click", () => {
  void run(async () => {
    await api("/profiles/microsoft", {method: "DELETE"});
    externalProfiles.microsoft = null;
    if (byId("msProfileUrl")) byId("msProfileUrl").value = "";
    if (byId("msTranscriptUrl")) byId("msTranscriptUrl").value = "";
    if (byId("learnProfileSyncStatus")) byId("learnProfileSyncStatus").textContent = t("Profil Microsoft Learn déconnecté.", "Microsoft Learn profile disconnected.");
    renderExternalProfileBox();
    if (learnCatalog.loaded) void loadLearnCatalog({page: learnCatalog.page});
  });
});

byId("googleProfileSyncForm")?.addEventListener("submit", event => {
  event.preventDefault();
  const profile_url = byId("googleProfileUrl")?.value.trim() || "";
  const statusEl = byId("learnProfileSyncStatus");
  if (!profile_url) {
    if (statusEl) statusEl.textContent = t("Collez votre URL de profil public Google Skills Boost, g.dev ou Credly.", "Paste your Google Skills Boost, g.dev or Credly public profile URL.");
    return;
  }
  void run(async () => {
    if (statusEl) statusEl.textContent = t("Synchronisation des badges Google…", "Syncing Google badges…");
    const res = await api("/profiles/google/sync", {data: {profile_url}});
    externalProfiles.google = res.google || null;
    renderExternalProfileBox();
    if (statusEl) statusEl.textContent = t("✓ Badges Google synchronisés !", "✓ Google badges synced!");
    if (learnCatalog.loaded) void loadLearnCatalog({page: learnCatalog.page});
  }, t("🏅 Synchronisation du profil Google…", "🏅 Syncing Google profile…"));
});

byId("googleProfileRefreshBtn")?.addEventListener("click", () => {
  byId("googleProfileSyncForm")?.requestSubmit();
});
byId("googleProfileDisconnectBtn")?.addEventListener("click", () => {
  void run(async () => {
    await api("/profiles/google", {method: "DELETE"});
    externalProfiles.google = null;
    if (byId("googleProfileUrl")) byId("googleProfileUrl").value = "";
    if (byId("learnProfileSyncStatus")) byId("learnProfileSyncStatus").textContent = t("Profil Google déconnecté.", "Google profile disconnected.");
    renderExternalProfileBox();
    if (learnCatalog.loaded) void loadLearnCatalog({page: learnCatalog.page});
  });
});

let pendingCourseChoice = null;

function stopCourseVideoPlayer() {
  const iframe = byId("courseVideoIframe");
  const wrap = byId("courseVideoPlayerWrap");
  if (iframe) iframe.src = "about:blank";
  if (wrap) wrap.hidden = true;
}

function playCourseVideo(video) {
  if (!video) return;
  stopCourseVideoPlayer();
  byId("courseModeDialog")?.close();
  if (openYouTubeInApp(video, video.title || "")) {
    const switchBtn = byId("readerYoutubeSwitchAiBtn");
    if (switchBtn) switchBtn.hidden = !pendingCourseChoice?.item;
    notice(t("Lecture YouTube intégrée dans Professeur IA : ", "Playing YouTube inside Professeur IA: ") + (video.title || ""));
    return;
  }
  const wrap = byId("courseVideoPlayerWrap");
  const iframe = byId("courseVideoIframe");
  const ext = byId("courseVideoExtLink");
  if (iframe) iframe.src = video.embed_url;
  if (ext) ext.href = video.url;
  if (wrap) wrap.hidden = false;
  document.querySelectorAll("#courseVideoList .course-video-item").forEach(btn => {
    btn.classList.toggle("is-selected", btn.dataset.videoId === video.id);
  });
}

function openCourseModeDialog(item, videos, trigger) {
  const dialog = byId("courseModeDialog");
  if (!dialog) return void importLearnCourse(item, trigger);
  pendingCourseChoice = {item, videos, trigger};
  stopCourseVideoPlayer();
  byId("courseModeQuestion").textContent = t(
    "Des cours vidéo YouTube existent pour « " + item.title + " ». Souhaitez-vous regarder la vidéo ou suivre le cours interactif avec Professeur IA ?",
    "YouTube video courses are available for \"" + item.title + "\". Would you like to watch the video or follow the interactive course with Professeur IA?"
  );
  const aiBtn = byId("chooseCourseAiBtn");
  if (aiBtn) {
    aiBtn.textContent = item.imported_id
      ? t("🤖 Ouvrir le cours dans Professeur IA", "🤖 Open course in Professeur IA")
      : t("🤖 Suivre le cours avec l’IA", "🤖 Follow course with AI");
  }
  const list = byId("courseVideoList");
  list.replaceChildren(...videos.map((v, idx) => {
    const btn = node("button", undefined, "course-video-item" + (idx === 0 ? " is-selected" : ""));
    btn.type = "button";
    btn.dataset.videoId = v.id;
    const thumb = node("div", undefined, "course-video-thumb");
    const img = document.createElement("img");
    img.src = v.thumbnail;
    img.alt = v.title;
    img.loading = "lazy";
    thumb.append(img);
    if (v.duration) thumb.append(node("span", v.duration, "course-video-dur"));
    btn.append(thumb, node("strong", v.title), node("small", v.channel || "YouTube"));
    btn.addEventListener("click", () => playCourseVideo(v));
    return btn;
  }));
  if (!dialog.open) dialog.showModal();
}

async function handleCourseAction(item, trigger, {forceDialog = false} = {}) {
  const previous = trigger?.textContent;
  if (trigger) {
    trigger.disabled = true;
    trigger.textContent = t("Vérification vidéo…", "Checking video…");
  }
  let videos = [];
  try {
    const providerParam = item.provider || (learnCatalog.platform === "microsoft" ? "microsoft" : learnCatalog.platform);
    const params = new URLSearchParams({
      q: item.title,
      provider: providerParam,
      language: byId("language").value,
    });
    const res = await api("/learn/videos?" + params.toString());
    videos = res.videos || [];
  } catch {
    videos = [];
  } finally {
    if (trigger) {
      trigger.disabled = false;
      trigger.textContent = previous;
    }
  }
  if (videos.length || forceDialog) {
    if (videos.length) {
      openCourseModeDialog(item, videos, trigger);
      return;
    }
    notice(t("Aucune vidéo YouTube trouvée pour ce cours — ouverture directe avec Professeur IA.", "No YouTube video found — opening directly with Professeur IA."));
  }
  if (item.imported_id) {
    await openImportedLearnCourse(item.imported_id, item.title);
  } else {
    await importLearnCourse(item, trigger);
  }
}

function formatLearnDuration(minutes) {
  const total = Math.max(0, Math.round(Number(minutes) || 0));
  if (!total) return "";
  if (total < 60) return total + " min";
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return rest ? hours + " h " + String(rest).padStart(2, "0") : hours + " h";
}

function populateLearnFilters(filters, locale) {
  if (!filters || learnCatalog.filtersLocale === locale) return;
  learnCatalog.filtersLocale = locale;
  const fill = (id, allLabel, rows) => {
    const select = byId(id);
    const current = select.value;
    optionList(select, [["", allLabel], ...rows.map(r => [r.id, r.name + " (" + r.count + ")"])], current);
  };
  fill("msLearnProduct", t("Tous les produits", "All products"), filters.products || []);
  fill("msLearnLevel", t("Tous les niveaux", "All levels"), filters.levels || []);
  fill("msLearnRole", t("Tous les rôles", "All roles"), filters.roles || []);
}

async function openImportedLearnCourse(docId, title) {
  await run(async () => {
    byId("documents").value = docId;
    await loadDocument();
    readerLayout(true);
    showPanel("tutor");
    notice(t("Formation ouverte · ", "Training opened · ") + title);
  });
}

async function importLearnCourse(item, trigger) {
  await run(async () => {
    const previous = trigger?.textContent;
    if (trigger) {
      trigger.disabled = true;
      trigger.textContent = t("Importation…", "Importing…");
    }
    const providerLabel = item.provider_name || "Microsoft Learn";
    notice(t("Import de la formation " + providerLabel + " en cours : ", "Importing " + providerLabel + " course: ") + item.title);
    try {
      const result = await api("/links", {
        data: {url: item.url, authorized: true, language: byId("language").value}
      });
      learnCatalog.stale = true;
      await loadLibrary(result.id);
      readerLayout(true);
      showPanel("tutor");
      const summary = t(
        "Formation importée · " + result.name + " (" + result.pages + " unités).",
        "Course imported · " + result.name + " (" + result.pages + " units)."
      );
      notice([summary, ...(result.warnings || [])].join(" "));
    } finally {
      if (trigger) {
        trigger.disabled = false;
        trigger.textContent = previous;
      }
    }
  });
}

function renderLearnCatalog(payload) {
  const status = byId("msLearnStatus");
  const meta = byId("msLearnMeta");
  const grid = byId("msLearnGrid");
  const pager = byId("msLearnPager");
  const banner = byId("msLearnPathBanner");

  if (payload.filters) populateLearnFilters(payload.filters, payload.locale);
  if (learnCatalog.platform === "microsoft") {
    meta.textContent = t(
      payload.catalog_total.toLocaleString("fr-FR") + " formations gratuites en français ("
        + payload.paths_total.toLocaleString("fr-FR") + " parcours · "
        + payload.modules_total.toLocaleString("fr-FR") + " modules)"
        + (payload.stale ? " · mode cache hors ligne" : ""),
      payload.catalog_total.toLocaleString("en-US") + " free courses ("
        + payload.paths_total.toLocaleString("en-US") + " learning paths · "
        + payload.modules_total.toLocaleString("en-US") + " modules)"
        + (payload.stale ? " · offline cache" : "")
    );
  } else {
    const scopeCount = learnCatalog.platform === "google"
      ? (payload.google_total || payload.total)
      : learnCatalog.platform === "aws"
        ? (payload.aws_total || payload.total)
        : learnCatalog.platform === "comptia"
          ? (payload.comptia_total || payload.total)
          : learnCatalog.platform === "open"
            ? (payload.open_total || payload.total)
            : payload.catalog_total;
    const scopeName = learnCatalog.platform === "google"
      ? t("formations officielles Google gratuites (IA, Machine Learning, Web.dev, Rédaction tech)", "official free Google courses (AI, ML, Web.dev, Tech Writing)")
      : learnCatalog.platform === "aws"
        ? t("formations officielles Amazon AWS gratuites en français (Cloud Practitioner, EC2, S3, IAM, Lambda, Bedrock…)", "official free Amazon AWS courses (Cloud Practitioner, EC2, S3, IAM, Lambda, Bedrock…)")
        : learnCatalog.platform === "comptia"
          ? t("cours complets CompTIA gratuits alignés sur les objectifs officiels (A+, Network+, Security+, Cloud+, Linux+, CySA+, PenTest+…)", "free structured CompTIA exam courses (A+, Network+, Security+, Cloud+, Linux+, CySA+, PenTest+…)")
          : learnCatalog.platform === "open"
            ? t("formations open-source gratuites en français (Python, MDN Web, Kubernetes, Pro Git)", "free open-source courses (Python, MDN Web, Kubernetes, Pro Git)")
            : t("formations gratuites Google, AWS, CompTIA & Open Source — import multi-chapitres en 1 clic", "verified free Google, AWS, CompTIA & Open Source courses — 1-click multi-chapter import");
    meta.textContent = scopeCount.toLocaleString(byId("language").value === "en" ? "en-US" : "fr-FR") + " " + scopeName;
  }

  if (payload.selected_path) {
    banner.hidden = false;
    const back = button(t("◀ Retour au catalogue", "◀ Back to catalog"), () => {
      learnCatalog.pathUid = "";
      void loadLearnCatalog({page: 1});
    });
    const importPath = button(t("Importer tout le parcours", "Import full path"), () => {
      void importLearnCourse(payload.selected_path, importPath);
    });
    importPath.classList.add("primary");
    const info = node("div");
    info.append(
      node("strong", t("Modules du parcours : ", "Modules in path: ") + payload.selected_path.title)
    );
    const controls = node("div", undefined, "actions");
    controls.append(back, importPath);
    banner.replaceChildren(info, controls);
  } else {
    banner.hidden = true;
    banner.replaceChildren();
  }

  status.textContent = payload.total
    ? t(
        payload.total.toLocaleString("fr-FR") + " formation(s) trouvée(s) · Page " + payload.page + " / " + payload.pages,
        payload.total.toLocaleString("en-US") + " course(s) found · Page " + payload.page + " / " + payload.pages
      )
    : t("Aucune formation ne correspond à cette recherche. Essaie un autre mot-clé ou réinitialise les filtres.",
        "No courses match your search. Try another keyword or clear filters.");

  if (!payload.items.length) {
    grid.replaceChildren();
    pager.hidden = true;
    return;
  }

  grid.replaceChildren(...payload.items.map(item => {
    const card = node("article", undefined, "ms-card" + (item.imported_id ? " is-imported" : ""));
    const badges = node("div", undefined, "ms-card-badges");
    if (item.provider_name) {
      badges.append(node("span", item.provider_name, "ms-badge ms-badge-provider"));
    }
    const extDone = isCourseCompletedExternally(item);
    if (extDone) {
      badges.append(node("span", "✓ " + t("Badge obtenu", "Badge earned"), "ms-badge ms-badge-completed"));
    }
    badges.append(
      node("span",
        item.kind === "course" ? t("Cours certif.", "Cert. course")
          : item.kind === "path" ? t("Parcours", "Learning path") : "Module",
        "ms-badge " + (item.kind === "course" ? "ms-badge-course" : item.kind === "path" ? "ms-badge-path" : "ms-badge-module")),
      node("span", t("Gratuit", "Free"), "ms-badge ms-badge-free")
    );
    if (item.levels?.[0]) badges.append(node("span", item.levels[0], "ms-badge"));
    const duration = formatLearnDuration(item.duration);
    if (duration) badges.append(node("span", duration, "ms-badge"));
    if (item.children > 0) {
      badges.append(node("span",
        item.kind === "course"
          ? item.children + " " + t("parcours", "paths")
          : item.kind === "path"
            ? item.children + " " + t("modules", "modules")
            : item.children + " " + t("unités", "units"),
        "ms-badge"));
    }

    const title = node("h3", item.title);
    const summary = node("p", item.summary || t("Formation officielle gratuite Microsoft Learn.", "Official free Microsoft Learn training."), "ms-card-summary");

    const tags = node("div", undefined, "ms-card-tags");
    [...(item.products || []), ...(item.roles || [])].slice(0, 4).forEach(label => {
      tags.append(node("span", label, "ms-tag"));
    });

    const actions = node("div", undefined, "ms-card-actions");
    if (item.imported_id) {
      const openBtn = button(t("✓ Ouvrir dans Professeur IA", "✓ Open in Professeur IA"), () => {
        void openImportedLearnCourse(item.imported_id, item.title);
      });
      openBtn.classList.add("ms-open-imported");
      actions.append(openBtn);
    } else {
      const importBtn = button(t("Importer et étudier", "Import & study"), () => {
        void handleCourseAction(item, importBtn);
      });
      importBtn.classList.add("primary");
      actions.append(importBtn);
    }
    const videoBtn = button(t("▶ Vidéo / IA", "▶ Video / AI"), () => {
      void handleCourseAction(item, videoBtn, {forceDialog: true});
    });
    actions.append(videoBtn);
    if ((item.kind === "path" || item.kind === "course") && item.module_count > 0 && !learnCatalog.pathUid) {
      const drillLabel = item.kind === "course" ? t("Parcours", "Paths") : t("Modules", "Modules");
      actions.append(button(drillLabel + " (" + item.module_count + ")", () => {
        learnCatalog.pathUid = item.uid;
        void loadLearnCatalog({page: 1});
      }));
    }
    const extLabel = learnCatalog.platform === "microsoft"
      ? t("🏅 Valider sur Microsoft Learn ↗", "🏅 Validate on Microsoft Learn ↗")
      : (item.provider === "google"
        ? t("🏅 Valider sur Google ↗", "🏅 Validate on Google ↗")
        : (item.provider === "aws"
          ? t("🏅 Guide officiel AWS ↗", "🏅 Official AWS Guide ↗")
          : (item.provider === "comptia"
            ? t("🏅 Objectifs officiels CompTIA ↗", "🏅 Official CompTIA Objectives ↗")
            : (item.provider_name || "Microsoft Learn") + " ↗")));
    const ext = node("a", extLabel, "ms-card-link");
    ext.href = item.official_url || item.url;
    ext.target = "_blank";
    ext.rel = "noopener noreferrer";
    actions.append(ext);

    card.append(badges, title, summary);
    if (tags.children.length) card.append(tags);
    card.append(actions);
    return card;
  }));

  if (payload.pages > 1) {
    pager.hidden = false;
    const prev = button(t("◀ Précédent", "◀ Previous"), () => void loadLearnCatalog({page: payload.page - 1}));
    prev.disabled = payload.page <= 1;
    const next = button(t("Suivant ▶", "Next ▶"), () => void loadLearnCatalog({page: payload.page + 1}));
    next.disabled = payload.page >= payload.pages;
    const info = node("span", t("Page " + payload.page + " / " + payload.pages, "Page " + payload.page + " / " + payload.pages));
    pager.replaceChildren(prev, info, next);
  } else {
    pager.hidden = true;
    pager.replaceChildren();
  }
}

async function loadLearnCatalog({page = learnCatalog.page, refresh = false} = {}) {
  learnCatalog.request?.abort();
  const controller = new AbortController();
  learnCatalog.request = controller;
  learnCatalog.page = Math.max(1, page);
  const language = byId("language").value;
  const isMs = learnCatalog.platform === "microsoft";
  let endpoint;
  if (isMs) {
    const params = new URLSearchParams({
      language,
      q: byId("msLearnQuery").value.trim(),
      kind: byId("msLearnKind").value || "all",
      product: byId("msLearnProduct").value || "",
      role: byId("msLearnRole").value || "",
      level: byId("msLearnLevel").value || "",
      path_uid: learnCatalog.pathUid || "",
      page: String(learnCatalog.page),
      page_size: "24",
      refresh: refresh ? "true" : "false",
    });
    endpoint = "/learn/catalog?" + params.toString();
    byId("msLearnStatus").textContent = refresh
      ? t("Actualisation du catalogue Microsoft Learn…", "Refreshing Microsoft Learn catalog…")
      : t("Chargement des formations gratuites Microsoft Learn…", "Loading free Microsoft Learn courses…");
  } else {
    const providerParam = learnCatalog.platform === "all-open" ? "all" : learnCatalog.platform;
    const openKind = byId("msLearnKind").value || "all";
    const params = new URLSearchParams({
      provider: providerParam,
      q: byId("msLearnQuery").value.trim(),
      kind: openKind === "course" ? "path" : openKind,
      level: byId("msLearnLevel").value || "",
      page: String(learnCatalog.page),
      page_size: "24",
    });
    endpoint = "/learn/open-courses?" + params.toString();
    byId("msLearnStatus").textContent = t("Chargement des formations gratuites…", "Loading free courses…");
  }
  try {
    const payload = await api(endpoint, {signal: controller.signal});
    if (controller.signal.aborted) return;
    learnCatalog.loaded = true;
    learnCatalog.stale = false;
    learnCatalog.language = language;
    renderLearnCatalog(payload);
  } catch (error) {
    if (controller.signal.aborted) return;
    byId("msLearnStatus").textContent = error.message;
  }
}

async function ensureLearnCatalog() {
  if (!externalProfiles.loaded) void loadExternalProfiles();
  renderExternalProfileBox();
  if (!learnCatalog.loaded || learnCatalog.stale || learnCatalog.language !== byId("language").value) {
    await loadLearnCatalog({page: learnCatalog.stale ? learnCatalog.page : 1});
  }
}

byId("openMsLearn")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  if (learnCatalog.platform !== "microsoft") setLearnPlatform("microsoft", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});
byId("openGoogleLearn")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  setLearnPlatform("google", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});
byId("navGoogleLearn")?.addEventListener("click", () => {
  setLearnPlatform("google", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
});
byId("openAwsLearn")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  setLearnPlatform("aws", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});
byId("navAwsLearn")?.addEventListener("click", () => {
  setLearnPlatform("aws", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
});
byId("openComptiaLearn")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  setLearnPlatform("comptia", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});
byId("navComptiaLearn")?.addEventListener("click", () => {
  setLearnPlatform("comptia", {reload: false});
  learnCatalog.stale = true;
  showPanel("msLearn");
});
byId("openUdemyLearn")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  showPanel("udemyPane");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});
byId("openServiceNow")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  showPanel("servicenowPane");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});

const snowState = {loaded: false, configured: false, instance: "", selected: new Set()};

function renderServiceNowTracks(tracks) {
  const grid = byId("snowTracksGrid");
  if (!grid) return;
  grid.replaceChildren(...(tracks || []).map(track => {
    const card = node("article", undefined, "ms-card");
    const badges = node("div", undefined, "ms-card-badges");
    badges.append(
      node("span", "ServiceNow", "ms-badge ms-badge-provider"),
      node("span", track.tag || "Formation", "ms-badge ms-badge-path"),
      node("span", track.level || "Débutant", "ms-badge")
    );
    const title = node("h3", track.title);
    const summary = node("p", track.summary, "ms-card-summary");
    const actions = node("div", undefined, "ms-card-actions");
    const vidBtn = button(t("▶ Vidéo YouTube", "▶ YouTube Video"), () => {
      void handleCourseAction({
        title: track.video_query || track.title,
        provider: "servicenow",
        url: track.url,
        externalOnly: true,
      }, vidBtn, {forceDialog: true});
    });
    vidBtn.classList.add("primary");
    const ext = node("a", t("Portail officiel ↗", "Official portal ↗"), "ms-card-link");
    ext.href = track.url;
    ext.target = "_blank";
    ext.rel = "noopener noreferrer";
    actions.append(vidBtn, ext);
    card.append(badges, title, summary, actions);
    return card;
  }));
}

function updateSnowImportButton() {
  const btn = byId("snowImportSelectedBtn");
  if (!btn) return;
  const count = snowState.selected.size;
  btn.hidden = count === 0;
  btn.textContent = t("Importer la sélection (" + count + ")", "Import selected (" + count + ")");
}

async function importServiceNowArticles(sysIds, title = "") {
  await run(async () => {
    const result = await api("/servicenow/import", {data: {sys_ids: sysIds, title}});
    snowState.selected.clear();
    updateSnowImportButton();
    await loadLibrary(result.id);
    readerLayout(true);
    showPanel("tutor");
    notice(t(
      "ServiceNow importé · " + result.name + " (" + result.pages + " article(s)).",
      "ServiceNow imported · " + result.name + " (" + result.pages + " article(s))."
    ));
  });
}

async function loadServiceNowKb() {
  const statusEl = byId("snowKbStatus");
  const grid = byId("snowKbGrid");
  if (!statusEl || !grid) return;
  const q = byId("snowKbQuery")?.value.trim() || "";
  statusEl.textContent = t("Interrogation de votre instance ServiceNow…", "Querying your ServiceNow instance…");
  try {
    const res = await api("/servicenow/kb?q=" + encodeURIComponent(q) + "&limit=24");
    snowState.selected.clear();
    updateSnowImportButton();
    statusEl.textContent = res.total
      ? t(res.total + " article(s) Knowledge Base trouvés sur " + res.instance, res.total + " KB article(s) found on " + res.instance)
      : t("Aucun article publié trouvé pour cette recherche.", "No published articles matched this query.");
    grid.replaceChildren(...(res.items || []).map(item => {
      const card = node("article", undefined, "ms-card");
      const badges = node("div", undefined, "ms-card-badges");
      if (item.number) badges.append(node("span", item.number, "ms-badge ms-badge-provider"));
      if (item.knowledge_base) badges.append(node("span", item.knowledge_base, "ms-badge"));
      if (item.category) badges.append(node("span", item.category, "ms-badge"));
      const title = node("h3", item.title);
      const actions = node("div", undefined, "ms-card-actions");
      const checkLabel = node("label", undefined, "snow-kb-check");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.addEventListener("change", () => {
        if (cb.checked) snowState.selected.add(item.sys_id);
        else snowState.selected.delete(item.sys_id);
        updateSnowImportButton();
      });
      checkLabel.append(cb, document.createTextNode(t("Sélectionner", "Select")));
      const impBtn = button(t("Importer", "Import"), () => void importServiceNowArticles([item.sys_id]));
      impBtn.classList.add("primary");
      const ext = node("a", "KB ↗", "ms-card-link");
      ext.href = item.url;
      ext.target = "_blank";
      ext.rel = "noopener noreferrer";
      actions.append(checkLabel, impBtn, ext);
      card.append(badges, title, actions);
      return card;
    }));
  } catch (error) {
    statusEl.textContent = error.message;
    grid.replaceChildren();
  }
}

async function ensureServiceNowPanel() {
  const status = await api("/servicenow/status");
  snowState.loaded = true;
  snowState.configured = Boolean(status.configured);
  snowState.instance = status.instance || "";
  renderServiceNowTracks(status.tracks || []);
  const badge = byId("snowConnBadge");
  const discBtn = byId("snowDisconnectBtn");
  const kbBox = byId("snowKbBox");
  if (badge) {
    badge.textContent = status.configured
      ? t("✓ Connecté : ", "✓ Connected: ") + status.instance
      : t("Non connecté", "Not connected");
    badge.classList.toggle("ms-badge-free", Boolean(status.configured));
  }
  if (discBtn) discBtn.hidden = !status.configured;
  if (kbBox) kbBox.hidden = !status.configured;
  if (status.instance && byId("snowInstance") && !byId("snowInstance").value) byId("snowInstance").value = status.instance;
  if (status.username && byId("snowUsername") && !byId("snowUsername").value) byId("snowUsername").value = status.username;
  if (status.auth_mode && byId("snowAuthMode")) {
    byId("snowAuthMode").value = status.auth_mode;
    if (byId("snowUserWrap")) byId("snowUserWrap").hidden = status.auth_mode !== "basic";
  }
  if (status.configured) void loadServiceNowKb();
}

byId("snowAuthMode")?.addEventListener("change", () => {
  const mode = byId("snowAuthMode").value;
  if (byId("snowUserWrap")) byId("snowUserWrap").hidden = mode !== "basic";
  if (byId("snowSecretLabel")) {
    byId("snowSecretLabel").textContent = mode === "apikey"
      ? t("Clé API ServiceNow (x-sn-apikey)", "ServiceNow API Key (x-sn-apikey)")
      : mode === "bearer"
        ? t("Token OAuth2 (Bearer)", "OAuth2 Bearer token")
        : t("Mot de passe ServiceNow", "ServiceNow password");
  }
});

bind("snowConfigForm", async () => {
  const statusEl = byId("snowConfigStatus");
  notice("");
  statusEl.textContent = t("Test de connexion à ServiceNow…", "Testing ServiceNow connection…");
  try {
    const res = await api("/servicenow/config", {
      data: {
        instance: byId("snowInstance").value.trim(),
        auth_mode: byId("snowAuthMode").value,
        username: byId("snowUsername").value.trim() || "admin",
        secret: byId("snowSecret").value,
      },
    });
    byId("snowSecret").value = "";
    statusEl.textContent = t("✓ Connecté à ", "✓ Connected to ") + res.instance;
    await ensureServiceNowPanel();
  } catch (error) {
    statusEl.textContent = error.message;
    throw error;
  }
}, "submit");

byId("snowDisconnectBtn")?.addEventListener("click", () => run(async () => {
  await api("/servicenow/config", {method: "DELETE"});
  byId("snowConfigStatus").textContent = t("Instance déconnectée.", "Instance disconnected.");
  byId("snowKbGrid")?.replaceChildren();
  await ensureServiceNowPanel();
}));

bind("snowKbSearchForm", () => loadServiceNowKb(), "submit");
byId("snowImportSelectedBtn")?.addEventListener("click", () => {
  if (snowState.selected.size) void importServiceNowArticles([...snowState.selected]);
});

/* ───────────────────────── NOVASAVO (COURS GRATUITS & CERTIFICATS) ───────────────────────── */
byId("openNovaSavo")?.addEventListener("click", () => {
  if (document.querySelector("main")?.classList.contains("right-collapsed")) byId("toggleRightPanel")?.click();
  showPanel("novasavoPane");
  document.querySelector(".classroom")?.scrollIntoView({behavior: "smooth", block: "start"});
});

const novaSavoState = {loaded: false, configured: false, email: ""};

function renderNovaSavoCatalog(data) {
  const grid = byId("novasavoCatalogGrid");
  const status = byId("novasavoCatalogStatus");
  if (!grid) return;
  const items = data?.items || [];
  if (status) {
    status.textContent = items.length
      ? (items.length + t(" formation(s) NovaSavo trouvée(s)", " NovaSavo course(s) found")
          + (data?.source === "live" ? t(" (catalogue en direct)", " (live catalog)") : t(" (sélection populaire)", " (popular selection)")))
      : t("Aucun cours NovaSavo trouvé pour cette recherche.", "No NovaSavo courses found for this query.");
  }
  grid.replaceChildren(...items.map(item => {
    const card = node("article", undefined, "ms-card");
    const badges = node("div", undefined, "ms-card-badges");
    badges.append(
      node("span", item.category || "NovaSavo", "ms-badge"),
      node("span", t("Gratuit · Certificat", "Free · Certificate"), "ms-badge is-level")
    );
    const title = node("h3", item.title || item.slug);
    const summary = node("p", item.summary || "");
    const actions = node("div", undefined, "ms-card-actions");
    const importBtn = node("button", t("Importer dans Professeur IA", "Import into Professeur IA"), "primary");
    importBtn.type = "button";
    importBtn.addEventListener("click", () => void importNovaSavoCourse(item.url, importBtn));
    const link = node("a", t("Ouvrir sur NovaSavo ↗", "Open on NovaSavo ↗"), "ms-card-link");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    actions.append(importBtn, link);
    card.append(badges, title, summary, actions);
    return card;
  }));
}

function renderNovaSavoCertificates(data) {
  const box = byId("novasavoCertBox");
  const list = byId("novasavoCertList");
  const status = byId("novasavoCertStatus");
  if (!box || !list) return;
  box.hidden = !data?.connected;
  const certs = data?.certificates || [];
  if (status) {
    status.textContent = certs.length
      ? certs.length + t(" certificat(s) synchronisé(s) depuis votre compte NovaSavo.", " certificate(s) synced from your NovaSavo account.")
      : t("Aucun certificat obtenu pour l’instant. Passez l’examen officiel sur NovaSavo après votre étude ici, puis cliquez sur Actualiser.",
          "No certificates earned yet. Complete the official exam on NovaSavo after studying here, then click Refresh.");
  }
  list.replaceChildren(...certs.map(cert => {
    const card = node("article", undefined, "ms-card");
    card.append(node("h3", cert.title || t("Certificat NovaSavo", "NovaSavo Certificate")));
    const actions = node("div", undefined, "ms-card-actions");
    const dl = node("a", t("Télécharger / Voir le certificat ↗", "Download / View certificate ↗"), "ms-card-link");
    dl.href = cert.download_url || cert.url;
    dl.target = "_blank";
    dl.rel = "noopener noreferrer";
    actions.append(dl);
    card.append(actions);
    return card;
  }));
}

async function loadNovaSavoCatalog(query = "") {
  const status = byId("novasavoCatalogStatus");
  if (status) status.textContent = t("Recherche sur NovaSavo…", "Searching NovaSavo…");
  const data = await api("/novasavo/catalog?q=" + encodeURIComponent(query));
  renderNovaSavoCatalog(data);
}

async function loadNovaSavoCertificates() {
  const status = byId("novasavoCertStatus");
  if (status) status.textContent = t("Synchronisation des certificats NovaSavo…", "Syncing NovaSavo certificates…");
  try {
    const data = await api("/novasavo/certificates");
    renderNovaSavoCertificates(data);
  } catch (error) {
    if (status) status.textContent = error.message;
  }
}

async function importNovaSavoCourse(url, triggerBtn = null) {
  if (!url) return;
  if (triggerBtn) triggerBtn.disabled = true;
  const status = byId("novasavoCatalogStatus");
  if (status) status.textContent = t("Import du cours NovaSavo en cours…", "Importing NovaSavo course…");
  const doImport = async () => {
    const saved = await api("/novasavo/import", {data: {url}});
    await loadLibrary(saved.id);
    showPanel("tutor");
    readerLayout(true);
    notice(t("Cours NovaSavo importé : ", "NovaSavo course imported: ") + saved.name);
    if (status) status.textContent = t("✓ Importé : ", "✓ Imported: ") + saved.name;
  };
  try {
    if (state.busy) await doImport();
    else await run(doImport);
  } catch (error) {
    if (status) status.textContent = error.message;
    notice(error.message);
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}

async function ensureNovaSavoPanel() {
  try {
    const st = await api("/novasavo/status");
    novaSavoState.configured = Boolean(st.configured);
    novaSavoState.email = st.email || "";
    const badge = byId("novasavoConnBadge");
    if (badge) {
      badge.textContent = st.configured
        ? t("✓ Connecté : ", "✓ Connected: ") + st.email
        : t("Non connecté", "Not connected");
    }
    if (byId("novasavoEmail") && st.email && !byId("novasavoEmail").value) {
      byId("novasavoEmail").value = st.email;
    }
    if (byId("novasavoDisconnectBtn")) byId("novasavoDisconnectBtn").hidden = !st.configured;
    if (byId("novasavoRefreshCertsBtn")) byId("novasavoRefreshCertsBtn").hidden = !st.configured;
    if (st.configured) void loadNovaSavoCertificates();
    else if (byId("novasavoCertBox")) byId("novasavoCertBox").hidden = true;
    if (!novaSavoState.loaded) {
      novaSavoState.loaded = true;
      await loadNovaSavoCatalog("");
    }
  } catch (error) {
    const status = byId("novasavoCatalogStatus");
    if (status) status.textContent = error.message;
  }
}

bind("novasavoConfigForm", async () => {
  const statusEl = byId("novasavoConfigStatus");
  statusEl.textContent = t("Connexion à NovaSavo…", "Signing in to NovaSavo…");
  try {
    const email = byId("novasavoEmail").value.trim();
    const password = byId("novasavoPassword").value;
    const res = await api("/novasavo/config", {data: {email, password}});
    byId("novasavoPassword").value = "";
    statusEl.textContent = t("✓ Connecté : ", "✓ Connected: ") + res.email;
    await ensureNovaSavoPanel();
  } catch (error) {
    statusEl.textContent = error.message;
    throw error;
  }
}, "submit");

byId("novasavoDisconnectBtn")?.addEventListener("click", () => run(async () => {
  await api("/novasavo/config", {method: "DELETE"});
  byId("novasavoConfigStatus").textContent = t("Compte NovaSavo déconnecté.", "NovaSavo account disconnected.");
  byId("novasavoCertList")?.replaceChildren();
  await ensureNovaSavoPanel();
}));
byId("novasavoRefreshCertsBtn")?.addEventListener("click", () => void loadNovaSavoCertificates());
bind("novasavoSearchForm", () => loadNovaSavoCatalog(byId("novasavoQuery").value.trim()), "submit");
byId("novasavoUrlForm")?.addEventListener("submit", event => {
  event.preventDefault();
  const input = byId("novasavoCourseUrl");
  const url = input?.value.trim() || "";
  if (!url) return;
  const btn = event.currentTarget.querySelector('button[type="submit"]');
  void importNovaSavoCourse(url, btn).then(() => {
    if (input) input.value = "";
  });
});

byId("closeCourseMode")?.addEventListener("click", () => {
  stopCourseVideoPlayer();
  byId("courseModeDialog")?.close();
});
byId("courseModeDialog")?.addEventListener("close", () => stopCourseVideoPlayer());
byId("readerYoutubeSwitchAiBtn")?.addEventListener("click", () => {
  closeYouTubeInApp();
  const choice = pendingCourseChoice;
  pendingCourseChoice = null;
  if (choice?.item) void importLearnCourse(choice.item, choice.trigger);
});
byId("chooseCourseVideoBtn")?.addEventListener("click", () => {
  if (pendingCourseChoice?.videos?.length) playCourseVideo(pendingCourseChoice.videos[0]);
});
byId("pinCourseVideoToPageBtn")?.addEventListener("click", () => {
  if (pendingCourseChoice?.videos?.length) playCourseVideo(pendingCourseChoice.videos[0]);
});
const proceedCourseWithAi = async () => {
  const choice = pendingCourseChoice;
  stopCourseVideoPlayer();
  byId("courseModeDialog")?.close();
  if (!choice) return;
  if (choice.item.externalOnly) {
    window.open(choice.item.url, "_blank", "noopener,noreferrer");
    return;
  }
  if (choice.item.imported_id) {
    await openImportedLearnCourse(choice.item.imported_id, choice.item.title);
  } else {
    await importLearnCourse(choice.item, choice.trigger);
  }
};
byId("chooseCourseAiBtn")?.addEventListener("click", () => void proceedCourseWithAi());
byId("switchToAiCourseBtn")?.addEventListener("click", () => void proceedCourseWithAi());

bind("udemyImportForm", async () => {
  const title = byId("udemyCourseTitle").value.trim();
  const chapter = byId("udemyChapterTitle").value.trim();
  const transcript = byId("udemyTranscript").value.trim();
  const courseUrl = byId("udemyCourseUrl").value.trim();
  const appendDoc = byId("udemyAppendDoc").value.trim();
  const statusEl = byId("udemyStatus");
  statusEl.textContent = t("Import du cours Udemy en cours…", "Importing Udemy course…");
  const result = await api("/udemy/import", {
    data: {
      title: title || (byId("udemyAppendDoc").selectedOptions[0]?.textContent || "Cours Udemy"),
      chapter_title: chapter,
      transcript,
      course_url: courseUrl,
      append_document_id: appendDoc,
    },
  });
  byId("udemyTranscript").value = "";
  byId("udemyChapterTitle").value = "";
  statusEl.textContent = t("Cours Udemy importé !", "Udemy course imported!");
  await loadLibrary(result.id);
  readerLayout(true);
  showPanel("tutor");
  notice(t(
    "Cours Udemy prêt · " + result.name + " (" + result.pages + " chapitre(s)).",
    "Udemy course ready · " + result.name + " (" + result.pages + " chapter(s))."
  ));
}, "submit");

byId("udemyAppendDoc")?.addEventListener("change", () => {
  const sel = byId("udemyAppendDoc");
  const titleInput = byId("udemyCourseTitle");
  if (sel.value && !titleInput.value.trim()) {
    titleInput.value = sel.selectedOptions[0]?.textContent || "";
  }
});

bind("udemyFileForm", async () => {
  const file = byId("udemyFile").files[0];
  if (!file) return;
  let result;
  if (/\.txt$/i.test(file.name)) {
    const transcript = (await file.text()).trim();
    result = await api("/udemy/import", {
      data: {
        title: file.name.replace(/\.txt$/i, "") || "Cours Udemy",
        transcript,
      },
    });
  } else {
    const form = new FormData();
    form.append("file", file);
    form.append("language", byId("language").value);
    result = await api("/upload", {data: form});
  }
  byId("udemyFileForm").reset();
  await loadLibrary(result.id);
  readerLayout(true);
  showPanel("tutor");
  notice(t("Fichier Udemy importé · ", "Udemy file imported · ") + result.name);
}, "submit");
document.querySelectorAll("#learnPlatformTabs [data-learn-platform]").forEach(tab => {
  tab.addEventListener("click", () => {
    setLearnPlatform(tab.dataset.learnPlatform || "microsoft", {reload: true});
  });
});
document.querySelectorAll("#openLearnChips [data-open-topic]").forEach(chip => {
  chip.addEventListener("click", () => {
    document.querySelectorAll("#openLearnChips .ms-chip").forEach(c => c.classList.toggle("is-active", c === chip));
    byId("msLearnQuery").value = chip.dataset.openTopic || "";
    void loadLearnCatalog({page: 1});
  });
});
document.querySelectorAll("#awsLearnChips [data-aws-topic]").forEach(chip => {
  chip.addEventListener("click", () => {
    document.querySelectorAll("#awsLearnChips .ms-chip").forEach(c => c.classList.toggle("is-active", c === chip));
    byId("msLearnQuery").value = chip.dataset.awsTopic || "";
    void loadLearnCatalog({page: 1});
  });
});
document.querySelectorAll("#comptiaLearnChips [data-comptia-topic]").forEach(chip => {
  chip.addEventListener("click", () => {
    document.querySelectorAll("#comptiaLearnChips .ms-chip").forEach(c => c.classList.toggle("is-active", c === chip));
    byId("msLearnQuery").value = chip.dataset.comptiaTopic || "";
    void loadLearnCatalog({page: 1});
  });
});
byId("msLearnRefresh")?.addEventListener("click", () => void loadLearnCatalog({page: 1, refresh: true}));
byId("msLearnSearchForm")?.addEventListener("submit", event => {
  event.preventDefault();
  clearTimeout(learnCatalog.timer);
  void loadLearnCatalog({page: 1});
});
byId("msLearnQuery")?.addEventListener("input", () => {
  clearTimeout(learnCatalog.timer);
  learnCatalog.timer = setTimeout(() => void loadLearnCatalog({page: 1}), 220);
});
for (const id of ["msLearnKind", "msLearnProduct", "msLearnLevel", "msLearnRole"]) {
  byId(id)?.addEventListener("change", () => {
    learnCatalog.pathUid = "";
    void loadLearnCatalog({page: 1});
  });
}
document.querySelectorAll("#msLearnChips [data-ms-topic]").forEach(chip => {
  chip.addEventListener("click", () => {
    document.querySelectorAll("#msLearnChips .ms-chip").forEach(c => c.classList.toggle("is-active", c === chip));
    const topic = chip.dataset.msTopic || "";
    learnCatalog.pathUid = "";
    byId("msLearnProduct").value = "";
    byId("msLearnRole").value = "";
    byId("msLearnLevel").value = "";
    const topicQueries = {
      "": "",
      "azure": "Azure",
      "ai": t("IA", "AI"),
      "m365": "Microsoft 365",
      "power-platform": "Power Platform",
      "dotnet": ".NET",
      "github": "GitHub",
      "security": t("sécurité", "security"),
      "python": "Python",
    };
    const productSelect = byId("msLearnProduct");
    if (topic === "azure" && [...productSelect.options].some(opt => opt.value === "azure")) {
      byId("msLearnQuery").value = "";
      productSelect.value = "azure";
    } else if (topic === "power-platform" && [...productSelect.options].some(opt => opt.value === "power-platform")) {
      byId("msLearnQuery").value = "";
      productSelect.value = "power-platform";
    } else if (topic === "dotnet" && [...productSelect.options].some(opt => opt.value === "dotnet")) {
      byId("msLearnQuery").value = "";
      productSelect.value = "dotnet";
    } else if (topic === "github" && [...productSelect.options].some(opt => opt.value === "github")) {
      byId("msLearnQuery").value = "";
      productSelect.value = "github";
    } else {
      byId("msLearnQuery").value = topicQueries[topic] ?? topic;
    }
    void loadLearnCatalog({page: 1});
  });
});

/* ───────────────────────── CHAT MODE, PODCAST DURATION, CARDS/MASKS & NOTES ───────────────────────── */
function setChatSourceMode(mode) {
  state.sourceMode = mode === "ai" ? "ai" : "source";
  const srcBtn = byId("chatModeSource");
  const aiBtn = byId("chatModeAi");
  if (srcBtn) {
    srcBtn.classList.toggle("is-active", state.sourceMode === "source");
    srcBtn.setAttribute("aria-pressed", String(state.sourceMode === "source"));
  }
  if (aiBtn) {
    aiBtn.classList.toggle("is-active", state.sourceMode === "ai");
    aiBtn.setAttribute("aria-pressed", String(state.sourceMode === "ai"));
  }
  if (byId("question")) {
    byId("question").placeholder = state.sourceMode === "ai"
      ? t("Posez n’importe quelle question libre à l’IA…", "Ask the AI anything freely…")
      : t("Demandez ce que vous voulez sur ce support…", "Ask anything about this source…");
  }
}
byId("chatModeSource")?.addEventListener("click", () => setChatSourceMode("source"));
byId("chatModeAi")?.addEventListener("click", () => setChatSourceMode("ai"));

document.querySelectorAll("#podcastDurationGroup .pill-choice").forEach(btn => {
  btn.addEventListener("click", () => {
    state.podcastDuration = btn.dataset.duration || "short";
    document.querySelectorAll("#podcastDurationGroup .pill-choice").forEach(other => {
      const active = other === btn;
      other.classList.toggle("is-active", active);
      other.setAttribute("aria-pressed", String(active));
    });
  });
});

byId("reviewCardsBtn")?.addEventListener("click", () => {
  state.showAllCards = false;
  if (byId("allCardsList")) byId("allCardsList").hidden = true;
  byId("cardView")?.scrollIntoView({behavior: "smooth", block: "nearest"});
});
byId("toggleManualCard")?.addEventListener("click", () => {
  const form = byId("manualCardForm");
  if (!form) return;
  form.hidden = !form.hidden;
  if (!form.hidden) byId("manualCardQ")?.focus();
});
byId("cancelManualCard")?.addEventListener("click", () => {
  const form = byId("manualCardForm");
  if (form) { form.reset(); form.hidden = true; }
});
bind("manualCardForm", async () => {
  const question = byId("manualCardQ").value.trim();
  const answer = byId("manualCardA").value.trim();
  if (!question || !answer) return;
  const page = preview ? selectedPage() : 1;
  await api("/study/cards/manual", {data: {document_id: requireDoc(), question, answer, page, deck: t("Mes fiches", "My flashcards")}});
  byId("manualCardForm").reset();
  byId("manualCardForm").hidden = true;
  await loadDashboard();
  notice(t("Fiche enregistrée dans votre paquet.", "Flashcard saved to your deck."));
}, "submit");
byId("toggleAllCards")?.addEventListener("click", () => {
  state.showAllCards = !state.showAllCards;
  showCards(state.data?.cards || []);
});

/* PDF Figures & Image Occlusion Mask Editor */
const maskEditor = {figure: null, boxes: [], draft: null};

function renderMaskEditorBoxes() {
  const overlay = byId("maskEditorOverlay");
  if (!overlay) return;
  overlay.replaceChildren(...maskEditor.boxes.map((box, idx) => {
    const el = node("button", String(idx + 1), "mask-box");
    el.type = "button";
    el.style.left = (box.x * 100) + "%";
    el.style.top = (box.y * 100) + "%";
    el.style.width = (box.w * 100) + "%";
    el.style.height = (box.h * 100) + "%";
    el.title = t("Cliquer pour retirer ce masque", "Click to remove this mask");
    el.addEventListener("click", event => {
      event.stopPropagation();
      maskEditor.boxes.splice(idx, 1);
      renderMaskEditorBoxes();
    });
    return el;
  }));
  if (byId("maskCountInfo")) {
    const n = maskEditor.boxes.length;
    byId("maskCountInfo").textContent = t(n + (n > 1 ? " masques" : " masque"), n + (n === 1 ? " mask" : " masks"));
  }
}

function openMaskEditor(fig) {
  maskEditor.figure = fig;
  maskEditor.boxes = [];
  byId("maskEditorImg").src = "/documents/" + requireDoc() + "/figures/" + fig.index;
  byId("maskEditorImg").alt = fig.caption;
  byId("maskCardTitle").value = fig.caption || t("Identifier les zones masquées", "Identify the masked regions");
  byId("maskCardNotes").value = "";
  renderMaskEditorBoxes();
  byId("maskDialog").showModal();
}

(function initMaskDrawing() {
  const overlay = byId("maskEditorOverlay");
  if (!overlay) return;
  let draftEl = null;
  overlay.addEventListener("pointerdown", event => {
    if (event.target !== overlay) return;
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const x0 = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const y0 = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
    maskEditor.draft = {x0, y0, rect};
    draftEl = node("div", "+", "mask-box");
    draftEl.style.left = (x0 * 100) + "%";
    draftEl.style.top = (y0 * 100) + "%";
    draftEl.style.width = "0%";
    draftEl.style.height = "0%";
    overlay.append(draftEl);
    overlay.setPointerCapture(event.pointerId);
  });
  overlay.addEventListener("pointermove", event => {
    if (!maskEditor.draft || !draftEl) return;
    const {x0, y0, rect} = maskEditor.draft;
    const x1 = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const y1 = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
    const x = Math.min(x0, x1), y = Math.min(y0, y1);
    const w = Math.abs(x1 - x0), h = Math.abs(y1 - y0);
    draftEl.style.left = (x * 100) + "%";
    draftEl.style.top = (y * 100) + "%";
    draftEl.style.width = (w * 100) + "%";
    draftEl.style.height = (h * 100) + "%";
  });
  overlay.addEventListener("pointerup", event => {
    if (!maskEditor.draft) return;
    const {x0, y0, rect} = maskEditor.draft;
    const x1 = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const y1 = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
    const x = Math.min(x0, x1), y = Math.min(y0, y1);
    const w = Math.abs(x1 - x0), h = Math.abs(y1 - y0);
    maskEditor.draft = null;
    draftEl?.remove();
    draftEl = null;
    if (w >= 0.03 && h >= 0.03) {
      maskEditor.boxes.push({x: Number(x.toFixed(4)), y: Number(y.toFixed(4)), w: Number(w.toFixed(4)), h: Number(h.toFixed(4))});
    } else {
      // Quick click places a neat default label mask right where the user clicked
      const dw = 0.18, dh = 0.10;
      maskEditor.boxes.push({
        x: Number(Math.max(0, Math.min(1 - dw, x0 - dw / 2)).toFixed(4)),
        y: Number(Math.max(0, Math.min(1 - dh, y0 - dh / 2)).toFixed(4)),
        w: dw, h: dh,
      });
    }
    renderMaskEditorBoxes();
  });
})();

byId("closeMaskDialog")?.addEventListener("click", () => byId("maskDialog").close());
byId("clearMasks")?.addEventListener("click", () => {
  maskEditor.boxes = [];
  renderMaskEditorBoxes();
});
bind("saveMaskCard", async () => {
  if (!maskEditor.figure) return;
  if (!maskEditor.boxes.length) {
    throw Error(t("Placez au moins un masque sur la figure.", "Place at least one mask on the figure."));
  }
  const question = byId("maskCardTitle").value.trim() || maskEditor.figure.caption;
  const answer = byId("maskCardNotes").value.trim() || t("Vérifiez les étiquettes révélées sur le schéma.", "Check the revealed labels on the diagram.");
  await api("/study/cards/manual", {
    data: {
      document_id: requireDoc(),
      question,
      answer,
      page: maskEditor.figure.page || 1,
      deck: t("Cartes à masques", "Image occlusion"),
      figure_index: maskEditor.figure.index,
      masks: maskEditor.boxes,
    },
  });
  byId("maskDialog").close();
  await loadDashboard();
  notice(t("Carte à masques ajoutée à vos fiches.", "Masked flashcard added to your deck."));
});

async function loadPdfFigures() {
  const doc = state.doc;
  const box = byId("pdfFiguresBox");
  const grid = byId("pdfFiguresGrid");
  if (!doc || !box || !grid) return;
  if (state.figuresDoc === doc) {
    box.hidden = !state.figures.length;
    return;
  }
  try {
    const res = await api("/documents/" + doc + "/figures");
    if (doc !== state.doc) return;
    state.figuresDoc = doc;
    state.figures = res.figures || [];
    if (byId("pdfFiguresCount")) byId("pdfFiguresCount").textContent = String(state.figures.length);
    box.hidden = !state.figures.length;
    grid.replaceChildren(...state.figures.slice(0, 24).map(fig => {
      const card = node("article", undefined, "figure-card");
      const img = node("img");
      img.loading = "lazy";
      img.src = "/documents/" + doc + "/figures/" + fig.index;
      img.alt = fig.caption;
      const cap = node("p", fig.caption);
      const maskBtn = button(t("Masquer les étiquettes", "Mask labels"), () => openMaskEditor(fig));
      card.append(img, cap, maskBtn);
      return card;
    }));
  } catch {
    box.hidden = true;
  }
}

/* Complete Notes Studio */
const NOTE_TEMPLATES = {
  course: {
    fr: {
      title: "Fiche de cours",
      content: "## Idées clés\n- **Notion 1** : explication simple\n- **Notion 2** : rôle et utilité\n\n## Exemples concrets\n- \n\n## Questions de vérification\nQ: Quelle est l’idée principale de ce chapitre ?\nR: ",
    },
    en: {
      title: "Course sheet",
      content: "## Key concepts\n- **Concept 1** : plain explanation\n- **Concept 2** : role and use case\n\n## Examples\n- \n\n## Self-check questions\nQ: What is the core idea of this chapter?\nA: ",
    },
  },
  exam: {
    fr: {
      title: "Préparation d’examen",
      content: "## Définitions indispensables\n- **Terme clé** : définition précise\n\n## Points souvent testés / Pièges\n- \n\n## Questions d’entraînement\nQ: \nR: ",
    },
    en: {
      title: "Exam preparation",
      content: "## Must-know definitions\n- **Key term** : clear definition\n\n## Common exam traps\n- \n\n## Practice questions\nQ: \nA: ",
    },
  },
  lab: {
    fr: {
      title: "Compte rendu de TP",
      content: "## Objectif du TP\n- \n\n## Étapes & Commandes\n- **Commande** : explication\n\n## Résultats observés\n- \n\n## Conclusion\n- ",
    },
    en: {
      title: "Lab report",
      content: "## Objective\n- \n\n## Steps & Commands\n- **Command** : purpose\n\n## Observed results\n- \n\n## Conclusion\n- ",
    },
  },
  article: {
    fr: {
      title: "Lecture d’article",
      content: "## Thèse principale\n- \n\n## Arguments & preuves\n- **Argument 1** : détail\n\n## Liens avec le cours & questions\n- ",
    },
    en: {
      title: "Article notes",
      content: "## Main thesis\n- \n\n## Key arguments\n- **Argument 1** : detail\n\n## Connections & questions\n- ",
    },
  },
  cornell: {
    fr: {
      title: "Notes — Méthode Cornell",
      content: "## Indices & Questions (colonne gauche)\nQ: Quel problème ce concept résout-il ?\nR: \n\n## Notes détaillées\n- **Concept** : explication\n\n## Synthèse en 3 lignes\n- ",
    },
    en: {
      title: "Cornell Notes",
      content: "## Cues & Questions\nQ: What problem does this concept solve?\nA: \n\n## Detailed notes\n- **Concept** : explanation\n\n## 3-line summary\n- ",
    },
  },
};

function showNotes(notes = [], cards = []) {
  const selector = byId("noteSelector");
  if (!selector) return;
  const noteCards = cards.filter(c => c.note_id).length;
  if (byId("noteCardsCount")) byId("noteCardsCount").textContent = String(noteCards || cards.length);
  optionList(
    selector,
    [["", t("Nouvelle note", "New note")], ...notes.map(n => [n.id, n.title || t("Note sans titre", "Untitled note")])],
    state.noteId
  );
  const current = notes.find(n => n.id === state.noteId);
  if (current) {
    byId("noteTitle").value = current.title || "";
    byId("noteContent").value = current.content || "";
    byId("deleteNoteBtn").hidden = false;
  } else {
    state.noteId = "";
    byId("deleteNoteBtn").hidden = true;
  }
}

byId("noteSelector")?.addEventListener("change", () => {
  state.noteId = byId("noteSelector").value;
  const notes = state.data?.notes || [];
  const found = notes.find(n => n.id === state.noteId);
  byId("noteTitle").value = found?.title || "";
  byId("noteContent").value = found?.content || "";
  byId("deleteNoteBtn").hidden = !found;
  byId("noteStatus").textContent = "";
});

byId("newNoteBtn")?.addEventListener("click", () => {
  state.noteId = "";
  byId("noteSelector").value = "";
  byId("noteTitle").value = "";
  byId("noteContent").value = "";
  byId("deleteNoteBtn").hidden = true;
  byId("noteStatus").textContent = "";
  byId("noteTitle").focus();
});

byId("applyNotesScopeBtn")?.addEventListener("click", () => {
  const scope = selectedScopeInfo("notesScopeList");
  if (!scope.chapters.length) {
    notice(t("Cochez un ou plusieurs chapitres dans la liste pour les insérer dans votre note.", "Check one or more chapters in the list to insert them into your note."));
    return;
  }
  if (!byId("noteTitle").value.trim()) {
    byId("noteTitle").value = scope.titles.slice(0, 2).join(" · ").slice(0, 180);
  }
  const block = scope.chapters.map(ch =>
    `## ${ch.title || t("Chapitre", "Chapter")} (p. ${ch.start}${ch.end > ch.start ? "–" + ch.end : ""})\n- `
  ).join("\n\n");
  const area = byId("noteContent");
  area.value = area.value.trim() ? area.value.trim() + "\n\n" + block : block;
  area.focus();
  notice(t(`📌 ${scope.chapters.length} chapitre(s) inséré(s) dans votre note.`, `📌 ${scope.chapters.length} chapter(s) inserted into your note.`));
});

document.querySelectorAll("[data-note-tpl]").forEach(btn => {
  btn.addEventListener("click", () => {
    const lang = byId("language").value === "en" ? "en" : "fr";
    const tpl = NOTE_TEMPLATES[btn.dataset.noteTpl]?.[lang];
    if (!tpl) return;
    if (!byId("noteTitle").value.trim()) byId("noteTitle").value = tpl.title;
    const area = byId("noteContent");
    area.value = area.value.trim() ? area.value.trim() + "\n\n" + tpl.content : tpl.content;
    area.focus();
  });
});

async function persistActiveNote() {
  const title = byId("noteTitle").value.trim() || t("Note sans titre", "Untitled note");
  const content = byId("noteContent").value;
  const saved = await api("/study/notes", {
    data: {document_id: requireDoc(), id: state.noteId || null, title, content},
  });
  state.noteId = saved.id;
  await loadDashboard();
  return saved;
}

bind("saveNoteBtn", async () => {
  await persistActiveNote();
  byId("noteStatus").textContent = t("Note enregistrée.", "Note saved.");
});

bind("deleteNoteBtn", async () => {
  if (!state.noteId) return;
  if (!confirm(t("Supprimer cette note ?", "Delete this note?"))) return;
  await api("/study/" + requireDoc() + "/notes/" + state.noteId, {method: "DELETE"});
  state.noteId = "";
  byId("noteTitle").value = "";
  byId("noteContent").value = "";
  await loadDashboard();
  byId("noteStatus").textContent = t("Note supprimée.", "Note deleted.");
});

bind("convertNoteToCards", async () => {
  const saved = await persistActiveNote();
  const result = await api("/study/" + requireDoc() + "/notes/" + saved.id + "/to-cards", {data: {}});
  await loadDashboard();
  byId("noteStatus").textContent = t(
    result.count + " fiche(s) créée(s) depuis votre note !",
    result.count + " flashcard(s) created from your note!"
  );
  notice(byId("noteStatus").textContent);
});

byId("notesReviewBtn")?.addEventListener("click", () => showPanel("cards"));
byId("exportNoteBtn")?.addEventListener("click", () => {
  const title = byId("noteTitle").value.trim() || "note-professeur-ia";
  const body = "# " + title + "\n\n" + byId("noteContent").value;
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "note";
  download(new Blob([body], {type: "text/markdown;charset=utf-8"}), slug + ".md");
});
byId("printNoteBtn")?.addEventListener("click", () => {
  const title = byId("noteTitle").value.trim() || t("Mes notes de cours", "My Course Notes");
  const content = byId("noteContent").value.trim();
  if (!content) {
    notice(t("Écrivez ou sauvegardez d’abord une note à imprimer.", "Write or save a note first before printing."));
    return;
  }
  const blocks = content.split(/\n{2,}/).map(chunk => {
    const trimmed = chunk.trim();
    if (trimmed.startsWith(">")) {
      return `<blockquote>${escapePrintHtml(trimmed.replace(/^>\s*/gm, ""))}</blockquote>`;
    }
    return `<div class="card"><pre>${escapePrintHtml(trimmed)}</pre></div>`;
  }).join("");
  openPrintableStudySheet(title, `<p class="meta">${escapePrintHtml(new Date().toLocaleString())}</p>${blocks}`);
});

/* Global Study Keyboard Shortcuts + Cheatsheet Overlay (?) */
let shortcutsOverlayEl = null;
function toggleStudyShortcutsOverlay(forceState) {
  if (!shortcutsOverlayEl || !document.body.contains(shortcutsOverlayEl)) {
    const box = node("aside", undefined, "study-shortcuts-hint");
    box.id = "studyShortcutsHint";
    box.hidden = true;
    const head = node("div", undefined, "study-shortcuts-head");
    const closeBtn = button("✕", () => { box.hidden = true; });
    closeBtn.className = "teaching-mini-btn";
    head.append(node("strong", t("⌨️ Raccourcis clavier d’étude", "⌨️ Study Keyboard Shortcuts")), closeBtn);
    const list = node("ul", undefined, "study-shortcuts-list");
    const rows = [
      ["Espace", t("Pause / Reprendre le professeur", "Pause / Resume professor")],
      ["← / →", t("Page précédente / suivante", "Previous / Next page")],
      ["Q", t("Lancer le quiz du chapitre", "Launch chapter quiz")],
      ["?", t("Afficher / masquer cette aide", "Show / hide this help")],
    ];
    rows.forEach(([k, desc]) => {
      const li = node("li");
      li.append(node("span", desc), node("kbd", k));
      list.append(li);
    });
    box.append(head, list);
    document.body.append(box);
    shortcutsOverlayEl = box;
  }
  const nextVisible = typeof forceState === "boolean" ? forceState : shortcutsOverlayEl.hidden;
  shortcutsOverlayEl.hidden = !nextVisible;
}

document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const target = event.target;
  const tag = target?.tagName?.toLowerCase() || "";
  if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) return;
  if (event.key === "Escape" && shortcutsOverlayEl && !shortcutsOverlayEl.hidden) {
    shortcutsOverlayEl.hidden = true;
    return;
  }
  if (event.key === "?") {
    event.preventDefault();
    toggleStudyShortcutsOverlay();
    return;
  }
  const readerVisible = Boolean(byId("reader") && !byId("reader").hidden);
  if (event.code === "Space" && player && player.src) {
    event.preventDefault();
    if (player.paused) {
      void player.play().catch(() => {});
      notice(t("▶ Lecture reprise (Espace)", "▶ Playback resumed (Space)"));
    } else {
      player.pause();
      notice(t("⏸ Lecture en pause (Espace)", "⏸ Playback paused (Space)"));
    }
    return;
  }
  if (!readerVisible || !preview) return;
  if (event.key === "ArrowLeft" && !byId("pagePrev")?.disabled) {
    event.preventDefault();
    void navigateReaderPage(selectedPage() - 1);
  } else if (event.key === "ArrowRight" && !byId("pageNext")?.disabled) {
    event.preventDefault();
    void navigateReaderPage(selectedPage() + 1);
  } else if (event.key === "q" || event.key === "Q") {
    event.preventDefault();
    byId("readerQuizBtn")?.click();
  }
});

function updateHudEngine() {
  const pill = byId("enginePillText");
  if (!pill) return;
  const provider = applied("onlineProvider");
  const labels = {
    groq: "Online · Groq GPT-OSS 20B",
    gemini: "Online · Gemini Flash-Lite",
    mistral: "Online · Mistral Small",
    ollama: t("Online · Ollama distant", "Online · Remote Ollama")
  };
  const model = applied("model") || state.settings.default_model || "";
  // Round 10 owner test: with "cloud préféré" and DeepSeek routed, the pill still read
  // "Local · llama3.2:3b". It now names the provider the teaching agent really uses.
  const gov = state.aiGovernance || {};
  const routed = gov.remote_authorized && gov.mode && gov.mode !== "local"
    ? (gov.agent_routing || {}).pedagogy : "";
  const cloudNames = {deepseek: "DeepSeek", qwen: "Qwen", groq: "Groq", gemini: "Gemini", mistral: "Mistral"};
  if (routed && routed !== "ollama" && ((gov.providers || {})[routed] || {}).enabled && cloudNames[routed]) {
    pill.textContent = t("En ligne · ", "Online · ") + cloudNames[routed] + (model ? " (+ local " + model + ")" : "");
    syncConfiguredVoicePill();
    return;
  }
  pill.textContent = labels[provider] || (model ? "Local · " + model : t("Ollama local", "Local Ollama"));
  syncConfiguredVoicePill();
}
byId("voiceNoticeToast")?.addEventListener("click", () => {
  const toast = byId("voiceNoticeToast");
  if (toast) toast.hidden = true;
});
const openSettingsDialog = () => {
  const dlg = byId("settingsDialog");
  if (!dlg) return;
  syncRemoteTtsBoxes();
  if (!dlg.open) dlg.showModal();
};
byId("openSettingsModal")?.addEventListener("click", openSettingsDialog);
byId("activeVoicePill")?.addEventListener("click", openSettingsDialog);
byId("closeSettingsDialog")?.addEventListener("click", () => byId("settingsDialog")?.close());
byId("closeSettingsFooterBtn")?.addEventListener("click", () => byId("settingsDialog")?.close());
byId("settingsDialog")?.addEventListener("click", event => {
  if (event.target === byId("settingsDialog")) byId("settingsDialog").close();
});

(function initFuturisticHud() {
  document.documentElement.dataset.theme = "emerald";

  const mainEl = document.querySelector("main");
  const sidebarBtn = byId("toggleSidebar");
  const rightBtn = byId("toggleRightPanel");
  const focusBtn = byId("focusCourseBtn");

  const syncFocusBtn = () => {
    if (!focusBtn || !mainEl) return;
    const focused = mainEl.classList.contains("sidebar-collapsed") && mainEl.classList.contains("right-collapsed");
    focusBtn.setAttribute("aria-pressed", String(focused));
    const focusLabel = focused
      ? t("Quitter le grand écran", "Exit course focus")
      : t("Mode grand écran", "Course focus");
    const lbl = focusBtn.querySelector(".rm-lbl");
    if (lbl) lbl.textContent = focusLabel;
    else focusBtn.textContent = focusLabel;
    focusBtn.title = focusLabel;
  };

  // Tablets (tablet.css): the library is a drawer over the page, closed until it is asked for.
  const tablet = window.matchMedia("(pointer: coarse) and (min-width: 600px)");
  const applySidebar = collapsed => {
    if (!mainEl || !sidebarBtn) return;
    mainEl.classList.toggle("sidebar-collapsed", collapsed);
    sidebarBtn.setAttribute("aria-pressed", String(collapsed));
    localStorage.setItem("studySidebarCollapsed", collapsed ? "1" : "");
    syncFocusBtn();
  };
  sidebarBtn?.addEventListener("click", () => applySidebar(!mainEl.classList.contains("sidebar-collapsed")));

  if (tablet.matches) {
    applySidebar(true);
    // Lets the tablet's browser offer "install as an application"; a computer is not offered it.
    for (const [rel, file] of [["manifest", "manifest.webmanifest"], ["apple-touch-icon", "icone-180.png"]]) {
      document.head.append(Object.assign(document.createElement("link"), {rel, href: "/assets/app-tablette/" + file}));
    }
  }
  const drawerOpen = () => tablet.matches && !mainEl.classList.contains("sidebar-collapsed");
  document.addEventListener("click", event => {
    if (drawerOpen() && !event.target.closest("main > aside, #toggleSidebar, dialog")) applySidebar(true);
  });
  byId("documents")?.addEventListener("change", () => { if (drawerOpen()) applySidebar(true); });

  const applyRightPanel = collapsed => {
    if (!mainEl || !rightBtn) return;
    if (collapsed && preview && byId("reader").hidden) readerLayout(true);
    mainEl.classList.toggle("right-collapsed", collapsed);
    rightBtn.setAttribute("aria-pressed", String(collapsed));
    syncFocusBtn();
  };
  // Held upright, the study space beside an open course is a drawer too, on the right.
  const upright = window.matchMedia("(pointer: coarse) and (min-width: 600px) and (orientation: portrait)");
  const studyTab = byId("studyTab");
  const studyDrawer = () => upright.matches && mainEl?.classList.contains("reading-layout")
    && !mainEl.classList.contains("studio-layout") && byId("interactiveBoard")?.hidden !== false;
  const openStudy = open => {
    mainEl.classList.toggle("study-open", open);
    studyTab?.setAttribute("aria-expanded", String(open));
  };
  if (studyTab) studyTab.hidden = !tablet.matches;
  studyTab?.addEventListener("click", () => openStudy(!mainEl.classList.contains("study-open")));
  document.addEventListener("click", event => {
    if (!mainEl?.classList.contains("study-open") || !studyDrawer()) return;
    const path = event.composedPath();
    if (![document.querySelector(".classroom"), studyTab, rightBtn].some(item => path.includes(item))
        && !path.some(item => item.tagName === "DIALOG")) openStudy(false);
  });
  for (const [id, type] of [["documents", "change"], ["toggleReader", "click"]]) byId(id)?.addEventListener(type, () => openStudy(false));
  window.showStudyAnswer = () => {
    if (studyDrawer() && !mainEl.classList.contains("right-collapsed")) openStudy(true);
  };
  rightBtn?.addEventListener("click", () => {
    const hidden = mainEl.classList.contains("right-collapsed");
    if (!studyDrawer()) return applyRightPanel(!hidden);
    if (hidden) applyRightPanel(false);
    openStudy(hidden || !mainEl.classList.contains("study-open"));
  });
  window.revealStudyPanel = () => applyRightPanel(false);

  const enterCourseFocusMode = () => {
    if (!mainEl) return;
    if (preview && byId("reader")?.hidden) readerLayout(true);
    applySidebar(true);
    applyRightPanel(true);
  };
  window.enterCourseFocusMode = enterCourseFocusMode;

  focusBtn?.addEventListener("click", () => {
    const focused = mainEl.classList.contains("sidebar-collapsed") && mainEl.classList.contains("right-collapsed");
    if (!focused && preview && byId("reader").hidden) readerLayout(true);
    applySidebar(tablet.matches || !focused);
    applyRightPanel(!focused);
  });

  byId("hideReaderVisual")?.addEventListener("click", () => showReaderVisual(null));
  byId("expandReaderVisualBtn")?.addEventListener("click", () => {
    if (lastReaderVisual?.visual) {
      void presentFullscreenVisual(lastReaderVisual.visual, {
        isIllustration: lastReaderVisual.isIllustration,
        language: byId("language")?.value || "fr",
        autoExplain: true,
      });
    }
  });
  byId("fsVisualCloseBtn")?.addEventListener("click", () => closeFullscreenVisual({stopAudio: true}));
  byId("fsVisualPauseBtn")?.addEventListener("click", () => {
    const frame = byId("fsVisualFrame");
    const btn = byId("fsVisualPauseBtn");
    if (player.paused) {
      void player.play().catch(() => {});
      frame?.classList.add("is-illuminated");
      if (btn) btn.textContent = t("⏸ Pause", "⏸ Pause");
    } else {
      player.pause();
      frame?.classList.remove("is-illuminated");
      if (btn) btn.textContent = t("▶ Reprendre", "▶ Resume");
    }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !byId("fullscreenVisualStage")?.hidden) {
      closeFullscreenVisual({stopAudio: true});
    }
  });
  byId("hideReaderQuiz")?.addEventListener("click", () => showReaderQuiz(null));
  byId("readerStartLesson")?.addEventListener("click", () => byId("lesson")?.click());
  byId("readerImagesBtn")?.addEventListener("click", () => void run(toggleCourseImages));
  setInterval(() => void refreshCourseImages(), 5000);
  byId("readerContinueBtn")?.addEventListener("click", () => {
    showReaderQuiz(null);
    void run(continueFromCenterScreen, t("🧠 Poursuite du cours en cours…", "🧠 Continuing course…"));
  });
  byId("readerPrevStepBtn")?.addEventListener("click", () => {
    window.enterCourseFocusMode?.();
    void previousStep();
  });
  byId("readerNextStepBtn")?.addEventListener("click", () => {
    showReaderQuiz(null);
    window.enterCourseFocusMode?.();
    if (activeLessonRunning || state.speech || readerHighlightState.speaking) {
      if (guidedLesson?.chapters?.length && guidedLesson.index + 1 < guidedLesson.chapters.length) {
        const nextCh = guidedLesson.chapters[guidedLesson.index + 1];
        if (preview && nextCh?.start) {
          void navigateReaderPage(nextCh.start, {forceTeach: true});
          return;
        }
      }
      if (preview && selectedPage() < preview.pages) {
        void navigateReaderPage(selectedPage() + 1, {forceTeach: true});
        return;
      }
    }
    void run(async () => {
      if (guidedLesson) {
        await nextChapter();
        return;
      }
      if (preview && selectedPage() < preview.pages) {
        await continueFromCenterScreen();
        return;
      }
      await nextChapter();
    }, t("⏭ Passage à l’étape suivante…", "⏭ Moving to next step…"));
  });
  byId("readerQuizBtn")?.addEventListener("click", () => {
    void run(async () => {
      const page = selectedPage();
      const chapters = quizChapters.length ? quizChapters : await api("/documents/" + requireDoc() + "/chapters");
      quizChapters = chapters;
      const chapter = chapters.find(c => c.start <= page && page <= c.end) || chapters[0] || null;
      const result = await api("/study/quizzes", {
        data: {...context(), count: 3, ...(chapter ? {chapter} : {})},
        sendRemote: remote(),
      });
      state.quiz = result.id;
      readerQuizForced = true;
      await loadDashboard();
      const activeQuiz = state.data?.quizzes.find(q => q.id === state.quiz);
      if (activeQuiz) {
        showReaderQuiz(activeQuiz, {force: true});
        byId("readerQuizDock")?.scrollIntoView({behavior: "smooth", block: "nearest"});
        announceQuizStart(activeQuiz);
      }
    });
  });
  byId("readerStopAudio")?.addEventListener("click", () => {
    ++activeLessonSeq;
    ++passageExplainSeq;
    activeLessonRunning = false;
    activeLessonContext = null;
    stopConversationLesson();
    stopSpeaking();
    closeFullscreenVisual({stopAudio: false});
  });
  const wideBtn = byId("toggleWideMode");
  const applyWide = wide => {
    document.body.classList.toggle("wide-layout", wide);
    wideBtn?.setAttribute("aria-pressed", String(wide));
    localStorage.setItem("studyWideMode", wide ? "1" : "");
  };
  applyWide(localStorage.getItem("studyWideMode") === "1");
  wideBtn?.addEventListener("click", () => applyWide(!document.body.classList.contains("wide-layout")));

  let syncBgSelect = null;
  const themeSelect = byId("themeSelect");
  const nightBtn = byId("quickNightToggle");
  const brandTag = byId("brandThemeTag");
  const validThemes = new Set(["originkit", "aurora", "emerald", "night", "midnight", "paper", "sky", "cream", "sage", "dusk", "neon"]);
  // Reading themes (owner, 25 Dec 2026): the Aurore layout with the colours of reading-themes.css.
  // "neon" (owner, 27 Dec 2026: "futuriste et beau") uses the same layout with its own glass and glow.
  const readingThemes = new Set(["sky", "cream", "sage", "dusk", "neon"]);
  const themeTagNames = {
    originkit: "ORIGINKIT ACADEMY",
    aurora: "AURORE BORÉALE",
    emerald: "EMERALD STUDIO",
    night: "NUIT OLED",
    midnight: "BLEU MINUIT",
    paper: "JOUR · PAPIER",
    sky: "BLEU CIEL",
    cream: "PAPIER CRÈME",
    sage: "VERT SAUGE",
    dusk: "SOIRÉE DOUCE",
    neon: "NÉON FUTURISTE",
  };
  // Owner 27 Dec 2026: Néon futuriste is the theme of every new user and every new profile;
  // a profile keeps the theme it already uses (saved per profile from now on).
  const firstVisit = localStorage.getItem("studyTheme") === null;
  const themeKeyOf = key => "studyThemeOf:" + (key || "");
  if (localStorage.getItem("studyThemeMigrated") !== "originkit-v1") {
    localStorage.setItem("studyThemeMigrated", "originkit-v1");
    localStorage.setItem("studyTheme", "originkit");
  }
  let lastNonNightTheme = localStorage.getItem("studyPrevTheme") || "originkit";
  const applyTheme = theme => {
    const next = validThemes.has(theme) ? theme : "originkit";
    // "aurora" is a skin over OriginKit: same rules and layout, new colours and glass panels.
    const reading = readingThemes.has(next);
    document.documentElement.dataset.theme = next === "aurora" || reading ? "originkit" : next;
    if (next === "aurora" || reading) document.documentElement.dataset.skin = "aurora";
    else delete document.documentElement.dataset.skin;
    if (reading) document.documentElement.dataset.read = next;
    else delete document.documentElement.dataset.read;
    localStorage.setItem("studyTheme", next);
    if (byId("profile")?.options.length) localStorage.setItem(themeKeyOf(byId("profile").value), next);
    if (next !== "night") {
      lastNonNightTheme = next;
      localStorage.setItem("studyPrevTheme", next);
    }
    if (themeSelect) themeSelect.value = next;
    if (brandTag) brandTag.textContent = themeTagNames[next] || "ORIGINKIT ACADEMY";
    window.OriginKitParticleDrift?.setTheme(next === "aurora" || next === "neon" ? "originkit" : next);
    syncBgSelect?.();
    if (nightBtn) {
      const isNight = next === "night";
      nightBtn.setAttribute("aria-pressed", String(isNight));
      nightBtn.textContent = isNight ? "☀️" : "🌙";
      nightBtn.title = isNight
        ? t("Mode nuit actif — cliquer pour revenir au thème précédent", "Night mode active — click to return to previous theme")
        : t("Activer le mode lecture de nuit", "Enable night reading mode");
    }
  };
  if (localStorage.getItem("studySkinMigrated") !== "aurora-v1") {
    // Owner choice (2026-12-22): Aurore boréale becomes the default once; the menu still offers the others.
    localStorage.setItem("studySkinMigrated", "aurora-v1");
    localStorage.setItem("studyTheme", "aurora");
  }
  if (firstVisit) localStorage.setItem("studyTheme", "neon");
  window.applyProfileTheme = (fallback = localStorage.getItem("studyTheme") || "neon") =>
    applyTheme(localStorage.getItem(themeKeyOf(byId("profile")?.value)) || fallback);
  window.markNewProfileTheme = key => localStorage.setItem(themeKeyOf(key), "neon");
  window.applyProfileTheme();
  byId("profile")?.addEventListener("change", () => window.applyProfileTheme());
  themeSelect?.addEventListener("change", () => applyTheme(themeSelect.value));
  nightBtn?.addEventListener("click", () => {
    const isNight = document.documentElement.dataset.theme === "night";
    applyTheme(isNight ? lastNonNightTheme : "night");
  });

  const bgSelect = byId("bgEffectSelect");
  const cycleBgBtn = byId("cycleBgBtn");
  const bgOrder = ["wire-terrain", "ascii-rain", "lattice", "particles", "clouds", "paper-grain", "hills", "sunset", "off"];
  // The three bright animations are not drawn on a light theme (same rule as "Jour / Papier").
  const darkOnlyBg = new Set(["ascii-rain", "lattice", "particles"]);
  const bgAllowed = mode => !(darkOnlyBg.has(mode) && ["sky", "cream", "sage"].includes(document.documentElement.dataset.read));
  const bgNames = {
    "wire-terrain": "Wire Terrain 4",
    "ascii-rain": "ASCII Rain",
    "lattice": "Lattice Flight",
    "particles": "Particle Drift",
    "clouds": t("Nuages légers", "Light clouds"),
    "paper-grain": t("Grain de papier", "Paper grain"),
    "hills": t("Collines", "Green hills"),
    "sunset": t("Coucher de soleil", "Sunset"),
    "off": t("Fond fixe", "Static background"),
  };
  syncBgSelect = () => {
    const mode = window.OriginKitBackdrop?.getMode() || "wire-terrain";
    if (bgSelect) {
      bgSelect.value = mode;
      [...bgSelect.options].forEach(option => { option.disabled = !bgAllowed(option.value); });
    }
    if (cycleBgBtn) {
      const label = bgNames[mode] || mode;
      cycleBgBtn.title = t(`Fond d’écran : ${label} (cliquer pour changer)`, `Background: ${label} (click to switch)`);
      cycleBgBtn.classList.toggle("is-bg-off", mode === "off");
      cycleBgBtn.textContent = mode === "off" ? "○" : "✦";
    }
  };
  syncBgSelect();
  bgSelect?.addEventListener("change", () => {
    window.OriginKitBackdrop?.setMode(bgSelect.value);
    syncBgSelect();
  });
  cycleBgBtn?.addEventListener("click", () => {
    const cur = window.OriginKitBackdrop?.getMode() || "wire-terrain";
    const order = bgOrder.filter(bgAllowed);
    const next = order[(order.indexOf(cur) + 1) % order.length];
    window.OriginKitBackdrop?.setMode(next);
    syncBgSelect();
    notice(t(`✦ Fond d’écran : ${bgNames[next] || next}`, `✦ Background: ${bgNames[next] || next}`));
  });

  if (!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
    document.addEventListener("pointermove", event => {
      if (document.documentElement.dataset.theme !== "originkit") return;
      const btn = event.target?.closest?.("button");
      if (!btn) return;
      const rect = btn.getBoundingClientRect();
      btn.style.setProperty("--bx", (event.clientX - rect.left) + "px");
      btn.style.setProperty("--by", (event.clientY - rect.top) + "px");
    }, { passive: true });
  }

  const navIconsBtn = byId("toggleNavIcons");
  const studyNavEl = document.querySelector(".study-nav");
  const navMainEl = document.querySelector("main");
  const applyNavIcons = iconsOnly => {
    studyNavEl?.classList.toggle("is-icons-only", iconsOnly);
    navMainEl?.classList.toggle("nav-icons-only", iconsOnly);
    navIconsBtn?.setAttribute("aria-pressed", String(iconsOnly));
    if (navIconsBtn) {
      navIconsBtn.textContent = iconsOnly ? "⊞" : t("⊟ Icônes", "⊟ Icons");
    }
    localStorage.setItem("studyNavIconsOnly", iconsOnly ? "1" : "");
  };
  applyNavIcons(localStorage.getItem("studyNavIconsOnly") === "1");
  navIconsBtn?.addEventListener("click", () => applyNavIcons(!studyNavEl?.classList.contains("is-icons-only")));

  const readerIconsBtn = byId("toggleReaderIcons");
  const readerSectionEl = byId("reader");
  const applyReaderIcons = iconsOnly => {
    readerSectionEl?.classList.toggle("is-icons-only", iconsOnly);
    readerIconsBtn?.setAttribute("aria-pressed", String(iconsOnly));
    if (readerIconsBtn) {
      readerIconsBtn.textContent = iconsOnly ? "⊞" : t("⊟ Icônes", "⊟ Icons");
      readerIconsBtn.title = iconsOnly
        ? t("Afficher les boutons texte du menu du milieu", "Show text buttons on center toolbar")
        : t("Basculer le menu du milieu en icônes seules", "Switch center toolbar to icons-only mode");
    }
    localStorage.setItem("studyReaderIconsOnly", iconsOnly ? "1" : "");
  };
  applyReaderIcons(localStorage.getItem("studyReaderIconsOnly") === "1");
  readerIconsBtn?.addEventListener("click", () => applyReaderIcons(!readerSectionEl?.classList.contains("is-icons-only")));

  if (!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
    document.querySelectorAll("aside, .workspace, .study-nav").forEach(surface => {
      let frame = 0;
      surface.addEventListener("pointermove", event => {
        if (frame) return;
        const {clientX, clientY} = event;
        frame = requestAnimationFrame(() => {
          frame = 0;
          const rect = surface.getBoundingClientRect();
          surface.style.setProperty("--mx", (clientX - rect.left) + "px");
          surface.style.setProperty("--my", (clientY - rect.top) + "px");
        });
      });
    });
  }

  const zone = byId("uploadForm");
  const fileInput = byId("file");
  if (zone && fileInput) {
    ["dragenter", "dragover"].forEach(type => zone.addEventListener(type, event => {
      event.preventDefault();
      zone.classList.add("is-dragover");
    }));
    ["dragleave", "drop"].forEach(type => zone.addEventListener(type, () => {
      zone.classList.remove("is-dragover");
    }));
    zone.addEventListener("drop", event => {
      event.preventDefault();
      const dropped = event.dataTransfer?.files?.[0];
      if (!dropped || typeof DataTransfer === "undefined") return;
      const transfer = new DataTransfer();
      transfer.items.add(dropped);
      fileInput.files = transfer.files;
    });
  }

  const repairBtn = byId("repairGeminiBtn");
  const repairStatus = byId("repairGeminiStatus");
  repairBtn?.addEventListener("click", async () => {
    const lang = byId("language")?.value === "en" ? "en" : "fr";
    repairBtn.disabled = true;
    if (repairStatus) {
      repairStatus.textContent = t(
        "⏳ Réinitialisation et diagnostic des serveurs Gemini (Chat + Voix)…",
        "⏳ Resetting and diagnosing Gemini servers (Chat + Voice)…"
      );
    }
    try {
      const res = await api(`/settings/gemini/repair?language=${lang}`, {method: "POST"});
      if (repairStatus) repairStatus.textContent = res.summary || t("Gemini vérifié.", "Gemini checked.");
      if (res.tts?.ok) {
        delete remoteTtsCooldownUntil.gemini;
      } else {
        remoteTtsCooldownUntil.gemini = Date.now() + 10 * 60 * 1000;
      }
      const engSel = byId("readingEngine");
      if (res.recommended_voice_engine && engSel && engSel.value === "gemini" && res.recommended_voice_engine !== "gemini") {
        engSel.value = res.recommended_voice_engine;
        localStorage.setItem(preference("readingEngine"), res.recommended_voice_engine);
        engSel.dispatchEvent(new Event("change"));
        syncConfiguredVoicePill({notify: true});
      }
      notice(res.summary || t("Réparation Gemini terminée.", "Gemini repair finished."));
    } catch (err) {
      if (repairStatus) repairStatus.textContent = err?.message || t("Impossible de réparer Gemini.", "Could not repair Gemini.");
    } finally {
      repairBtn.disabled = false;
    }
  });

  // Non-overlapping Avatar Dock controls (Flip corner, Compact bubble, Drag-to-move)
  const avatarDockEl = byId("professorAvatarDock");
  const avatarFlipBtn = byId("avatarFlipCornerBtn");
  const avatarCompactBtn = byId("avatarCompactBtn");
  const syncAvatarDockPrefs = () => {
    const isLeft = localStorage.getItem("studyAvatarCorner") === "left";
    const isCompact = localStorage.getItem("studyAvatarCompact") === "1";
    avatarDockEl?.classList.toggle("is-left-corner", isLeft);
    avatarDockEl?.classList.toggle("is-compact-bubble", isCompact);
    document.body.classList.toggle("avatar-dock-left", isLeft);
    document.body.classList.toggle("avatar-dock-compact", isCompact);
    if (avatarCompactBtn) avatarCompactBtn.textContent = isCompact ? "+" : "−";
  };
  syncAvatarDockPrefs();
  avatarFlipBtn?.addEventListener("click", () => {
    const nextLeft = localStorage.getItem("studyAvatarCorner") !== "left";
    localStorage.setItem("studyAvatarCorner", nextLeft ? "left" : "right");
    if (avatarDockEl) {
      avatarDockEl.style.left = "";
      avatarDockEl.style.right = "";
      avatarDockEl.style.top = "";
      avatarDockEl.style.bottom = "";
    }
    syncAvatarDockPrefs();
  });
  avatarCompactBtn?.addEventListener("click", () => {
    const nextCompact = localStorage.getItem("studyAvatarCompact") !== "1";
    localStorage.setItem("studyAvatarCompact", nextCompact ? "1" : "0");
    syncAvatarDockPrefs();
  });
  const avatarStageDrag = avatarDockEl?.querySelector(".avatar-stage");
  if (avatarDockEl && avatarStageDrag) {
    let dragging = false, offX = 0, offY = 0;
    avatarStageDrag.addEventListener("pointerdown", e => {
      if (e.button !== 0) return;
      const r = avatarDockEl.getBoundingClientRect();
      dragging = true;
      offX = e.clientX - r.left;
      offY = e.clientY - r.top;
      avatarStageDrag.setPointerCapture?.(e.pointerId);
    });
    avatarStageDrag.addEventListener("pointermove", e => {
      if (!dragging) return;
      const maxX = Math.max(8, window.innerWidth - avatarDockEl.offsetWidth - 8);
      const maxY = Math.max(8, window.innerHeight - avatarDockEl.offsetHeight - 8);
      const nx = Math.max(8, Math.min(maxX, e.clientX - offX));
      const ny = Math.max(8, Math.min(maxY, e.clientY - offY));
      avatarDockEl.style.left = Math.round(nx) + "px";
      avatarDockEl.style.top = Math.round(ny) + "px";
      avatarDockEl.style.right = "auto";
      avatarDockEl.style.bottom = "auto";
    });
    const endDrag = () => { dragging = false; };
    avatarStageDrag.addEventListener("pointerup", endDrag);
    avatarStageDrag.addEventListener("pointercancel", endDrag);
  }

  // 1-Click GitHub Auto-Updater (lives inside Settings & Data; illuminates Settings button when update is available)
  const openSettingsBtn = byId("openSettingsModal");
  const settingsUpdateDot = byId("settingsUpdateDot");
  const settingsUpdateBtn = byId("settingsUpdateBtn");
  const setUpdateBadge = info => {
    const avail = Boolean(info?.update_available);
    const shortSha = info?.remote?.short_commit || "";
    const msg = info?.remote?.message || "";
    if (openSettingsBtn) {
      openSettingsBtn.classList.toggle("has-update", avail);
      openSettingsBtn.title = avail
        ? t(
          `✨ Mise à jour disponible (${shortSha}) : ${msg} — ouvrez Paramètres et données pour installer`,
          `✨ Update available (${shortSha}): ${msg} — open Settings & data to install`
        )
        : t("Ouvrir les paramètres IA, voix, fond animé, mise à jour et profil", "Open AI, voice, background, update and profile settings");
    }
    if (settingsUpdateDot) settingsUpdateDot.hidden = !avail;
    if (settingsUpdateBtn) {
      settingsUpdateBtn.classList.toggle("has-update", avail);
      settingsUpdateBtn.textContent = avail
        ? t(`🔄 Installer la mise à jour (${shortSha || "new"}) ●`, `🔄 Install update (${shortSha || "new"}) ●`)
        : t("🔄 Mettre à jour (GitHub)", "🔄 Check & Install Update");
      if (avail) {
        settingsUpdateBtn.title = t(
          `Nouvelle mise à jour disponible (${shortSha}) : ${msg} — cliquez pour installer`,
          `New update available (${shortSha}): ${msg} — click to install`
        );
      }
    }
  };
  window.__setAppUpdateBadge = setUpdateBadge;
  const runAppUpdateFlow = async () => {
    const btns = [settingsUpdateBtn].filter(Boolean);
    btns.forEach(b => { b.disabled = true; });
    processingBar.start(t("🔄 Vérification des mises à jour GitHub…", "🔄 Checking GitHub updates…"), "general", 4);
    try {
      const check = await api("/updates/check");
      setUpdateBadge(check);
      if (!check.update_available) {
        processingBar.done(t("✓ Professeur IA est à jour", "✓ Up to date"));
        const upMsg = t(
          `Professeur IA est déjà à jour (${check.local?.short_commit || check.remote?.short_commit || "latest"}).`,
          `Professeur IA is already up to date (${check.local?.short_commit || check.remote?.short_commit || "latest"}).`
        );
        notice(upMsg);
        if (byId("applyStatus")) byId("applyStatus").textContent = upMsg;
        return;
      }
      processingBar.stage(
        t(`⬇️ Installation de la mise à jour ${check.remote?.short_commit || ""}…`, `⬇️ Installing update ${check.remote?.short_commit || ""}…`),
        55, "general", 8
      );
      const applied = await api("/updates/apply", {method: "POST"});
      setUpdateBadge({...check, update_available: false, local: check.remote});
      processingBar.done(t("✓ Mise à jour installée !", "✓ Update installed!"));
      const doneMsg = applied.summary || t("Mise à jour installée ! Rechargement…", "Update installed! Reloading…");
      notice(doneMsg);
      if (byId("applyStatus")) byId("applyStatus").textContent = doneMsg;
      if (applied.updated) {
        setTimeout(() => window.location.reload(), 1600);
      }
    } catch (err) {
      processingBar.stop();
      const errMsg = err?.message || t("Impossible de vérifier ou d’installer la mise à jour.", "Could not check or install update.");
      notice(errMsg);
      if (byId("applyStatus")) byId("applyStatus").textContent = errMsg;
    } finally {
      btns.forEach(b => { b.disabled = false; });
    }
  };
  settingsUpdateBtn?.addEventListener("click", () => { void runAppUpdateFlow(); });
  if (!navigator.webdriver) {
    setTimeout(() => {
      api("/updates/check").then(info => {
        setUpdateBadge(info);
        if (info?.update_available) {
          notice(t(
            `✨ Nouvelle mise à jour disponible (${info.remote?.short_commit}) — ouvrez « ⚙️ Paramètres et données » pour l’installer.`,
            `✨ New update available (${info.remote?.short_commit}) — open “⚙️ Settings and data” to install.`
          ));
        }
      }).catch(() => {});
    }, 2400);
  }
})();

/* ===== Hands-on lab (local Azure lab in /cloudbench/) ===== */
// New local Azure lab (owner 2026-12-23), served from /cloudbench/. It holds 7 guided exercises and
// talks to this page with the protocol of PROFESSORIA-INTEGRATION.md (hello/start/next/previous/stop
// → ready/step/completed/stopped/error). The professor speaks each step with their own voice while
// the lab highlights where to click.
const CLOUDBENCH_LABS = [
  {id: "secure-score", labelFr: "Lire le niveau de sécurité dans Defender", labelEn: "Read the secure score in Defender",
    pattern: /\b(?:defender|secure\s+score|niveau\s+de\s+s[eé]curit[eé]|degr[eé]\s+de\s+s[eé]curisation)(?![a-zà-ÿ])/i},
  {id: "user-restore", labelFr: "Supprimer puis restaurer un utilisateur", labelEn: "Delete and restore a user",
    pattern: /\b(?:restaurer\s+un\s+utilisateur|utilisateurs?\s+supprim[eé]s?|restore\s+a\s+user|deleted\s+users?|d[eé]part\s+d['’]un\s+employ[eé])(?![a-zà-ÿ])/i},
  {id: "admin-group", labelFr: "Créer un groupe Microsoft 365", labelEn: "Create a Microsoft 365 group",
    pattern: /\b(?:groupes?\s+microsoft\s+365|microsoft\s+365\s+groups?)(?![a-zà-ÿ])/i},
  {id: "admin-user", labelFr: "Ajouter un utilisateur avec sa licence (Microsoft 365)", labelEn: "Add a user with a license (Microsoft 365)",
    pattern: /\b(?:centre\s+d['’]administration\s+microsoft\s+365|microsoft\s+365\s+admin\s+center|ajouter\s+un\s+utilisateur|add\s+a\s+user)(?![a-zà-ÿ])/i},
  {id: "group-policy", labelFr: "Créer une stratégie de groupe (GPO)", labelEn: "Create a group policy (GPO)",
    pattern: /\b(?:gpo|gpmc|strat[eé]gies?\s+de\s+groupe|group\s+polic(?:y|ies))(?![a-zà-ÿ])/i},
  {id: "active-directory", labelFr: "Active Directory : UO, utilisateur et groupe", labelEn: "Active Directory: OU, user and group",
    pattern: /\b(?:active\s+directory|ad\s+ds|aduc|unit[eé]s?\s+d['’]organisation|organizational\s+units?|contr[oô]leur\s+de\s+domaine|domain\s+controller)(?![a-zà-ÿ])/i},
  {id: "license", labelFr: "Donner une licence Microsoft 365", labelEn: "Assign a Microsoft 365 license",
    pattern: /\b(?:licences?|licen[cs]es?|centre\s+d['’]administration\s+microsoft\s+365|microsoft\s+365\s+admin)(?![a-zà-ÿ])/i},
  {id: "azure-iam", labelFr: "Donner un droit d’accès Azure (IAM)", labelEn: "Grant Azure access (IAM)",
    pattern: /\b(?:rbac|iam|attributions?\s+de\s+r[oô]les?|role\s+assignments?|contr[oô]le\s+d['’]acc[eè]s\s+(?:azure|en\s+fonction))(?![a-zà-ÿ])/i},
  {id: "azure-infrastructure", labelFr: "Créer une infrastructure Azure", labelEn: "Create an Azure infrastructure",
    pattern: /\b(?:groupes?\s+de\s+ressources|resource\s+groups?|machines?\s+virtuelles?|virtual\s+machines?|vnet|r[eé]seaux?\s+virtuels?|comptes?\s+de\s+stockage|storage\s+accounts?)(?![a-zà-ÿ])/i},
  {id: "conditional-access", labelFr: "Créer une stratégie d’accès conditionnel", labelEn: "Create a Conditional Access policy",
    pattern: /\b(?:acc[eè]s\s+conditionnel|conditional\s+access)(?![a-zà-ÿ])/i},
  {id: "compliance", labelFr: "Créer une stratégie de conformité Intune", labelEn: "Create an Intune compliance policy",
    pattern: /\b(?:strat[eé]gies?\s+de\s+conformit[eé]|compliance\s+polic(?:y|ies)|conformit[eé]\s+des\s+appareils|device\s+compliance|bitlocker)(?![a-zà-ÿ])/i},
  {id: "profile-ios", labelFr: "Créer un profil pour iPhone et iPad (Intune)", labelEn: "Create a profile for iPhone and iPad (Intune)",
    pattern: /\b(?:ios\/ipados|ipados|profils?\s+(?:de\s+configuration\s+)?(?:pour\s+)?(?:ios|iphones?|ipads?)|(?:ios|iphone|ipad)\s+(?:configuration\s+)?profiles?)(?![a-zà-ÿ])/i},
  {id: "profile-android", labelFr: "Créer un profil pour Android (Intune)", labelEn: "Create a profile for Android (Intune)",
    pattern: /\b(?:android\s+enterprise|profils?\s+(?:de\s+configuration\s+)?(?:pour\s+)?android|android\s+(?:configuration\s+)?profiles?)(?![a-zà-ÿ])/i},
  {id: "profile", labelFr: "Créer et pousser un profil de configuration", labelEn: "Create and push a configuration profile",
    pattern: /\b(?:profils?\s+de\s+configuration|configuration\s+profiles?|catalogue\s+de\s+param[eè]tres|settings\s+catalog)(?![a-zà-ÿ])/i},
  {id: "enroll", labelFr: "Enrôler un PC Windows dans Intune", labelEn: "Enroll a Windows PC in Intune",
    pattern: /\b(?:enr[oô]l\w*|inscription\s+des\s+appareils|enroll\w*|autopilot|jonction|join\s+windows)(?![a-zà-ÿ])/i},
  {id: "group", labelFr: "Créer un groupe dans Entra ID", labelEn: "Create a group in Entra ID",
    pattern: /\b(?:groupes?\s+(?:de\s+s[eé]curit[eé]|dynamiques?|microsoft\s+365|entra)|security\s+groups?|dynamic\s+groups?)(?![a-zà-ÿ])/i},
  {id: "user", labelFr: "Créer un utilisateur dans Entra ID", labelEn: "Create a user in Entra ID",
    pattern: /\b(?:entra\s*id|azure\s*ad|utilisateurs?\s+entra|cr[eé]er\s+un\s+utilisateur|create\s+a\s+user|identit[eé]s?\s+cloud)(?![a-zà-ÿ])/i},
  {id: "azure-policy", labelFr: "Affecter une stratégie Azure Policy", labelEn: "Assign an Azure Policy",
    pattern: /\b(?:azure\s+policy|strat[eé]gies?\s+azure|az-104|az-900)(?![a-zà-ÿ])/i},
];
// <cloudbench-exercises>
// Generated from the lab's docs/EXERCISES.md by evidence/gen_cloudbench_exercises.py: do not edit by hand.
// units = MD-102T00 unit numbers; tags = other courses (AZ-104) or products; after = exercise to finish first.
const CLOUDBENCH_EXERCISES = [
  {"id": "user", "platform": "Entra ID", "fr": "Créer un utilisateur dans Entra ID", "en": "Create a user in Entra ID", "units": [], "tags": [], "after": "", "steps": 13},
  {"id": "group", "platform": "Entra ID", "fr": "Créer un groupe", "en": "Create a group", "units": [], "tags": [], "after": "", "steps": 10},
  {"id": "conditional-access", "platform": "Entra ID", "fr": "Créer une stratégie d’accès conditionnel", "en": "Create a Conditional Access policy", "units": [], "tags": [], "after": "", "steps": 11},
  {"id": "guest-user", "platform": "Entra ID", "fr": "Inviter un partenaire", "en": "Invite a partner", "units": [10], "tags": ["AZ-104"], "after": "", "steps": 7},
  {"id": "reset-password", "platform": "Entra ID", "fr": "Réinitialiser un mot de passe", "en": "Reset a password", "units": [10], "tags": [], "after": "", "steps": 4},
  {"id": "self-service-reset", "platform": "Entra ID", "fr": "Laisser chacun réinitialiser son mot de passe", "en": "Let people reset their password", "units": [15], "tags": [], "after": "", "steps": 6},
  {"id": "dynamic-group", "platform": "Entra ID", "fr": "Créer un groupe dynamique", "en": "Create a dynamic group", "units": [14], "tags": [], "after": "", "steps": 5},
  {"id": "group-expiration", "platform": "Entra ID", "fr": "Retirer les groupes inutilisés", "en": "Remove unused groups", "units": [14], "tags": [], "after": "", "steps": 5},
  {"id": "entra-role", "platform": "Entra ID", "fr": "Donner un rôle à un administrateur", "en": "Give a role to an administrator", "units": [12], "tags": [], "after": "", "steps": 4},
  {"id": "device-settings", "platform": "Entra ID", "fr": "Décider qui peut joindre des appareils", "en": "Decide who can join devices", "units": [13, 21], "tags": [], "after": "", "steps": 4},
  {"id": "named-location", "platform": "Entra ID", "fr": "Déclarer un endroit de confiance", "en": "Declare a trusted place", "units": [103], "tags": [], "after": "", "steps": 6},
  {"id": "block-legacy", "platform": "Entra ID", "fr": "Bloquer les anciennes méthodes de connexion", "en": "Block old sign-in methods", "units": [103], "tags": [], "after": "", "steps": 4},
  {"id": "what-if", "platform": "Entra ID", "fr": "Tester l’accès conditionnel avec What If", "en": "Test Conditional Access with What If", "units": [103], "tags": [], "after": "", "steps": 2},
  {"id": "app-registration", "platform": "Entra ID", "fr": "Inscrire une application", "en": "Register an application", "units": [181], "tags": [], "after": "", "steps": 4},
  {"id": "admin-unit", "platform": "Entra ID", "fr": "Déléguer un seul bureau", "en": "Delegate one office", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "access-package", "platform": "Entra ID", "fr": "Créer un package d’accès", "en": "Create an access package", "units": [], "tags": ["AZ-104"], "after": "", "steps": 4},
  {"id": "enroll", "platform": "Intune", "fr": "Enrôler un PC Windows", "en": "Enroll a Windows PC", "units": [], "tags": [], "after": "", "steps": 10},
  {"id": "profile", "platform": "Intune", "fr": "Créer et pousser un profil de configuration", "en": "Create and push a configuration profile", "units": [], "tags": [], "after": "", "steps": 19},
  {"id": "profile-ios", "platform": "Intune", "fr": "Créer un profil pour iPhone et iPad", "en": "Create a profile for iPhone and iPad", "units": [], "tags": [], "after": "", "steps": 18},
  {"id": "profile-android", "platform": "Intune", "fr": "Créer un profil pour Android", "en": "Create a profile for Android", "units": [], "tags": [], "after": "", "steps": 18},
  {"id": "compliance", "platform": "Intune", "fr": "Créer une stratégie de conformité", "en": "Create a compliance policy", "units": [], "tags": [], "after": "", "steps": 13},
  {"id": "enrollment-manager", "platform": "Intune", "fr": "Nommer un gestionnaire d’inscription", "en": "Name a device enrollment manager", "units": [27, 31], "tags": [], "after": "", "steps": 5},
  {"id": "corporate-identifier", "platform": "Intune", "fr": "Déclarer un appareil de l’entreprise", "en": "Declare a company device", "units": [31], "tags": [], "after": "", "steps": 6},
  {"id": "assignment-filter", "platform": "Intune", "fr": "Créer un filtre d’affectation", "en": "Create an assignment filter", "units": [47], "tags": [], "after": "", "steps": 11},
  {"id": "device-category", "platform": "Intune", "fr": "Créer une catégorie d’appareils", "en": "Create a device category", "units": [14, 47], "tags": [], "after": "", "steps": 6},
  {"id": "group-policy-analytics", "platform": "Intune", "fr": "Étudier une GPO avant de la migrer", "en": "Study a group policy before moving it", "units": [50], "tags": [], "after": "", "steps": 3},
  {"id": "remediation", "platform": "Intune", "fr": "Réparer les PC avec une correction", "en": "Repair PCs with a remediation", "units": [57, 80, 197], "tags": [], "after": "", "steps": 5},
  {"id": "platform-script", "platform": "Intune", "fr": "Envoyer un script PowerShell", "en": "Send a PowerShell script", "units": [183], "tags": [], "after": "", "steps": 7},
  {"id": "endpoint-analytics", "platform": "Intune", "fr": "Lire l’analytique des points de terminaison", "en": "Read endpoint analytics", "units": [56, 122, 196], "tags": [], "after": "", "steps": 6},
  {"id": "update-ring", "platform": "Intune", "fr": "Créer un anneau de mise à jour", "en": "Create an update ring", "units": [58, 66], "tags": [], "after": "", "steps": 14},
  {"id": "feature-update", "platform": "Intune", "fr": "Amener les PC à une version de Windows", "en": "Bring the PCs to one version of Windows", "units": [67], "tags": [], "after": "", "steps": 13},
  {"id": "hotpatch", "platform": "Intune", "fr": "Installer les correctifs sans redémarrer (hotpatch)", "en": "Install fixes without a restart (hotpatch)", "units": [68, 69], "tags": [], "after": "", "steps": 13},
  {"id": "driver-update", "platform": "Intune", "fr": "Gérer les pilotes", "en": "Manage the drivers", "units": [66], "tags": [], "after": "", "steps": 14},
  {"id": "retire-device", "platform": "Intune", "fr": "Mettre un appareil hors service", "en": "Retire a device", "units": [71], "tags": [], "after": "", "steps": 4},
  {"id": "device-query", "platform": "Intune", "fr": "Interroger un PC avec une requête", "en": "Question a PC with device query", "units": [75, 222], "tags": [], "after": "", "steps": 3},
  {"id": "store-app", "platform": "Intune", "fr": "Ajouter une application du Microsoft Store", "en": "Add a Microsoft Store app", "units": [84, 128], "tags": [], "after": "", "steps": 8},
  {"id": "win32-app", "platform": "Intune", "fr": "Préparer une application Win32", "en": "Prepare a Win32 app", "units": [87, 88, 129], "tags": [], "after": "", "steps": 6},
  {"id": "app-protection-ios", "platform": "Intune", "fr": "Protéger les applications d’un iPhone", "en": "Protect the apps of an iPhone", "units": [97, 98, 99], "tags": [], "after": "", "steps": 17},
  {"id": "app-protection-android", "platform": "Intune", "fr": "Protéger les applications d’un téléphone Android", "en": "Protect the apps of an Android phone", "units": [100, 101], "tags": [], "after": "", "steps": 17},
  {"id": "app-configuration", "platform": "Intune", "fr": "Configurer une application avant son ouverture", "en": "Configure an app before it opens", "units": [104, 105, 113], "tags": [], "after": "", "steps": 13},
  {"id": "policy-set", "platform": "Intune", "fr": "Réunir applications et stratégies", "en": "Bundle apps and policies", "units": [87], "tags": [], "after": "", "steps": 14},
  {"id": "bitlocker", "platform": "Intune", "fr": "Chiffrer les PC avec BitLocker", "en": "Encrypt the PCs with BitLocker", "units": [145, 146, 147], "tags": [], "after": "", "steps": 15},
  {"id": "firewall", "platform": "Intune", "fr": "Activer le Pare-feu Windows", "en": "Turn on Windows Firewall", "units": [135], "tags": [], "after": "", "steps": 14},
  {"id": "antivirus", "platform": "Intune", "fr": "Régler l’antivirus des PC", "en": "Set the antivirus of the PCs", "units": [135], "tags": [], "after": "", "steps": 14},
  {"id": "asr-rules", "platform": "Intune", "fr": "Réduire la surface d’attaque", "en": "Reduce the attack surface", "units": [154], "tags": [], "after": "", "steps": 13},
  {"id": "security-baseline", "platform": "Intune", "fr": "Appliquer une ligne de base de sécurité", "en": "Apply a security baseline", "units": [137], "tags": [], "after": "", "steps": 13},
  {"id": "defender-connection", "platform": "Intune", "fr": "Relier Defender et Intune", "en": "Connect Defender and Intune", "units": [136, 138], "tags": [], "after": "", "steps": 18},
  {"id": "privilege-management", "platform": "Intune", "fr": "Laisser un programme s’exécuter en administrateur", "en": "Let one program run as administrator", "units": [245], "tags": [], "after": "", "steps": 25},
  {"id": "compliance-notification", "platform": "Intune", "fr": "Prévenir le propriétaire d’un appareil non conforme", "en": "Warn the owner of a noncompliant device", "units": [162], "tags": [], "after": "", "steps": 7},
  {"id": "compliance-default", "platform": "Intune", "fr": "Refuser les appareils sans stratégie", "en": "Refuse devices without a policy", "units": [160, 162], "tags": [], "after": "", "steps": 4},
  {"id": "cloud-pki", "platform": "Intune", "fr": "Créer des certificats sans serveur", "en": "Create certificates without a server", "units": [174, 175], "tags": [], "after": "", "steps": 8},
  {"id": "microsoft-tunnel", "platform": "Intune", "fr": "Préparer Microsoft Tunnel", "en": "Prepare Microsoft Tunnel", "units": [168], "tags": [], "after": "", "steps": 16},
  {"id": "intune-role", "platform": "Intune", "fr": "Donner ses droits au support", "en": "Give the help desk its rights", "units": [209, 210], "tags": [], "after": "", "steps": 18},
  {"id": "scope-tag", "platform": "Intune", "fr": "Séparer deux équipes avec une balise", "en": "Separate two teams with a scope tag", "units": [211], "tags": [], "after": "", "steps": 9},
  {"id": "intune-audit", "platform": "Intune", "fr": "Trouver qui a changé quoi", "en": "Find who changed what", "units": [212, 216], "tags": [], "after": "", "steps": 3},
  {"id": "intune-alert", "platform": "Intune", "fr": "Créer une règle d’alerte", "en": "Create an alert rule", "units": [217], "tags": [], "after": "", "steps": 10},
  {"id": "intune-report", "platform": "Intune", "fr": "Générer un rapport", "en": "Generate a report", "units": [202, 203, 205], "tags": [], "after": "", "steps": 8},
  {"id": "remote-help", "platform": "Intune", "fr": "Activer l’assistance à distance", "en": "Turn on Remote Help", "units": [223, 231], "tags": [], "after": "", "steps": 8},
  {"id": "cleanup-rule", "platform": "Intune", "fr": "Retirer les appareils oubliés", "en": "Remove forgotten devices", "units": [71], "tags": [], "after": "", "steps": 7},
  {"id": "maintenance-window", "platform": "Intune", "fr": "Mettre à jour la nuit seulement", "en": "Update at night only", "units": [58], "tags": [], "after": "", "steps": 13},
  {"id": "azure-policy", "platform": "Azure", "fr": "Affecter une stratégie Azure Policy", "en": "Assign an Azure Policy", "units": [], "tags": [], "after": "", "steps": 6},
  {"id": "azure-infrastructure", "platform": "Azure", "fr": "Créer une infrastructure Azure", "en": "Create an Azure infrastructure", "units": [], "tags": [], "after": "", "steps": 23},
  {"id": "azure-iam", "platform": "Azure", "fr": "Donner un droit d’accès Azure (IAM)", "en": "Grant Azure access (IAM)", "units": [], "tags": [], "after": "", "steps": 7},
  {"id": "az-management-group", "platform": "Azure", "fr": "Créer un groupe d’administration", "en": "Create a management group", "units": [], "tags": ["AZ-104"], "after": "", "steps": 7},
  {"id": "az-budget", "platform": "Azure", "fr": "Définir un budget", "en": "Set a budget", "units": [], "tags": ["AZ-104"], "after": "", "steps": 11},
  {"id": "az-lock", "platform": "Azure", "fr": "Protéger une ressource avec un verrou", "en": "Protect a resource with a lock", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "az-tags", "platform": "Azure", "fr": "Classer les ressources avec des étiquettes", "en": "Sort resources with tags", "units": [], "tags": ["AZ-104"], "after": "", "steps": 2},
  {"id": "az-template", "platform": "Azure", "fr": "Déployer un modèle", "en": "Deploy a template", "units": [], "tags": ["AZ-104"], "after": "", "steps": 10},
  {"id": "az-storage-share", "platform": "Azure", "fr": "Créer un partage de fichiers", "en": "Create a file share", "units": [], "tags": ["AZ-104"], "after": "", "steps": 5},
  {"id": "az-storage-sas", "platform": "Azure", "fr": "Partager un fichier pour un temps limité", "en": "Share a file for a limited time", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "az-storage-network", "platform": "Azure", "fr": "Fermer un compte de stockage à Internet", "en": "Close a storage account to the internet", "units": [], "tags": ["AZ-104"], "after": "", "steps": 5},
  {"id": "az-storage-redundancy", "platform": "Azure", "fr": "Choisir la redondance", "en": "Choose the redundancy", "units": [], "tags": ["AZ-104"], "after": "", "steps": 4},
  {"id": "az-storage-lifecycle", "platform": "Azure", "fr": "Déplacer les anciennes données vers un niveau moins cher", "en": "Move old data to a cheaper tier", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "az-storage-protection", "platform": "Azure", "fr": "Récupérer un fichier supprimé", "en": "Recover a deleted file", "units": [], "tags": ["AZ-104"], "after": "", "steps": 4},
  {"id": "az-vm-resize", "platform": "Azure", "fr": "Changer la taille d’une machine", "en": "Change the size of a machine", "units": [], "tags": ["AZ-104"], "after": "", "steps": 2},
  {"id": "az-vm-disk", "platform": "Azure", "fr": "Ajouter un disque de données", "en": "Add a data disk", "units": [], "tags": ["AZ-104"], "after": "", "steps": 5},
  {"id": "az-vm-shutdown", "platform": "Azure", "fr": "Éteindre une machine chaque soir", "en": "Turn a machine off every evening", "units": [], "tags": ["AZ-104"], "after": "", "steps": 5},
  {"id": "az-vm-command", "platform": "Azure", "fr": "Réparer une machine sans ouvrir de session", "en": "Repair a machine without signing in", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "az-vm-backup", "platform": "Azure", "fr": "Sauvegarder une machine", "en": "Back up a machine", "units": [], "tags": ["AZ-104"], "after": "", "steps": 6},
  {"id": "az-scale-set", "platform": "Azure", "fr": "Suivre la charge avec un groupe identique", "en": "Follow the load with a scale set", "units": [], "tags": ["AZ-104"], "after": "", "steps": 8},
  {"id": "az-web-app", "platform": "Azure", "fr": "Publier une application web", "en": "Publish a web app", "units": [], "tags": ["AZ-104"], "after": "", "steps": 9},
  {"id": "az-container", "platform": "Azure", "fr": "Démarrer un conteneur", "en": "Start a container", "units": [], "tags": ["AZ-104"], "after": "", "steps": 8},
  {"id": "az-peering", "platform": "Azure", "fr": "Relier deux réseaux", "en": "Connect two networks", "units": [], "tags": ["AZ-104"], "after": "", "steps": 3},
  {"id": "az-nsg", "platform": "Azure", "fr": "Filtrer le trafic d’un sous-réseau", "en": "Filter the traffic of a subnet", "units": [], "tags": ["AZ-104"], "after": "", "steps": 11},
  {"id": "az-route", "platform": "Azure", "fr": "Faire passer le trafic par un pare-feu", "en": "Send the traffic through a firewall", "units": [], "tags": ["AZ-104"], "after": "", "steps": 8},
  {"id": "az-load-balancer", "platform": "Azure", "fr": "Partager le trafic entre des machines", "en": "Share the traffic between machines", "units": [], "tags": ["AZ-104"], "after": "", "steps": 11},
  {"id": "az-dns", "platform": "Azure", "fr": "Créer une zone DNS", "en": "Create a DNS zone", "units": [], "tags": ["AZ-104"], "after": "", "steps": 9},
  {"id": "az-flow-verify", "platform": "Azure", "fr": "Trouver ce qui bloque une connexion", "en": "Find what blocks a connection", "units": [], "tags": ["AZ-104"], "after": "", "steps": 8},
  {"id": "az-recovery-vault", "platform": "Azure", "fr": "Créer un coffre de sauvegarde et sa stratégie", "en": "Create a backup vault and its policy", "units": [], "tags": ["AZ-104"], "after": "", "steps": 12},
  {"id": "az-alert", "platform": "Azure", "fr": "Être prévenu d’un problème", "en": "Be told when something is wrong", "units": [], "tags": ["AZ-104"], "after": "", "steps": 11},
  {"id": "az-logs", "platform": "Azure", "fr": "Réunir les journaux", "en": "Gather the logs", "units": [], "tags": ["AZ-104"], "after": "", "steps": 7},
  {"id": "az-arc", "platform": "Azure", "fr": "Gérer un serveur hors d’Azure", "en": "Manage a server that is not in Azure", "units": [], "tags": ["AZ-104"], "after": "", "steps": 3},
  {"id": "license", "platform": "Microsoft 365", "fr": "Donner une licence Microsoft 365", "en": "Assign a Microsoft 365 license", "units": [], "tags": [], "after": "", "steps": 8},
  {"id": "admin-user", "platform": "Microsoft 365", "fr": "Ajouter un utilisateur avec sa licence", "en": "Add a user with a license", "units": [], "tags": [], "after": "", "steps": 12},
  {"id": "admin-group", "platform": "Microsoft 365", "fr": "Créer un groupe Microsoft 365", "en": "Create a Microsoft 365 group", "units": [], "tags": [], "after": "", "steps": 13},
  {"id": "user-restore", "platform": "Microsoft 365", "fr": "Supprimer puis restaurer un utilisateur", "en": "Delete and restore a user", "units": [], "tags": [], "after": "", "steps": 6},
  {"id": "m365-domain", "platform": "Microsoft 365", "fr": "Ajouter le domaine de l’entreprise", "en": "Add the domain of the company", "units": [10], "tags": [], "after": "", "steps": 7},
  {"id": "secure-score", "platform": "Defender", "fr": "Lire le niveau de sécurité dans Defender", "en": "Read the secure score in Defender", "units": [], "tags": [], "after": "", "steps": 9},
  {"id": "defender-incident", "platform": "Defender", "fr": "Traiter un incident", "en": "Handle an incident", "units": [139, 140], "tags": [], "after": "", "steps": 9},
  {"id": "defender-onboard", "platform": "Defender", "fr": "Intégrer des appareils à Defender", "en": "Bring devices into Defender", "units": [135, 136], "tags": [], "after": "", "steps": 7},
  {"id": "defender-preset", "platform": "Defender", "fr": "Activer la protection standard", "en": "Turn on the standard protection", "units": [], "tags": ["Defender"], "after": "", "steps": 4},
  {"id": "defender-safelinks", "platform": "Defender", "fr": "Vérifier les liens des messages", "en": "Check the links in messages", "units": [], "tags": ["Defender"], "after": "", "steps": 9},
  {"id": "defender-phishing", "platform": "Defender", "fr": "Lutter contre l’usurpation", "en": "Fight impersonation", "units": [], "tags": ["Defender"], "after": "", "steps": 12},
  {"id": "defender-block", "platform": "Defender", "fr": "Bloquer un expéditeur pour tous", "en": "Block a sender for everyone", "units": [], "tags": ["Defender"], "after": "", "steps": 6},
  {"id": "defender-attachments", "platform": "Defender", "fr": "Ouvrir les pièces jointes en lieu sûr", "en": "Open attachments in a safe place", "units": [], "tags": ["Defender"], "after": "", "steps": 9},
  {"id": "active-directory", "platform": "Active Directory", "fr": "Créer une UO, un utilisateur et un groupe Active Directory", "en": "Create an Active Directory OU, user and group", "units": [], "tags": [], "after": "", "steps": 13},
  {"id": "group-policy", "platform": "Active Directory", "fr": "Créer une stratégie de groupe (GPO)", "en": "Create a group policy (GPO)", "units": [], "tags": [], "after": "", "steps": 11},
  {"id": "comanagement-prepare", "platform": "Configuration Manager", "fr": "Cogestion 1 : préparer la jonction hybride", "en": "Co-management 1: prepare the hybrid join", "units": [3], "tags": [], "after": "", "steps": 20},
  {"id": "comanagement-enable", "platform": "Configuration Manager", "fr": "Cogestion 2 : l’activer pour un pilote", "en": "Co-management 2: turn it on for a pilot", "units": [3], "tags": [], "after": "comanagement-prepare", "steps": 18},
  {"id": "comanagement-workloads", "platform": "Configuration Manager", "fr": "Cogestion 3 : déplacer les charges de travail", "en": "Co-management 3: move the workloads", "units": [3], "tags": [], "after": "comanagement-enable", "steps": 10},
  {"id": "sccm-client", "platform": "Configuration Manager", "fr": "Installer le client sur un ordinateur", "en": "Install the client on a computer", "units": [3], "tags": [], "after": "", "steps": 10},
  {"id": "sccm-application", "platform": "Configuration Manager", "fr": "Créer et déployer une application", "en": "Create and deploy an application", "units": [3, 84], "tags": [], "after": "", "steps": 24},
  {"id": "sccm-updates", "platform": "Configuration Manager", "fr": "Déployer les mises à jour du mois", "en": "Deploy the updates of the month", "units": [58], "tags": [], "after": "", "steps": 19},
  {"id": "sccm-adr", "platform": "Configuration Manager", "fr": "Automatiser les mises à jour du mois", "en": "Automate the monthly updates", "units": [58], "tags": [], "after": "", "steps": 11},
  {"id": "sccm-boundaries", "platform": "Configuration Manager", "fr": "Créer une limite et son groupe", "en": "Create a boundary and its group", "units": [3], "tags": [], "after": "", "steps": 14},
  {"id": "sccm-task-sequence", "platform": "Configuration Manager", "fr": "Préparer une installation de Windows", "en": "Prepare a Windows installation", "units": [36], "tags": [], "after": "", "steps": 10},
  {"id": "sccm-script", "platform": "Configuration Manager", "fr": "Créer et approuver un script", "en": "Create and approve a script", "units": [183], "tags": [], "after": "", "steps": 13},
  {"id": "comanagement-autopilot", "platform": "Configuration Manager", "fr": "Cogestion pour les nouveaux PC", "en": "Co-management for new PCs", "units": [3, 36], "tags": [], "after": "", "steps": 13},
  {"id": "cloud-pc", "platform": "Windows 365", "fr": "Créer des PC cloud", "en": "Create Cloud PCs", "units": [259, 260, 261], "tags": [], "after": "", "steps": 13},
  {"id": "cloud-pc-settings", "platform": "Windows 365", "fr": "Laisser la personne restaurer son PC cloud", "en": "Let people restore their Cloud PC", "units": [262], "tags": [], "after": "", "steps": 12},
  {"id": "pim-eligible", "platform": "PIM", "fr": "Donner un rôle pour quelques heures seulement", "en": "Give a role for a few hours only", "units": [12], "tags": [], "after": "", "steps": 6},
  {"id": "pim-activate", "platform": "PIM", "fr": "Activer son rôle", "en": "Activate your role", "units": [12], "tags": [], "after": "", "steps": 6},
  {"id": "pim-approve", "platform": "PIM", "fr": "Approuver une demande", "en": "Approve a request", "units": [12], "tags": [], "after": "", "steps": 3},
  {"id": "exchange-room", "platform": "Exchange", "fr": "Créer une salle de réunion", "en": "Create a meeting room", "units": [], "tags": ["Exchange"], "after": "", "steps": 8},
  {"id": "exchange-contact", "platform": "Exchange", "fr": "Ajouter un contact externe", "en": "Add an outside contact", "units": [], "tags": ["Exchange"], "after": "", "steps": 8},
  {"id": "exchange-rule", "platform": "Exchange", "fr": "Marquer les messages de l’extérieur", "en": "Mark the messages from outside", "units": [], "tags": ["Exchange"], "after": "", "steps": 10},
  {"id": "exchange-trace", "platform": "Exchange", "fr": "Retrouver un message perdu", "en": "Find a lost message", "units": [], "tags": ["Exchange"], "after": "", "steps": 2},
  {"id": "exchange-mobile", "platform": "Exchange", "fr": "Protéger la messagerie des téléphones", "en": "Protect mail on phones", "units": [], "tags": ["Exchange"], "after": "", "steps": 6},
  {"id": "exchange-role", "platform": "Exchange", "fr": "Déléguer les boîtes aux lettres", "en": "Delegate the mailboxes", "units": [], "tags": ["Exchange"], "after": "", "steps": 5},
  {"id": "exchange-connector", "platform": "Exchange", "fr": "Relier un serveur de messagerie", "en": "Connect a mail server", "units": [], "tags": ["Exchange"], "after": "", "steps": 10},
  {"id": "purview-label", "platform": "Purview", "fr": "Créer et publier une étiquette", "en": "Create and publish a label", "units": [], "tags": ["Purview"], "after": "", "steps": 20},
  {"id": "purview-dlp", "platform": "Purview", "fr": "Empêcher un numéro de carte de sortir", "en": "Stop a card number from leaving", "units": [], "tags": ["Purview"], "after": "", "steps": 12},
  {"id": "purview-retention", "platform": "Purview", "fr": "Garder les données comme la loi le demande", "en": "Keep the data as the law asks", "units": [], "tags": ["Purview"], "after": "", "steps": 9},
  {"id": "purview-audit", "platform": "Purview", "fr": "Chercher dans l’audit", "en": "Search the audit", "units": [], "tags": ["Purview"], "after": "", "steps": 1},
  {"id": "teams-create", "platform": "Teams", "fr": "Créer une équipe", "en": "Create a team", "units": [], "tags": ["Teams"], "after": "", "steps": 7},
  {"id": "teams-channels", "platform": "Teams", "fr": "Encadrer les canaux privés", "en": "Control private channels", "units": [], "tags": ["Teams"], "after": "", "steps": 6},
  {"id": "teams-template", "platform": "Teams", "fr": "Préparer un modèle d’équipe", "en": "Prepare a team template", "units": [], "tags": ["Teams"], "after": "", "steps": 7},
  {"id": "teams-guests", "platform": "Teams", "fr": "Régler l’accès invité", "en": "Set the guest access", "units": [], "tags": ["Teams"], "after": "", "steps": 5},
  {"id": "teams-external", "platform": "Teams", "fr": "Autoriser un seul domaine partenaire", "en": "Allow one partner domain", "units": [], "tags": ["Teams"], "after": "", "steps": 8},
  {"id": "teams-block-app", "platform": "Teams", "fr": "Bloquer une application", "en": "Block an app", "units": [], "tags": ["Teams"], "after": "", "steps": 7},
  {"id": "teams-pin-app", "platform": "Teams", "fr": "Épingler une application pour un groupe", "en": "Pin an app for a group", "units": [], "tags": ["Teams"], "after": "teams-create", "steps": 7},
  {"id": "teams-lobby", "platform": "Teams", "fr": "Protéger les réunions avec la salle d’attente", "en": "Protect meetings with the lobby", "units": [], "tags": ["Teams"], "after": "", "steps": 12},
  {"id": "teams-assign-policy", "platform": "Teams", "fr": "Donner une stratégie de réunion à une personne", "en": "Give a meeting policy to a person", "units": [], "tags": ["Teams"], "after": "teams-lobby", "steps": 6},
  {"id": "teams-messaging", "platform": "Teams", "fr": "Les messages d’une classe", "en": "Messages in a class", "units": [], "tags": ["Teams"], "after": "", "steps": 6},
  {"id": "teams-attendant", "platform": "Teams", "fr": "Répondre au téléphone automatiquement", "en": "Answer the phone automatically", "units": [], "tags": ["Teams"], "after": "", "steps": 10},
  {"id": "teams-queue", "platform": "Teams", "fr": "Répartir les appels du support", "en": "Share the calls of the help desk", "units": [], "tags": ["Teams"], "after": "teams-attendant", "steps": 7},
  {"id": "teams-emergency", "platform": "Teams", "fr": "Enregistrer une adresse d’urgence", "en": "Record an emergency address", "units": [], "tags": ["Teams"], "after": "", "steps": 6},
  {"id": "sharepoint-team-site", "platform": "SharePoint", "fr": "Créer un site d’équipe", "en": "Create a team site", "units": [], "tags": ["SharePoint"], "after": "", "steps": 13},
  {"id": "sharepoint-communication", "platform": "SharePoint", "fr": "Créer un site de communication", "en": "Create a communication site", "units": [], "tags": ["SharePoint"], "after": "", "steps": 10},
  {"id": "sharepoint-sharing", "platform": "SharePoint", "fr": "Limiter le partage à l’extérieur", "en": "Limit the sharing outside", "units": [], "tags": ["SharePoint"], "after": "", "steps": 10},
  {"id": "sharepoint-guest-expiry", "platform": "SharePoint", "fr": "Faire expirer l’accès des invités", "en": "Make guest access expire", "units": [], "tags": ["SharePoint"], "after": "", "steps": 4},
  {"id": "sharepoint-unmanaged", "platform": "SharePoint", "fr": "Protéger les fichiers sur les appareils personnels", "en": "Protect files on personal devices", "units": [], "tags": ["SharePoint"], "after": "", "steps": 7},
  {"id": "sharepoint-idle", "platform": "SharePoint", "fr": "Fermer les sessions inactives", "en": "Sign out idle sessions", "units": [], "tags": ["SharePoint"], "after": "", "steps": 4},
  {"id": "sharepoint-inactive", "platform": "SharePoint", "fr": "Trouver les sites oubliés", "en": "Find forgotten sites", "units": [], "tags": ["SharePoint"], "after": "", "steps": 9},
  {"id": "sharepoint-onedrive-retention", "platform": "SharePoint", "fr": "Garder les fichiers d’une personne qui part", "en": "Keep the files of a person who leaves", "units": [], "tags": ["SharePoint"], "after": "", "steps": 4},
  {"id": "sharepoint-term-set", "platform": "SharePoint", "fr": "Créer un vocabulaire commun", "en": "Create shared words", "units": [], "tags": ["SharePoint"], "after": "", "steps": 5},
  {"id": "sharepoint-migrate", "platform": "SharePoint", "fr": "Déplacer un partage de fichiers", "en": "Move a file share", "units": [], "tags": ["SharePoint"], "after": "sharepoint-team-site", "steps": 11},
];
// </cloudbench-exercises>
// The 18 first exercises keep their own match pattern; every other one is offered by its MD-102
// unit number. The lab's "ready" list adds any exercise a newer build brings.
const CLOUDBENCH_FINISHED_KEY = "professoria-cloudbench-finished-v1";
function cloudbenchLabFromExercise(ex) {
  return {id: ex.id, labelFr: ex.fr, labelEn: ex.en, pattern: null, platform: ex.platform || "",
    units: ex.units || [], tags: ex.tags || [], after: ex.after || "", steps: ex.steps || 0};
}
for (const ex of CLOUDBENCH_EXERCISES) {
  const lab = CLOUDBENCH_LABS.find(l => l.id === ex.id);
  if (lab) Object.assign(lab, {platform: ex.platform, units: ex.units, tags: ex.tags, after: ex.after, steps: ex.steps});
  else CLOUDBENCH_LABS.push(cloudbenchLabFromExercise(ex));
}
function loadCloudbenchFinished() {
  try { return JSON.parse(localStorage.getItem(CLOUDBENCH_FINISHED_KEY) || "[]").filter(id => typeof id === "string"); }
  catch { return []; }
}
function rememberCloudbenchFinished(id) {
  if (!id || azureLab.finished.includes(id)) return;
  azureLab.finished.push(id);
  try { localStorage.setItem(CLOUDBENCH_FINISHED_KEY, JSON.stringify(azureLab.finished)); } catch {}
}
// The MD-102 unit on screen: the full MD-102T00 course (one unit per page) or a single-unit file.
function currentMd102Unit() {
  const docName = byId("documents")?.selectedOptions?.[0]?.textContent || "";
  if (!/\bMD-?102/i.test(docName)) return 0;
  const single = docName.match(/Unit[eé]s?-0*(\d{1,3})\b/i);
  if (single) return Number(single[1]);
  if (/MD-?102T00/i.test(docName)) return Number(byId("learnUnits")?.value || 0) || 0;
  return 0;
}
function cloudbenchLabsForUnit(unit) {
  return unit ? CLOUDBENCH_LABS.filter(l => (l.units || []).includes(unit)) : [];
}
// For a unit with several exercises (co-management has a chain), offer the next one not done yet
// whose prerequisite is done.
function pickCloudbenchLabForUnit(unit) {
  const list = cloudbenchLabsForUnit(unit);
  if (!list.length) return null;
  const done = new Set(azureLab.finished);
  return list.find(l => !done.has(l.id) && (!l.after || done.has(l.after))) || list.find(l => !done.has(l.id)) || list[0];
}
// Platforms and exercises in the lab's own order (EXERCISES.md); exercises it does not list go last.
function cloudbenchPlatforms() {
  const order = [];
  for (const lab of [...CLOUDBENCH_EXERCISES, ...CLOUDBENCH_LABS]) if (!order.includes(lab.platform || "")) order.push(lab.platform || "");
  return order;
}
function cloudbenchLabsOf(platform) {
  const rank = id => { const i = CLOUDBENCH_EXERCISES.findIndex(ex => ex.id === id); return i < 0 ? 1e6 : i; };
  return CLOUDBENCH_LABS.filter(l => (l.platform || "") === platform).sort((a, b) => rank(a.id) - rank(b.id));
}
function renderCloudbenchLabSelect() {
  const sel = byId("cloudbenchLabSelect");
  if (!sel) return;
  const keep = sel.value || "free";
  sel.replaceChildren();
  for (const platform of cloudbenchPlatforms()) {
    const group = document.createElement("optgroup");
    group.label = platform || "Azure Labo Practice";
    for (const lab of cloudbenchLabsOf(platform)) {
      const opt = document.createElement("option");
      opt.value = lab.id;
      opt.dataset.en = lab.labelEn;
      opt.textContent = t(lab.labelFr, lab.labelEn);
      translate.push([opt, lab.labelFr]);
      group.appendChild(opt);
    }
    sel.appendChild(group);
  }
  const free = document.createElement("option");
  free.value = "free";
  free.dataset.en = "Free mode (no guide)";
  free.textContent = t("Mode libre (sans guide)", "Free mode (no guide)");
  translate.push([free, "Mode libre (sans guide)"]);
  sel.appendChild(free);
  sel.value = CLOUDBENCH_LABS.some(l => l.id === keep) ? keep : "free";
}
function cloudbenchLabHint(lab) {
  const units = (lab.units || []).join(", ");
  const tags = (lab.tags || []).join(", ");
  const after = lab.after ? CLOUDBENCH_LABS.find(l => l.id === lab.after) : null;
  const fr = [units ? `MD-102 : leçon${lab.units.length > 1 ? "s" : ""} ${units}` : "", tags, after ? `après « ${after.labelFr} »` : "", lab.steps ? `${lab.steps} étapes` : ""].filter(Boolean).join(" · ");
  const en = [units ? `MD-102: unit${lab.units.length > 1 ? "s" : ""} ${units}` : "", tags, after ? `after “${after.labelEn}”` : "", lab.steps ? `${lab.steps} steps` : ""].filter(Boolean).join(" · ");
  return [fr, en];
}
// Board list: the cards already in the page stay; every other exercise gets a card, by platform.
function renderCloudbenchExerciseGroups() {
  const cards = byId("cloudbenchLabCards");
  if (!cards) return;
  let host = byId("cloudbenchMoreLabs");
  if (!host) {
    host = document.createElement("div");
    host.id = "cloudbenchMoreLabs";
    host.className = "cloudbench-more-labs";
    cards.after(host);
  }
  const shown = new Set([...cards.querySelectorAll("[data-launch-cloudbench-lab]")].map(b => b.dataset.launchCloudbenchLab));
  host.replaceChildren();
  for (const platform of cloudbenchPlatforms()) {
    const labs = cloudbenchLabsOf(platform).filter(l => !shown.has(l.id));
    if (!labs.length) continue;
    const group = document.createElement("details");
    group.className = "cloudbench-lab-group";
    group.open = platform === "Configuration Manager";
    const summary = document.createElement("summary");
    summary.textContent = `${platform || "Azure Labo Practice"} (${labs.length})`;
    group.appendChild(summary);
    const grid = document.createElement("div");
    grid.className = "cloudbench-lab-grid";
    for (const lab of labs) {
      const card = document.createElement("article");
      card.className = "study-item cloudbench-lab-card";
      const title = document.createElement("strong");
      title.dataset.en = lab.labelEn;
      title.textContent = t(lab.labelFr, lab.labelEn);
      translate.push([title, lab.labelFr]);
      const [hintFr, hintEn] = cloudbenchLabHint(lab);
      const hint = document.createElement("p");
      hint.className = "hint";
      hint.dataset.en = hintEn;
      hint.textContent = t(hintFr, hintEn);
      translate.push([hint, hintFr]);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "primary";
      btn.dataset.launchCloudbenchLab = lab.id;
      btn.dataset.en = "🚀 Start with the professor";
      btn.textContent = t("🚀 Commencer avec le professeur", "🚀 Start with the professor");
      translate.push([btn, "🚀 Commencer avec le professeur"]);
      btn.addEventListener("click", () => openCloudbenchLab({labId: lab.id, announce: true}));
      card.append(title, hint, btn);
      grid.appendChild(card);
    }
    group.appendChild(grid);
    host.appendChild(group);
  }
}
// Exercises a newer lab build announces in "ready" and this page does not know yet.
function mergeCloudbenchScenariosFromLab(scenarios) {
  let added = 0;
  for (const sc of scenarios || []) {
    const id = String(sc?.id || "");
    if (!/^[a-z0-9-]+$/.test(id)) continue;
    const lessons = Array.isArray(sc.lessons) ? sc.lessons.map(String) : [];
    const known = CLOUDBENCH_LABS.find(l => l.id === id);
    if (known) {
      if (!known.steps && Number(sc.steps)) known.steps = Number(sc.steps);
      continue;
    }
    CLOUDBENCH_LABS.push(cloudbenchLabFromExercise({
      id, fr: String(sc.title?.fr || id), en: String(sc.title?.en || sc.title?.fr || id), platform: String(sc.platform || ""),
      units: lessons.filter(x => /^\d+$/.test(x)).map(Number), tags: lessons.filter(x => !/^\d+$/.test(x)),
      after: String(sc.after || ""), steps: Number(sc.steps) || 0
    }));
    added++;
  }
  if (added) { renderCloudbenchLabSelect(); renderCloudbenchExerciseGroups(); }
  return added;
}
const AZURE_LAB_ORIGIN = window.location.origin;
const azureLab = {ready: false, pending: null, helloTimer: 0, current: null, lastStep: null, finished: loadCloudbenchFinished(), suspendedLesson: null};
let cloudbenchLiveState = {view: "home", activeLabId: "", labMode: "guided", conditionalAccessEnabled: false, summary: null};
let cloudbenchLoadedOnce = false;
let lastRecommendedCloudLab = null;

function cloudbenchLabLabel(id) {
  const lab = CLOUDBENCH_LABS.find(l => l.id === id);
  if (!lab) return t("Mode libre", "Free mode");
  return byId("language")?.value === "en" ? lab.labelEn : lab.labelFr;
}

function detectMatchingCloudbenchLab(extraTitle = "") {
  const docName = byId("documents")?.selectedOptions?.[0]?.textContent || "";
  const unitName = byId("learnUnits")?.selectedOptions?.[0]?.textContent || "";
  const pageText = (byId("pdfText")?.textContent || "").slice(0, 1400);
  const sample = `${extraTitle} ${unitName} ${docName} ${pageText}`;
  const byUnit = pickCloudbenchLabForUnit(currentMd102Unit());
  if (byUnit) return byUnit;
  for (const lab of CLOUDBENCH_LABS) {
    if (lab.pattern && lab.pattern.test(sample)) return lab;
  }
  return null;
}

function refreshCloudbenchCourseMatch(extraTitle = "") {
  const matched = detectMatchingCloudbenchLab(extraTitle);
  const btn = byId("readerOpenCloudLabBtn");
  if (matched) {
    lastRecommendedCloudLab = matched;
    btn?.classList.add("is-recommended");
    if (btn) btn.title = t(`Azure Labo Practice : ${matched.labelFr}`, `Azure Lab Practice: ${matched.labelEn}`);
  } else {
    btn?.classList.remove("is-recommended");
  }
  return matched;
}

function maybeOfferCloudbenchLabForCurrentCourse({title = ""} = {}) {
  const matched = refreshCloudbenchCourseMatch(title);
  const banner = byId("readerLabInviteBanner");
  if (!banner) return;
  if (!matched) {
    banner.hidden = true;
    if (byId("boardLabInviteBtn")) byId("boardLabInviteBtn").hidden = true;
    return;
  }
  const titleEl = byId("readerLabInviteTitle");
  const descEl = byId("readerLabInviteDesc");
  if (titleEl) {
    titleEl.textContent = t(`🧪 Exercice pratique · ${matched.labelFr}`, `🧪 Hands-on exercise · ${matched.labelEn}`);
  }
  if (descEl) {
    descEl.textContent = t(
      "Faites-le dans le labo Azure local (données fictives) : le professeur vous dit à voix haute où cliquer, et le labo montre l’endroit.",
      "Do it in the local Azure lab (fictional data): the professor tells you aloud where to click, and the lab shows the spot."
    );
  }
  banner.dataset.labId = matched.id;
  banner.dataset.view = "";
  banner.hidden = false;
  showBoardLabInvite(matched);
}

// On the lesson board too: one button that takes the learner into the lab, on the exercise that
// matches the chapter, with the professor guiding each click.
function showBoardLabInvite(matched) {
  const host = document.querySelector("#interactiveBoard .board-heading-actions");
  if (!host || !matched) return;
  let btn = byId("boardLabInviteBtn");
  if (!btn) {
    btn = document.createElement("button");
    btn.type = "button";
    btn.id = "boardLabInviteBtn";
    btn.className = "board-lab-invite";
    btn.addEventListener("click", () => openCloudbenchLab({labId: btn.dataset.labId || "", announce: true}));
    host.appendChild(btn);
  }
  btn.dataset.labId = matched.id;
  btn.textContent = t(`🧪 Exercice : ${matched.labelFr}`, `🧪 Exercise: ${matched.labelEn}`);
  btn.title = t("Ouvrir Azure Labo Practice : le professeur vous dit où cliquer", "Open Azure Lab Practice: the professor tells you where to click");
  btn.hidden = false;
}

function buildCloudbenchCoachPrompt(userRequest) {
  const isEn = byId("language")?.value === "en";
  const step = azureLab.lastStep;
  const where = step
    ? (isEn
      ? `Exercise: ${step.title} — step ${step.step} of ${step.total}. What the professor just said: "${step.text}"`
      : `Exercice : ${step.title} — étape ${step.step} sur ${step.total}. Ce que le professeur vient de dire : « ${step.text} »`)
    : (isEn ? "Free mode, no exercise running." : "Mode libre, aucun exercice en cours.");
  if (isEn) {
    return `The student is in the local Azure lab (a simulated Azure, Entra ID and Intune portal with fictional data). ${where}\n\n`
      + `STUDENT REQUEST: ${userRequest}\n\n`
      + `Answer aloud in plain English, short. If they are lost, tell them exactly which menu or button to click next on this step. Do not invent screens that are not in the step.`;
  }
  return `L’élève est dans le labo Azure local (portail Azure, Entra ID et Intune simulé, données fictives). ${where}\n\n`
    + `DEMANDE DE L’ÉLÈVE : ${userRequest}\n\n`
    + `Réponds à l’oral en français simple et court. S’il est perdu, dis-lui exactement sur quel menu ou bouton cliquer pour cette étape. N’invente pas d’écran qui n’est pas dans l’étape.`;
}

function azureLabPost(type, detail = {}) {
  const frame = byId("cloudbenchFrame");
  try {
    frame?.contentWindow?.postMessage({source: "professoria", type, ...detail}, AZURE_LAB_ORIGIN);
  } catch {}
}

function azureLabSayHello() {
  clearInterval(azureLab.helloTimer);
  let tries = 0;
  azureLab.helloTimer = setInterval(() => {
    if (azureLab.ready || ++tries > 60) return clearInterval(azureLab.helloTimer);
    azureLabPost("hello", {interfaceLanguage: byId("cloudbenchLangSelect")?.value || "fr"});
  }, 250);
}

function azureLabStart(scenario, step = 1) {
  const lang = byId("language")?.value === "en" ? "en" : "fr";
  const ui = byId("cloudbenchLangSelect")?.value || lang;
  azureLab.current = scenario || null;
  azureLab.lastStep = null;
  cloudbenchLiveState.activeLabId = scenario || "";
  cloudbenchLiveState.labMode = scenario ? "guided" : "free";
  if (!azureLab.ready) {
    azureLab.pending = {scenario, step};
    return;
  }
  if (scenario) {
    const lab = CLOUDBENCH_LABS.find(l => l.id === scenario);
    const before = lab?.after ? CLOUDBENCH_LABS.find(l => l.id === lab.after) : null;
    if (step === 1 && before && !azureLab.finished.includes(before.id)) {
      notice(t(`ℹ️ Cet exercice fait suite à « ${before.labelFr} » : faites-le d’abord dans ce navigateur, sinon certaines étapes manqueront.`,
        `ℹ️ This exercise follows “${before.labelEn}”: do that one first in this browser, or some steps will be missing.`));
    }
    azureLabPost("start", {scenario, language: lang, step, interfaceLanguage: ui});
  }
  else azureLabPost("stop");
}

function azureLabSpeak(text, language) {
  const cap = byId("cloudbenchCoachCaption");
  if (cap) {
    cap.textContent = "🎓 " + text;
    cap.hidden = false;
  }
  if (navigator.webdriver) return;
  stopSpeaking();
  void playTutorReply({text, language});
}

function openCloudbenchLab({labId = "", view = "", mode = "guided", announce = true} = {}) {
  const overlay = byId("cloudbenchLabOverlay");
  const frame = byId("cloudbenchFrame");
  const sel = byId("cloudbenchLabSelect");
  if (!overlay || !frame) return;
  const matched = refreshCloudbenchCourseMatch();
  const known = id => CLOUDBENCH_LABS.some(l => l.id === id);
  const chosen = labId === "free" ? "" : (known(labId) ? labId : (matched?.id || lastRecommendedCloudLab?.id || ""));
  if (sel) sel.value = chosen || "free";

  // Owner check (23 Dec): opening the lab during a lesson must not end the lesson. The
  // lesson is suspended like for a question (board checkpoint kept) and resumes where it
  // stopped when the student comes back with « Retour au cours ».
  if (overlay.hidden && !azureLab.suspendedLesson) {
    const token = {};
    const lesson = suspendProgressiveLessonForQuestion(token);
    if (lesson) azureLab.suspendedLesson = {lesson, token};
  }
  overlay.hidden = false;
  document.body.classList.add("cloudbench-lab-open");
  const activeLang = byId("language")?.value === "en" ? "en" : "fr";
  const langSel = byId("cloudbenchLangSelect");
  if (langSel && !cloudbenchLoadedOnce) langSel.value = activeLang;
  const cap = byId("cloudbenchCoachCaption");
  if (cap) { cap.hidden = true; cap.textContent = ""; }

  if (!cloudbenchLoadedOnce || !frame.getAttribute("src")) {
    cloudbenchLoadedOnce = true;
    azureLab.ready = false;
    frame.addEventListener("load", azureLabSayHello, {once: true});
    frame.setAttribute("src", "/cloudbench/index.html#/");
  }
  if (avatarStyle === "off") applyAvatarStyle("duo");
  setProfessorAvatar("lab-ready");
  notice(t(`🧪 Azure Labo Practice ouvert : ${cloudbenchLabLabel(chosen)} — maintenez 🎤 sur l’avatar pour poser une question.`,
    `🧪 Azure Lab Practice open: ${cloudbenchLabLabel(chosen)} — hold 🎤 on the avatar to ask a question.`));
  if (!chosen && announce) {
    azureLabSpeak(t(
      "Voici Azure Labo Practice. Choisissez un exercice en haut, et je vous dirai où cliquer, étape par étape.",
      "Here is Azure Lab Practice. Pick an exercise at the top, and I will tell you where to click, step by step."
    ), activeLang);
  }
  azureLabStart(chosen, 1);
}

function closeCloudbenchLab() {
  const overlay = byId("cloudbenchLabOverlay");
  if (!overlay || overlay.hidden) return;
  azureLabPost("stop");
  stopSpeaking();
  overlay.hidden = true;
  document.body.classList.remove("cloudbench-lab-open");
  const held = azureLab.suspendedLesson;
  azureLab.suspendedLesson = null;
  if (held && held.lesson === activeProgressiveLesson && held.lesson.player.suspended
      && held.lesson.suspendToken === held.token && !held.lesson.player.signal.aborted) {
    if (held.lesson.boardCheckpoint) window.ProfesseurBoard?.restoreProgressiveCheckpoint?.(held.lesson.boardCheckpoint);
    notice(t("▶️ Le professeur reprend la leçon là où il s’était arrêté…",
      "▶️ Your teacher is resuming the lesson where it stopped…"));
    held.lesson.player.resumeFromInterruption();
    return;
  }
  if (!state.speech && player.paused) {
    setProfessorAvatar("hidden");
  }
}

window.addEventListener("message", event => {
  if (event.origin !== AZURE_LAB_ORIGIN) return;
  const msg = event.data;
  if (!msg || msg.source !== "azure-lab") return;
  if (event.source !== byId("cloudbenchFrame")?.contentWindow) return;
  const badge = byId("cloudbenchLiveBadge");
  if (msg.type === "ready") {
    azureLab.ready = true;
    if (Array.isArray(msg.scenarios)) mergeCloudbenchScenariosFromLab(msg.scenarios);
    clearInterval(azureLab.helloTimer);
    const p = azureLab.pending;
    azureLab.pending = null;
    if (p) azureLabStart(p.scenario, p.step);
    return;
  }
  if (msg.type === "step") {
    azureLab.lastStep = msg;
    cloudbenchLiveState.view = String(msg.target || "");
    if (badge) badge.textContent = t(`🟢 ${msg.title} · étape ${msg.step}/${msg.total}`, `🟢 ${msg.title} · step ${msg.step}/${msg.total}`);
    azureLabSpeak(String(msg.text || ""), msg.language === "en" ? "en" : "fr");
    return;
  }
  if (msg.type === "completed") {
    rememberCloudbenchFinished(String(msg.scenario || ""));
    azureLab.lastStep = null;
    if (badge) badge.textContent = t("🟢 Exercice terminé", "🟢 Exercise complete");
    azureLabSpeak(t(
      `Bravo, l’exercice « ${cloudbenchLabLabel(msg.scenario)} » est terminé. Vous pouvez en choisir un autre en haut, ou revenir au cours.`,
      `Well done, the exercise “${cloudbenchLabLabel(msg.scenario)}” is complete. You can pick another one at the top, or go back to the course.`
    ), byId("language")?.value === "en" ? "en" : "fr");
    return;
  }
  if (msg.type === "stopped") {
    azureLab.lastStep = null;
    if (badge) badge.textContent = t("🟢 Mode libre", "🟢 Free mode");
    return;
  }
  if (msg.type === "error") {
    notice(t(`Azure Labo Practice : ${msg.message || "erreur"}`, `Azure Lab Practice: ${msg.message || "error"}`));
  }
});

byId("readerOpenCloudLabBtn")?.addEventListener("click", () => {
  const matched = refreshCloudbenchCourseMatch();
  openCloudbenchLab({labId: matched?.id || "", announce: true});
});
byId("openCloudbenchFullBtn")?.addEventListener("click", () => {
  const matched = refreshCloudbenchCourseMatch();
  openCloudbenchLab({labId: matched?.id || "", announce: true});
});
byId("readerLabInviteLaunchBtn")?.addEventListener("click", () => {
  const banner = byId("readerLabInviteBanner");
  openCloudbenchLab({labId: banner?.dataset.labId || "", announce: true});
});
byId("readerLabInviteDismissBtn")?.addEventListener("click", () => {
  if (byId("readerLabInviteBanner")) byId("readerLabInviteBanner").hidden = true;
});
byId("closeCloudbenchLabBtn")?.addEventListener("click", closeCloudbenchLab);

renderCloudbenchLabSelect();
renderCloudbenchExerciseGroups();

document.querySelectorAll("#cloudbenchLabCards [data-launch-cloudbench-lab]").forEach(btn => {
  btn.addEventListener("click", () => {
    openCloudbenchLab({labId: btn.dataset.launchCloudbenchLab || "", announce: true});
  });
});

function syncCloudbenchLanguage(lang) {
  const safe = lang === "en" ? "en" : "fr";
  const langSel = byId("cloudbenchLangSelect");
  if (langSel) langSel.value = safe;
  if (!azureLab.ready) return;
  const step = azureLab.lastStep;
  if (azureLab.current && step) azureLabStart(azureLab.current, step.step);
  else azureLabPost("hello", {interfaceLanguage: safe});
}

byId("cloudbenchLangSelect")?.addEventListener("change", event => {
  syncCloudbenchLanguage(event.target.value === "en" ? "en" : "fr");
});

byId("language")?.addEventListener("change", () => {
  syncCloudbenchLanguage(byId("language")?.value || "fr");
  matchVoiceToProfessor();  // Atlas stays a man in both languages (Rémy <-> Andrew)
});

byId("cloudbenchLabSelect")?.addEventListener("change", event => {
  const value = String(event.target.value || "free");
  azureLabStart(value === "free" ? "" : value, 1);
});

byId("cloudbenchCoachNextBtn")?.addEventListener("click", () => {
  if (azureLab.lastStep) azureLabPost("next");
});

byId("cloudbenchVerifyBtn")?.addEventListener("click", () => {
  const step = azureLab.lastStep;
  if (step?.text) azureLabSpeak(String(step.text), step.language === "en" ? "en" : "fr");
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape" && byId("cloudbenchLabOverlay") && !byId("cloudbenchLabOverlay").hidden) {
    closeCloudbenchLab();
  }
});

// Keep CloudBench lab recommendation badge updated whenever a document or page loads
byId("documents")?.addEventListener("change", () => { setTimeout(() => refreshCloudbenchCourseMatch(), 350); });
byId("learnUnits")?.addEventListener("change", () => { setTimeout(() => refreshCloudbenchCourseMatch(), 350); });

byId("avatarAskBtn")?.addEventListener("click", () => {
  const micBtn = byId("avatarMicBtn");
  const understanding = byId("boardUnderstanding");
  const input = byId("boardOwnAnswer");
  if (understanding && input && !chapterQuestions && understanding.hidden && state.doc) {
    if (player && !player.paused) player.pause();
    const page=selectedPage();
    void offerChapterQuestions({start:page,end:page},activeLessonSeq,true);
    input.focus();
    return;
  }
  if (understanding && input) {
    if (player && !player.paused) player.pause();
    understanding.hidden = false;
    input.focus();
    input.scrollIntoView({block: "nearest"});
  } else if (micBtn) {
    micBtn.click();
  }
});

function updateProfessorProviderStatus(info = {}) {
  const el = byId("aiProviderStatus");
  if (!el) return;
  const provider = String(info.provider || "");
  const fallback = Boolean(info.provider_fallback || info.fallback_used);
  const cloud = provider && provider !== "ollama" && provider !== "local";
  if (fallback) {
    el.dataset.providerStatus = "fallback";
    el.textContent = t(`Secours local actif après échec cloud (${info.provider_fallback_reason || "politique de secours autorisée"}).`,
      `Local fallback active after cloud failure (${info.provider_fallback_reason || "authorized fallback policy"}).`);
  } else if (cloud) {
    el.dataset.providerStatus = "cloud";
    el.textContent = t(`Traitement cloud actif — fournisseur ${provider} · consentement explicite requis · infrastructure documentaire locale.`,
      `Cloud processing active — provider ${provider} · explicit consent required · local documentary infrastructure.`);
  } else if (provider) {
    el.dataset.providerStatus = "local";
    el.textContent = t("Traitement local actif — aucune donnée envoyée à un fournisseur externe.",
      "Local processing active — no data sent to an external provider.");
  }
}

async function syncAiGovernanceUi() {
  const group = byId("aiGovernanceGroup");
  if (!group) return;
  try {
    const data = await api("/settings/ai-governance");
    state.aiGovernance = data;
    updateHudEngine();
    state.agentRoutingReady = Boolean(data.agent_models);
    const mode = data.mode || "local";
    const radio = group.querySelector(`input[name="aiGovernanceMode"][value="${mode}"]`);
    if (radio) radio.checked = true;
    const auth = byId("aiRemoteAuthorized");
    if (auth) auth.checked = Boolean(data.remote_authorized);
    const fb = byId("aiFallbackLocal");
    if (fb) fb.checked = data.fallback_to_local_on_limit !== false;
    const cap = byId("aiBudgetUsd");
    if (cap && data.budget_usd != null) cap.value = String(data.budget_usd);
    const op = data.operating_mode || (mode === "local" ? "local_only" : mode === "hybrid" ? "hybrid_auto" : "cloud_preferred");
    const badge = byId("aiModeStatusBadge");
    if (badge) badge.textContent = op === "local_only" ? t("Local uniquement", "Local only") : op === "hybrid_auto" ? t("Hybride auto", "Hybrid auto") : t("Cloud préféré", "Cloud preferred");
    [["aiDailyLimitUsd", "daily_limit_usd"], ["aiMonthlyLimitUsd", "monthly_limit_usd"],
     ["aiSessionLimitUsd", "session_limit_usd"], ["aiPerRequestLimitUsd", "per_request_limit_usd"]].forEach(([id, key]) => {
      const field = byId(id);
      if (field && data[key] != null) field.value = String(data[key]);
    });
    const ps = byId("aiProviderStatus");
    if (ps) {
      if (op === "local_only" || !data.remote_authorized) {
        ps.dataset.providerStatus = "local";
        ps.textContent = op === "local_only"
          ? t("Traitement local actif — aucune donnée envoyée à un fournisseur externe.", "Local processing active — no data sent to an external provider.")
          : t("Consentement cloud non accordé — traitement local uniquement tant que l’autorisation n’est pas cochée.", "Cloud consent not granted — local processing only until authorization is checked.");
      } else if (data.budget && Number(data.budget.remaining_usd || 0) <= 0) {
        ps.dataset.providerStatus = "budget_exhausted";
        ps.textContent = t("Budget API épuisé — nouvelles requêtes payantes bloquées ; secours local si autorisé.",
          "API budget exhausted — new paid requests blocked; local fallback if authorized.");
      }
    }
    const summary = byId("aiBudgetSummary");
    if (summary && data.budget) {
      const b = data.budget;
      summary.textContent = t(
        `Mode ${op || mode} — ${Number(b.spent_usd || 0).toFixed(4)} $ estimé · aujourd'hui ${Number(b.daily_spent_usd || 0).toFixed(4)} $ · ${Number(b.remaining_usd || 0).toFixed(2)} $ restant (estimation interne, zéro recharge auto).`,
        `Mode ${op || mode} — $${Number(b.spent_usd || 0).toFixed(4)} est. spent · today $${Number(b.daily_spent_usd || 0).toFixed(4)} · $${Number(b.remaining_usd || 0).toFixed(2)} remaining (internal estimate, no auto-recharge).`
      );
    }
  } catch {}
}

byId("aiBudgetPreset")?.addEventListener("change", event => {
  const v = event.target.value;
  if (v !== "custom" && byId("aiBudgetUsd")) byId("aiBudgetUsd").value = v;
});

byId("applySettings")?.addEventListener("click", () => {
  const group = byId("aiGovernanceGroup");
  if (!group) return;
  const mode = group.querySelector('input[name="aiGovernanceMode"]:checked')?.value || "local";
  const agent_routing = {};
  document.querySelectorAll("#agentRoutingGrid select[data-agent-role]").forEach(sel => {
    agent_routing[sel.dataset.agentRole] = sel.value || "ollama";
  });
  const payload = {
    mode,
    remote_authorized: Boolean(byId("aiRemoteAuthorized")?.checked) && mode !== "local",
    fallback_to_local_on_limit: byId("aiFallbackLocal")?.checked !== false,
    budget_usd: Number(byId("aiBudgetUsd")?.value || 5),
    daily_limit_usd: Number(byId("aiDailyLimitUsd")?.value || 0),
    monthly_limit_usd: Number(byId("aiMonthlyLimitUsd")?.value || 0),
    session_limit_usd: Number(byId("aiSessionLimitUsd")?.value || 0),
    per_request_limit_usd: Number(byId("aiPerRequestLimitUsd")?.value || 0),
    agent_models: Object.fromEntries(Array.from(document.querySelectorAll("#agentRoutingGrid input[data-model-role]"),
      field => [field.dataset.modelRole, field.value.trim()])),
    ...(Object.keys(agent_routing).length ? {agent_routing} : {}),
  };
  void api("/settings/ai-governance", {data: payload}).then(() => syncAiGovernanceUi()).catch(() => {});
});

async function syncProviderKeysAndVoicesUi() {
  try {
    const statuses = await api("/settings/provider-keys/status");
    Object.entries(statuses || {}).forEach(([prov, info]) => {
      const badge = document.querySelector(`[data-status-for="${prov}"]`);
      if (badge) {
        badge.textContent = info.configured ? t("Clé enregistrée (DPAPI)", "Key saved (DPAPI)") : t("Non configurée", "Not configured");
        badge.classList.toggle("is-configured", Boolean(info.configured));
      }
    });
  } catch {}

  const routingGrid = byId("agentRoutingGrid");
  if (routingGrid) {
    try {
      const gov = await api("/settings/ai-governance");
      const labels = {
        document: "1. Agent documentaire",
        translation: "2. Agent traduction",
        pedagogy: "3. Agent pédagogique",
        illustration: "4. Agent illustration",
        composition: "5. Agent composition",
        voice: "6. Agent vocal (texte)",
        evaluation: "7. Agent évaluation",
        quality: "8. Agent contrôle qualité",
      };
      const providers = ["ollama", "deepseek", "qwen", "groq", "gemini", "mistral"];
      routingGrid.innerHTML = "";
      Object.entries(labels).forEach(([role, label]) => {
        const row = document.createElement("div");
        row.className = "agent-routing-row";
        const span = document.createElement("span");
        span.textContent = label;
        const sel = document.createElement("select");
        sel.dataset.agentRole = role;
        providers.forEach(p => {
          const opt = document.createElement("option");
          opt.value = p;
          opt.textContent = p === "ollama" ? "Ollama (Local)" : p.toUpperCase();
          if ((gov.agent_routing?.[role] || "ollama") === p) opt.selected = true;
          sel.append(opt);
        });
        const modelInput = document.createElement("input");
        modelInput.dataset.modelRole = role;
        modelInput.placeholder = t("Modèle par défaut", "Default model");
        modelInput.setAttribute("aria-label",label+" · "+modelInput.placeholder);
        modelInput.maxLength=100;
        modelInput.value = gov.agent_models?.[role] || "";
        sel.addEventListener("change",()=>{modelInput.value=""});
        const usage=node("small");
        const calls=(gov.budget?.recent_entries||[]).filter(entry=>entry.agent===role);
        const last=calls.at(-1);
        usage.textContent=last ? [
          last.provider+" / "+last.model, calls.length+t(" requêtes"," requests"),
          calls.reduce((sum,c)=>sum+c.input_tokens+c.output_tokens,0)+" tokens"+(calls.some(c=>c.estimated)?" ≈":""),
          "$"+calls.reduce((sum,c)=>sum+c.estimated_usd,0).toFixed(6),
          calls.filter(c=>c.failed).length+t(" erreurs"," errors"),
          last.provider!==sel.value?t("Écart avec la sélection","Selection differs"):""
        ].filter(Boolean).join(" · ") : t("Aucun appel mesuré","No measured calls");
        row.append(span, sel, modelInput, usage);
        routingGrid.append(row);
      });
    } catch {}
  }

  const langSel = byId("curatedVoiceLang");
  const voiceSel = byId("curatedVoiceSelect");
  if (langSel && voiceSel) {
    const refreshCuratedVoices = async () => {
      try {
        const lang = langSel.value === "en" ? "en" : "fr";
        const cat = await api(`/voices/catalog?language=${lang}`);
        voiceSel.innerHTML = "";
        (cat.voices || []).filter(v => v.available).forEach(v => {
          const opt = document.createElement("option");
          opt.value = JSON.stringify({engine: v.engine, id: v.id, language: v.language});
          opt.textContent = `${v.name} · ${v.mode === "local" ? "Local" : "En ligne"}`;
          voiceSel.append(opt);
        });
      } catch {}
    };
    if (!langSel.dataset.bound) {
      langSel.dataset.bound = "1";
      langSel.addEventListener("change", () => void refreshCuratedVoices());
    }
    await refreshCuratedVoices();
  }
}

byId("apiKeysCentralGrid")?.addEventListener("click", async event => {
  const btn = event.target.closest("button");
  if (!btn) return;
  const msg = byId("apiKeyActionMsg");
  if (btn.dataset.toggleFor) {
    const input = document.querySelector(`[data-key-for="${btn.dataset.toggleFor}"]`);
    if (input) input.type = input.type === "password" ? "text" : "password";
  } else if (btn.dataset.saveFor) {
    const prov = btn.dataset.saveFor;
    const input = document.querySelector(`[data-key-for="${prov}"]`);
    const val = (input?.value || "").trim();
    if (!val) { if (msg) msg.textContent = t("Saisissez une clé API valide.", "Enter a valid API key."); return; }
    try {
      await api("/settings/provider-key", {data: {provider: prov, api_key: val}});
      if (input) input.value = "";
      if (msg) msg.textContent = t(`Clé ${prov.toUpperCase()} enregistrée de manière chiffrée (DPAPI).`, `${prov.toUpperCase()} key saved securely (DPAPI).`);
      await syncProviderKeysAndVoicesUi();
    } catch (err) {
      if (msg) msg.textContent = err?.message || "Erreur d'enregistrement.";
    }
  } else if (btn.dataset.delFor) {
    const prov = btn.dataset.delFor;
    try {
      await api(`/settings/provider-key/${prov}`, {method: "DELETE"});
      if (msg) msg.textContent = t(`Clé ${prov.toUpperCase()} supprimée.`, `${prov.toUpperCase()} key deleted.`);
      await syncProviderKeysAndVoicesUi();
    } catch {}
  } else if (btn.dataset.testFor) {
    const prov = btn.dataset.testFor;
    if (msg) msg.textContent = t(`Test de connexion ${prov.toUpperCase()}…`, `Testing ${prov.toUpperCase()} connection…`);
    try {
      const res = await api("/settings/provider-key/test", {data: {provider: prov, consent: true}});
      if (msg) msg.textContent = `${prov.toUpperCase()} : ${res.detail || (res.ok ? "OK" : "Échec")}`;
    } catch (err) {
      if (msg) msg.textContent = `${prov.toUpperCase()} : ${err?.message || "Échec du test"}`;
    }
  }
});

byId("applyRecommendedHybridBtn")?.addEventListener("click", () => {
  const recommended = {
    document: "ollama",
    translation: "ollama",
    pedagogy: "deepseek",
    illustration: "deepseek",
    composition: "deepseek",
    voice: "ollama",
    evaluation: "ollama",
    quality: "deepseek",
  };
  const hybridRadio = document.querySelector('#aiGovernanceGroup input[name="aiGovernanceMode"][value="hybrid"]');
  if (hybridRadio) hybridRadio.checked = true;
  document.querySelectorAll("#agentRoutingGrid select[data-agent-role]").forEach(sel => {
    const role = sel.dataset.agentRole;
    if (role && recommended[role] && sel.value!==recommended[role]) {sel.value = recommended[role];sel.dispatchEvent(new Event("change"));}
  });
  const hint = byId("agentRoutingHint");
  if (hint) {
    hint.textContent = t(
      "Profil hybride recommandé appliqué (personnalisable). Cochez l'autorisation distante si souhaité, puis cliquez sur Appliquer.",
      "Recommended hybrid profile applied (customizable). Check remote authorization if desired, then click Apply."
    );
  }
});

byId("resetLocalRoutingBtn")?.addEventListener("click", () => {
  const localRadio = document.querySelector('#aiGovernanceGroup input[name="aiGovernanceMode"][value="local"]');
  if (localRadio) localRadio.checked = true;
  const auth = byId("aiRemoteAuthorized");
  if (auth) auth.checked = false;
  document.querySelectorAll("#agentRoutingGrid select[data-agent-role]").forEach(sel => {
    if(sel.value!=="ollama"){sel.value = "ollama";sel.dispatchEvent(new Event("change"));}
  });
  const hint = byId("agentRoutingHint");
  if (hint) {
    hint.textContent = t(
      "Tous les agents sont remis en mode Local (Ollama · 0 $ d'API). Cliquez sur Appliquer pour enregistrer.",
      "All agents reset to Local (Ollama · $0 API). Click Apply to save."
    );
  }
});

byId("curatedVoicePreviewBtn")?.addEventListener("click", async () => {
  const voiceSel = byId("curatedVoiceSelect");
  if (!voiceSel?.value) return;
  try {
    const chosen = JSON.parse(voiceSel.value);
    const sample = chosen.language === "en"
      ? "Hello, I am your Professoria tutor. Today we explore Microsoft Intune, Entra ID, and TCP/IP clearly."
      : "Bonjour, je suis votre professeur Professoria. Aujourd’hui, nous étudions Microsoft Intune, Entra ID et TCP/IP clairement.";
    await playTutorReply({text: sample, language: chosen.language, engineOverride: chosen.engine, voiceOverride: chosen.id});
  } catch {}
});

byId("language").value = localStorage.getItem("studyLanguage") === "en" ? "en" : "fr";
optionList(byId("profile"), profiles.map(p => [p.key, p.name]), localStorage.getItem("studyActive"));
window.applyProfileTheme?.();
refreshLanguage();
run(async () => {
  const loadingSettings = api("/settings").then(settings => {state.settings = settings; refreshSettings();});
  await Promise.all([loadLibrary(), loadingSettings, syncAiGovernanceUi(), syncProviderKeysAndVoicesUi()]);
});

// ---- First-launch student profile (owner request, 23 Dec 2026) ----
// Shown once per study profile, before the guided tour, when that profile has neither answers
// nor an "answer later". Answers are stored in the profile's own SQLite database.
function applyStudentProfile(p) {
  if (!p) return;
  if (p.language && p.language !== byId("language").value) {
    byId("language").value = p.language;
    byId("language").dispatchEvent(new Event("change"));
  }
  if (p.level && byId("level")) byId("level").value = p.level;
  if (p.voice) {
    localStorage.setItem(preference("professorVoiceExplicit"), "yes");
    matchVoiceToProfessor(p.voice);
  }
  if (p.avatar) applyAvatarStyle(p.avatar);
  const name = String(p.name || "").trim().slice(0, 50);
  const entry = profiles.find(item => item.key === selection());
  if (name && entry && entry.name !== name) {
    entry.name = name;
    localStorage.setItem("studyProfiles", JSON.stringify(profiles));
    optionList(byId("profile"), profiles.map(item => [item.key, item.name]), selection());
  }
  syncConfiguredVoicePill({notify: false});
}
// The student's answers act on the lessons (owner, 24 Dec 2026). The course content never changes:
// the server adds style guidance to the professor's prompt; here the daily time and the subjects.
let studentProfileAnswers = null;
async function loadStudentProfileAnswers() {
  try {
    const stored = await api("/student-profile");
    studentProfileAnswers = stored?.exists && !stored.skipped ? stored.profile : null;
  } catch { studentProfileAnswers = null; }
  markProfileSubjects();
}
const PROFILE_SUBJECT_TOPICS = {
  cloud: ["azure", "m365", "google cloud", "kubernetes", "cloud practitioner", "ec2", "s3", "vpc", "lambda", "cloud+"],
  security: ["security", "securite", "iam", "security+", "cysa+", "pentest+", "securityx"],
  code: ["dotnet", "github", "python", "javascript", "web", "git", "devops"],
  data: ["ai", "machine learning", "bases de donnees", "data+", "bedrock"],
  science: ["ai", "machine learning"],
};
function markProfileSubjects() {
  const wanted = new Set((studentProfileAnswers?.subjects || []).flatMap(subject => PROFILE_SUBJECT_TOPICS[subject] || []));
  for (const group of ["msLearnChips", "openLearnChips", "awsLearnChips", "comptiaLearnChips"]) {
    const box = byId(group);
    if (!box) continue;
    const chips = [...box.querySelectorAll("button.ms-chip")];
    chips.forEach((chip, index) => { if (!chip.dataset.homeOrder) chip.dataset.homeOrder = String(index); });
    const topic = chip => chip.dataset.msTopic ?? chip.dataset.openTopic ?? chip.dataset.awsTopic ?? chip.dataset.comptiaTopic ?? "";
    const picked = chip => topic(chip) !== "" && wanted.has(topic(chip));
    chips.sort((x, y) => (picked(y) - picked(x)) || (Number(x.dataset.homeOrder) - Number(y.dataset.homeOrder)));
    // « Tous » stays first; the student's subjects come right after it.
    const all = chips.find(chip => topic(chip) === "");
    if (all) { chips.splice(chips.indexOf(all), 1); chips.unshift(all); }
    chips.forEach(chip => {
      chip.classList.toggle("is-for-you", picked(chip));
      if (picked(chip)) chip.title = t("Choisi dans ton profil", "From your profile");
      else if (chip.title === t("Choisi dans ton profil", "From your profile") || chip.title === "From your profile" || chip.title === "Choisi dans ton profil") chip.removeAttribute("title");
      box.appendChild(chip);
    });
  }
}
// Daily study time: from the first lesson of the day, a gentle reminder once the student's
// minutes are done. The lesson is never cut.
function studyDayKey() { return preference("studyDay"); }
function noteLessonStartForDailyTime() {
  const minutes = Number(studentProfileAnswers?.minutesPerDay || 0);
  if (!minutes) return;
  const today = new Date().toISOString().slice(0, 10);
  let day = null;
  try { day = JSON.parse(localStorage.getItem(studyDayKey()) || "null"); } catch {}
  if (!day || day.date !== today) localStorage.setItem(studyDayKey(), JSON.stringify({date: today, startedAt: Date.now(), warned: false}));
}
function showStudyTimeReminder(minutes) {
  let toast = byId("studyTimeToast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "studyTimeToast";
    toast.setAttribute("role", "status");
    toast.style.cssText = "position:fixed;right:1.2rem;bottom:1.2rem;z-index:9000;max-width:22rem;padding:.85rem 1rem;border-radius:14px;"
      + "background:var(--panel,var(--surface-strong,#101826));color:var(--ink,#eef);border:1px solid var(--accent,#3df0bd);box-shadow:0 .6rem 2rem rgba(0,0,0,.45);font-size:.95rem;line-height:1.4";
    document.body.appendChild(toast);
  }
  toast.textContent = t(`Tu as fait tes ${minutes} minutes du jour. Tu peux t'arrêter ici, ou continuer si tu en as envie.`,
    `You've done your ${minutes} minutes for today. You can stop here, or keep going if you like.`);
  toast.hidden = false;
  clearTimeout(showStudyTimeReminder.timer);
  showStudyTimeReminder.timer = setTimeout(() => { toast.hidden = true; }, 20000);
}
setInterval(() => {
  const minutes = Number(studentProfileAnswers?.minutesPerDay || 0);
  if (!minutes) return;
  let day = null;
  try { day = JSON.parse(localStorage.getItem(studyDayKey()) || "null"); } catch {}
  if (!day || day.warned || day.date !== new Date().toISOString().slice(0, 10)) return;
  if (Date.now() - Number(day.startedAt || 0) < minutes * 60000) return;
  day.warned = true;
  localStorage.setItem(studyDayKey(), JSON.stringify(day));
  showStudyTimeReminder(minutes);
}, 30000);
async function openStudentWelcome({force = false} = {}) {
  const welcome = window.ProfesseurWelcome;
  if (!welcome) return;
  let stored = null;
  try { stored = await api("/student-profile"); } catch { stored = null; }
  if (!force && (!stored || stored.exists)) { welcome.pending = false; return; }
  welcome.pending = true;
  welcome.open({profileKey: selection(), saved: stored?.profile || null, language: byId("language").value});
}
window.addEventListener("professeur:profil", async event => {
  event.preventDefault();  // the app opens the study space itself
  const {skipped, profile} = event.detail || {};
  try {
    const stored = await api("/student-profile", {data: {skipped: Boolean(skipped), profile: skipped ? null : profile}});
    if (!skipped) applyStudentProfile(stored.profile);
    studentProfileAnswers = stored?.exists && !stored.skipped ? stored.profile : null;
    markProfileSubjects();
    notice(skipped ? t("Tu pourras répondre plus tard avec le bouton 👤.", "You can answer later with the 👤 button.")
      : t("Profil enregistré.", "Profile saved."));
  } catch (error) {
    notice(error.message);
  }
  window.ProfesseurWelcome?.close();
  const welcome = window.ProfesseurWelcome;
  const firstTime = welcome?.pending;
  if (welcome) welcome.pending = false;
  const tour = window.ProfesseurOnboardingTour;
  if (firstTime && tour && !tour.isDone?.() && !navigator.webdriver) setTimeout(() => tour.start(), 400);
});
byId("openStudentProfileBtn")?.addEventListener("click", () => run(() => openStudentWelcome({force: true})));
if (window.ProfesseurWelcome) window.ProfesseurWelcome.pending = !navigator.webdriver || /[?&]welcome=1/.test(location.search);
if (window.ProfesseurWelcome?.pending) void openStudentWelcome();
void loadStudentProfileAnswers();
syncDeleteProfileButton();

// Owner 2026-12-22: the professor's window floats over the board and can be dragged anywhere;
// where it was put is remembered for this browser.
(() => {
  const mount = byId("boardAvatarMount");
  if (!mount || !boardPanel) return;
  const KEY = "boardAvatarPosition";
  const floating = () => boardPanel.classList.contains("is-guided-board") && getComputedStyle(mount).position === "fixed";
  const place = (left, top) => {
    const box = mount.getBoundingClientRect();
    left = Math.min(Math.max(4, left), window.innerWidth - box.width - 4);
    top = Math.min(Math.max(4, top), window.innerHeight - box.height - 4);
    mount.style.setProperty("left", left + "px", "important");
    mount.style.setProperty("top", top + "px", "important");
    mount.style.setProperty("right", "auto", "important");
    mount.style.setProperty("bottom", "auto", "important");
    // The slide keeps its words clear of the professor: it is drawn again after a move.
    if (Math.abs(box.left - left) > 2 || Math.abs(box.top - top) > 2) boardPanel.dispatchEvent(new CustomEvent("board-teacher-moved"));
    return {left, top};
  };
  // Owner recording 29 Dec: a place chosen on the empty board later hid the picture and the
  // end of the sentence. That place is kept, except while it covers something to read.
  const covers = (left, top) => {
    const own = mount.getBoundingClientRect();
    return ["boardNarrationFigure", "boardSpokenTranscript", "boardProgressivePlan", "boardUnderstanding"].some(id => {
      const box = byId(id)?.getBoundingClientRect();
      return box && box.width > 0 && box.height > 0 && left < box.right && left + own.width > box.left
        && top < box.bottom && top + own.height > box.top;
    });
  };
  const restore = () => {
    if (!floating()) { ["left", "top", "right", "bottom"].forEach(name => mount.style.removeProperty(name)); return; }
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(KEY) || "null"); } catch {}
    if (saved) {
      const put = place(saved.x * window.innerWidth, saved.y * window.innerHeight);
      if (!covers(put.left, put.top)) return;
    }
    // Agent 4: by default the professor sits in the board's bottom-right corner (slides fill
    // from the top, so it is the emptiest place), not over the step strip, subtitle or player.
    const board = byId("boardSvg")?.getBoundingClientRect();
    const own = mount.getBoundingClientRect();
    if (board && board.width > 0) place(board.right - own.width - 10, board.bottom - own.height - 10);
  };
  let drag = null;
  mount.addEventListener("pointerdown", event => {
    if (!floating() || event.button !== 0 || event.target.closest("button, a, input, select, textarea, label")) return;
    const box = mount.getBoundingClientRect();
    drag = {dx: event.clientX - box.left, dy: event.clientY - box.top, id: event.pointerId};
    mount.setPointerCapture(event.pointerId);
    mount.classList.add("is-dragging");
    event.preventDefault();
  });
  mount.addEventListener("pointermove", event => {
    if (drag && event.pointerId === drag.id) place(event.clientX - drag.dx, event.clientY - drag.dy);
  });
  const end = event => {
    if (!drag || event.pointerId !== drag.id) return;
    drag = null;
    mount.classList.remove("is-dragging");
    const box = mount.getBoundingClientRect();
    localStorage.setItem(KEY, JSON.stringify({x: box.left / window.innerWidth, y: box.top / window.innerHeight}));
  };
  mount.addEventListener("pointerup", end);
  mount.addEventListener("pointercancel", end);
  window.addEventListener("resize", restore);
  new MutationObserver(restore).observe(boardPanel, {attributes: true, attributeFilter: ["class"]});
  new MutationObserver(restore).observe(mount, {childList: true});
  // the board gets its size after the lesson opens: place the professor again then
  // (and when the picture or the spoken sentence appears, moves the rows or changes size)
  if (window.ResizeObserver && byId("boardSvg")) {
    const watch = new ResizeObserver(() => { if (!drag) restore(); });
    const follow = () => ["boardSvg", "boardNarrationFigure", "boardSpokenTranscript"].forEach(id => {
      if (byId(id)) watch.observe(byId(id));
    });
    follow();
    const rows = byId("boardNarrationCaption")?.parentNode;
    if (rows) new MutationObserver(() => { follow(); if (!drag) restore(); }).observe(rows, {childList: true});
  }
})();

/* ───────────── GENERAL COURSE SEARCH (all sites at once) & LINK-ONLY SITES (Alison, Cursa) ─────────────
   The search in each platform panel stays as it is; this one looks in every source together.
   Alison and Cursa are link-only: their terms forbid copying their courses, so a course opens on
   the site itself and is never imported. */
const COURSE_SEARCH_PLATFORMS = [
  ["library", "Mes cours", "My courses"],
  ["microsoft", "Microsoft", "Microsoft"],
  ["google", "Google", "Google"],
  ["aws", "AWS", "AWS"],
  ["comptia", "CompTIA", "CompTIA"],
  ["open", "Python · MDN · K8s · Git", "Python · MDN · K8s · Git"],
  ["novasavo", "NovaSavo", "NovaSavo"],
  ["alison", "Alison", "Alison"],
  ["cursa", "Cursa", "Cursa"],
];
const courseSearch = {query: "", filter: "all", data: null, seq: 0};

function courseSearchLabel(key) {
  const row = COURSE_SEARCH_PLATFORMS.find(([k]) => k === key);
  return row ? t(row[1], row[2]) : key;
}

function openGlobalSearchDialog() {
  const dialog = byId("globalSearchDialog");
  if (dialog && !dialog.open) dialog.showModal();
}

function courseSearchCard(item, platform) {
  const card = node("article", undefined, "ms-card global-search-card");
  card.dataset.platform = platform;
  const badges = node("div", undefined, "ms-card-badges");
  badges.append(node("span", courseSearchLabel(platform), "ms-badge global-search-source"));
  if (platform === "alison" || platform === "cursa") {
    badges.append(node("span", t("Sur le site", "On the site"), "ms-badge"));
    if (item.language) badges.append(node("span", item.language === "fr" ? "FR" : "EN", "ms-badge"));
    if (item.duration) badges.append(node("span", item.duration, "ms-badge"));
  } else if (platform !== "library") {
    badges.append(node("span", t("Gratuit", "Free"), "ms-badge ms-badge-free"));
    const duration = typeof item.duration === "number" ? formatLearnDuration(item.duration) : "";
    if (duration) badges.append(node("span", duration, "ms-badge"));
    if (item.levels?.[0]) badges.append(node("span", item.levels[0], "ms-badge"));
  }
  card.append(badges, node("h3", item.title || ""));
  if (item.summary) card.append(node("p", item.summary, "ms-card-summary"));
  const actions = node("div", undefined, "ms-card-actions");
  const external = (label, href) => {
    const a = node("a", label, "ms-card-link");
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  };
  if (platform === "alison" || platform === "cursa") {
    const open = external(t("Ouvrir sur ", "Open on ") + courseSearchLabel(platform) + " ↗", item.url);
    open.classList.add("primary-link");
    actions.append(open);
  } else if (platform === "library" || item.imported_id) {
    const openBtn = button(t("✓ Ouvrir dans Professeur IA", "✓ Open in Professeur IA"), () => {
      byId("globalSearchDialog")?.close();
      void openImportedLearnCourse(item.imported_id, item.title);
    });
    openBtn.classList.add("ms-open-imported");
    actions.append(openBtn);
  } else if (platform === "novasavo") {
    const importBtn = button(t("Importer et étudier", "Import & study"), () => {
      byId("globalSearchDialog")?.close();
      void importNovaSavoCourse(item.url, importBtn);
    });
    importBtn.classList.add("primary");
    actions.append(importBtn, external(t("Ouvrir sur NovaSavo ↗", "Open on NovaSavo ↗"), item.url));
  } else {
    const importBtn = button(t("Importer et étudier", "Import & study"), () => {
      byId("globalSearchDialog")?.close();
      void handleCourseAction(item, importBtn);
    });
    importBtn.classList.add("primary");
    actions.append(importBtn, external((item.provider_name || courseSearchLabel(platform)) + " ↗", item.official_url || item.url));
  }
  card.append(actions);
  return card;
}

function renderCourseSearch() {
  const data = courseSearch.data;
  const filters = byId("globalSearchFilters");
  const results = byId("globalSearchResults");
  const status = byId("globalSearchStatus");
  if (!data || !filters || !results) return;
  const groups = data.groups || [];
  const shown = groups.filter(g => courseSearch.filter === "all" || g.platform === courseSearch.filter);
  const chip = (key, label, count) => {
    const c = button(label + " (" + count + ")", () => { courseSearch.filter = key; renderCourseSearch(); });
    c.className = "ms-chip" + (courseSearch.filter === key ? " is-active" : "");
    c.dataset.searchFilter = key;
    c.disabled = key !== "all" && !count;
    return c;
  };
  filters.replaceChildren(
    chip("all", t("Tout", "All"), data.total || 0),
    ...groups.map(g => chip(g.platform, courseSearchLabel(g.platform), g.total || 0))
  );
  const failed = Object.keys(data.errors || {}).map(courseSearchLabel);
  status.textContent = (data.total
    ? t(data.total + " cours trouvés pour « " + data.query + " »", data.total + " courses found for “" + data.query + "”")
    : t("Aucun cours trouvé pour « " + data.query + " ».", "No course found for “" + data.query + "”."))
    + (failed.length ? t(" · Indisponible pour l’instant : ", " · Not reachable right now: ") + failed.join(", ") : "");
  results.replaceChildren(...shown.filter(g => g.items?.length || g.search_url).map(g => {
    const section = node("section", undefined, "global-search-group");
    section.dataset.platform = g.platform;
    const head = node("div", undefined, "global-search-group-head");
    head.append(node("h3", courseSearchLabel(g.platform) + " · " + g.total));
    const preview = courseSearch.filter === "all" && (g.items?.length || 0) > 6;
    const items = preview ? g.items.slice(0, 6) : (g.items || []);
    if (g.total > items.length) head.append(node("span", t("les " + items.length + " premiers", "first " + items.length), "global-search-more"));
    if (preview) {
      const all = button(t("Voir plus de ", "More from ") + courseSearchLabel(g.platform), () => { courseSearch.filter = g.platform; renderCourseSearch(); });
      all.classList.add("global-search-see-all");
      head.append(all);
    }
    if (g.note) head.append(node("span", g.note, "global-search-note"));
    if (g.search_url) {
      const more = node("a", t("Chercher aussi sur ", "Search on ") + courseSearchLabel(g.platform) + " ↗", "ms-card-link");
      more.href = g.search_url;
      more.target = "_blank";
      more.rel = "noopener noreferrer";
      head.append(more);
    }
    const grid = node("div", undefined, "ms-learn-grid global-search-grid");
    grid.append(...items.map(item => courseSearchCard(item, g.platform)));
    section.append(head, grid);
    return section;
  }));
}

async function runCourseSearch(query, {filter = "all"} = {}) {
  const q = String(query || "").trim();
  if (!q) return;
  courseSearch.query = q;
  courseSearch.filter = filter;
  const seq = ++courseSearch.seq;
  openGlobalSearchDialog();
  byId("globalSearchDialogQuery").value = q;
  byId("globalCourseQuery").value = q;
  byId("globalSearchStatus").textContent = t("Recherche sur tous les sites…", "Searching every site…");
  byId("globalSearchResults").replaceChildren();
  byId("globalSearchFilters").replaceChildren();
  try {
    const data = await api("/learn/search-all?" + new URLSearchParams({q, language: byId("language").value}).toString());
    if (seq !== courseSearch.seq) return;
    courseSearch.data = data;
    renderCourseSearch();
  } catch (error) {
    if (seq === courseSearch.seq) byId("globalSearchStatus").textContent = error.message;
  }
}

async function openCourseSite(site) {
  const seq = ++courseSearch.seq;
  openGlobalSearchDialog();
  byId("globalSearchDialogQuery").value = "";
  byId("globalSearchStatus").textContent = t("Chargement…", "Loading…");
  byId("globalSearchResults").replaceChildren();
  byId("globalSearchFilters").replaceChildren();
  try {
    const data = await api("/learn/sites?" + new URLSearchParams({site, language: byId("language").value}).toString());
    if (seq !== courseSearch.seq) return;
    courseSearch.data = {query: "", total: data.total, errors: {}, groups: [{platform: site, total: data.total, items: data.items, note: data.note}]};
    courseSearch.filter = site;
    renderCourseSearch();
    byId("globalSearchStatus").textContent = t(data.total + " cours gratuits sur ", data.total + " free courses on ") + data.name
      + t(". Tapez un sujet pour chercher partout.", ". Type a topic to search every site.");
    const home = node("a", t("Ouvrir le site ", "Open the ") + data.name + t(" ↗", " site ↗"), "ms-card-link");
    home.href = data.home;
    home.target = "_blank";
    home.rel = "noopener noreferrer";
    byId("globalSearchStatus").append(" ", home);
  } catch (error) {
    if (seq === courseSearch.seq) byId("globalSearchStatus").textContent = error.message;
  }
}

byId("globalCourseSearch")?.addEventListener("submit", event => {
  event.preventDefault();
  void runCourseSearch(byId("globalCourseQuery").value);
});
byId("globalSearchDialogForm")?.addEventListener("submit", event => {
  event.preventDefault();
  void runCourseSearch(byId("globalSearchDialogQuery").value);
});
byId("closeGlobalSearch")?.addEventListener("click", () => byId("globalSearchDialog")?.close());
document.querySelectorAll("[data-course-site]").forEach(btn => {
  btn.addEventListener("click", () => void openCourseSite(btn.dataset.courseSite));
});
(() => {
  const input = byId("globalCourseQuery");
  if (!input) return;
  const setPlaceholder = () => {
    input.placeholder = t("Chercher un cours partout (ex. SQL)", "Search a course everywhere (e.g. SQL)");
    const dialogInput = byId("globalSearchDialogQuery");
    if (dialogInput) dialogInput.placeholder = t("Un sujet : SQL, Azure, Python, réseaux…", "A topic: SQL, Azure, Python, networking…");
  };
  setPlaceholder();
  byId("language")?.addEventListener("change", () => {
    setPlaceholder();
    if (byId("globalSearchDialog")?.open && courseSearch.data) renderCourseSearch();
  });
})();

// ---------------------------------------------------------------------------
// Notes (owner 27 Dec): autosave while typing, word count, clickable markers,
// and a "📝 Noter" button in the lesson and on videos.
// ---------------------------------------------------------------------------
const noteAutosave = {timer: 0, pending: null, saving: null, session: 0};

function noteClock() {
  return new Date().toLocaleTimeString(byId("language")?.value === "en" ? "en-CA" : "fr-CA", {hour: "2-digit", minute: "2-digit"});
}

function rememberSavedNote(saved, sameSession) {
  const notes = state.data?.notes;
  if (notes) {
    const found = notes.find(n => n.id === saved.id);
    if (found) Object.assign(found, {title: saved.title, content: saved.content, updated: saved.updated});
    else notes.push({id: saved.id, title: saved.title, content: saved.content, updated: saved.updated});
  }
  const selector = byId("noteSelector");
  if (selector) {
    let option = [...selector.options].find(o => o.value === saved.id);
    if (!option) {
      option = new Option(saved.title, saved.id);
      selector.append(option);
    }
    option.textContent = saved.title;
  }
  if (sameSession) {
    state.noteId = saved.id;
    if (selector) selector.value = saved.id;
    if (byId("deleteNoteBtn")) byId("deleteNoteBtn").hidden = false;
  }
}

async function flushNoteAutosave() {
  clearTimeout(noteAutosave.timer);
  const job = noteAutosave.pending;
  noteAutosave.pending = null;
  if (noteAutosave.saving) await noteAutosave.saving.catch(() => {});
  if (!job || !job.docId) return;
  const statusEl = byId("noteStatus");
  noteAutosave.saving = api("/study/notes", {
    data: {document_id: job.docId, id: job.id || null, title: job.title, content: job.content},
  }).then(saved => {
    if (job.docId === state.doc) rememberSavedNote(saved, job.session === noteAutosave.session);
    if (statusEl && job.docId === state.doc) statusEl.textContent = t("✓ Enregistré automatiquement à ", "✓ Autosaved at ") + noteClock();
    return saved;
  }).catch(error => {
    if (statusEl) statusEl.textContent = t("⚠ Pas encore enregistré : ", "⚠ Not saved yet: ") + (error?.message || "");
    noteAutosave.pending = noteAutosave.pending || job;
    throw error;
  });
  try { await noteAutosave.saving; } catch {} finally { noteAutosave.saving = null; }
}

function scheduleNoteAutosave() {
  const title = byId("noteTitle")?.value.trim() || "";
  const content = byId("noteContent")?.value || "";
  if (!state.doc || (!state.noteId && !title && !content.trim())) return;
  noteAutosave.pending = {docId: state.doc, session: noteAutosave.session, id: state.noteId || "", title: title || t("Note sans titre", "Untitled note"), content};
  if (byId("noteStatus")) byId("noteStatus").textContent = t("… enregistrement", "… saving");
  clearTimeout(noteAutosave.timer);
  noteAutosave.timer = setTimeout(() => void flushNoteAutosave(), 1200);
}

function updateNoteExtras() {
  const content = byId("noteContent")?.value || "";
  const words = content.split(/\s+/).filter(Boolean).length;
  if (byId("noteWordCount")) byId("noteWordCount").textContent = words ? t(`${words} mot(s)`, `${words} word(s)`) : "";
  const box = byId("noteBookmarks");
  if (!box) return;
  const marks = [];
  for (const line of content.split(/\r?\n/)) {
    const video = line.match(/🎬\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*·\s*(.*?)\s*—\s*(https?:\/\/\S+)/u);
    if (video) { marks.push({kind: "video", label: "🎬 " + video[1] + " · " + video[2].slice(0, 40), url: video[3]}); continue; }
    const page = line.match(/📍\s*(?:Page|p\.)\s*(\d+)/iu);
    if (page) marks.push({kind: "page", label: t("📍 Page ", "📍 Page ") + page[1], page: Number(page[1])});
  }
  box.hidden = !marks.length;
  box.replaceChildren();
  if (!marks.length) return;
  box.append(node("span", t("Repères :", "Markers:"), "note-bookmarks-label"));
  for (const mark of marks.slice(0, 40)) {
    box.append(button(mark.label, () => {
      if (mark.kind === "page") void navigateReaderPage(mark.page);
      else openYouTubeInApp(mark.url, mark.label.replace(/^🎬\s*[\d:]+\s*·\s*/, ""));
    }));
  }
}

byId("noteTitle")?.addEventListener("input", scheduleNoteAutosave);
byId("noteContent")?.addEventListener("input", () => { scheduleNoteAutosave(); updateNoteExtras(); });
// Switching note, starting a new one or leaving: save what was typed first (values were captured at typing time).
byId("noteSelector")?.addEventListener("change", () => { noteAutosave.session++; void flushNoteAutosave(); updateNoteExtras(); });
byId("newNoteBtn")?.addEventListener("click", () => { noteAutosave.session++; void flushNoteAutosave(); updateNoteExtras(); });
window.addEventListener("beforeunload", () => { if (noteAutosave.pending) void flushNoteAutosave(); });
byId("noteContent")?.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
    event.preventDefault();
    scheduleNoteAutosave();
    void flushNoteAutosave();
  }
});
const showNotesBase = showNotes;
showNotes = function (...args) {  // eslint-disable-line no-func-assign
  showNotesBase(...args);
  updateNoteExtras();
};

function formatVideoTime(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : String(m)) + ":" + String(sec).padStart(2, "0");
}

let quickNoteContext = null;
function openQuickNote(kind) {
  if (!state.doc) {
    notice(t("Ouvrez d’abord un cours.", "Open a course first."));
    return;
  }
  if (kind === "video" && activeInlineYouTube) {
    const secs = Math.floor(youTubePlayback.time || 0);
    const base = parseYouTubeUrl(activeInlineYouTube.url)?.watchUrl || activeInlineYouTube.url;
    const url = base + (base.includes("?") ? "&" : "?") + "t=" + secs + "s";
    const title = String(activeInlineYouTube.title || "YouTube").replace(/\s+/g, " ").slice(0, 80);
    quickNoteContext = {line: `🎬 ${formatVideoTime(secs)} · ${title} — ${url}`,
      where: t(`Vidéo « ${title} » à ${formatVideoTime(secs)}`, `Video “${title}” at ${formatVideoTime(secs)}`)};
    if (youTubePlayback.playing) byId("readerYoutubePauseBtn")?.click();
  } else {
    const page = selectedPage();
    quickNoteContext = {line: `📍 Page ${page}`, where: t(`Page ${page} du cours`, `Page ${page} of the course`)};
  }
  byId("quickNoteWhere").textContent = quickNoteContext.where;
  byId("quickNoteText").value = "";
  byId("quickNoteDialog").showModal();
  byId("quickNoteText").focus();
}

byId("quickNoteBtn")?.addEventListener("click", () => openQuickNote("page"));
byId("readerYoutubeNoteBtn")?.addEventListener("click", () => openQuickNote("video"));
byId("quickNoteText")?.addEventListener("keydown", event => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) byId("quickNoteSave")?.click();
});
byId("quickNoteDialog")?.addEventListener("close", () => {
  const dialog = byId("quickNoteDialog");
  if (dialog.returnValue !== "save" || !quickNoteContext) return;
  const text = byId("quickNoteText").value.replace(/\s+/g, " ").trim();
  const entry = quickNoteContext.line + (text ? " — " + text : "");
  quickNoteContext = null;
  void run(async () => {
    await flushNoteAutosave();
    const noteTitle = t("📝 Mes notes de lecture", "📝 My reading notes");
    const existing = (state.data?.notes || []).find(n => /Mes notes de lecture|My reading notes/.test(String(n.title || "")));
    const content = existing?.content ? String(existing.content).trimEnd() + "\n" + entry : entry;
    await api("/study/notes", {data: {document_id: requireDoc(), id: existing?.id || null, title: existing?.title || noteTitle, content}});
    await loadDashboard();
    notice(t("📝 Noté dans « Mes notes de lecture ».", "📝 Saved in “My reading notes”."));
  });
});

// Flashcards: Space shows the answer, 1–4 rate it, while the Fiches panel is open.
document.addEventListener("keydown", event => {
  const panel = byId("cards");
  if (!panel || panel.hidden || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.target.closest?.("input, textarea, select, [contenteditable='true'], dialog")) return;
  const card = byId("cardView")?.querySelector(".flashcard-review");
  if (!card) return;
  if (event.key === " " || event.key === "Enter") {
    const reveal = [...card.querySelectorAll(":scope > button")].find(b => !b.hidden);
    if (reveal) { event.preventDefault(); reveal.click(); }
  } else if (/^[1-4]$/.test(event.key) && card.classList.contains("is-revealed")) {
    const buttons = card.querySelectorAll(".sm2-rating-btn");
    buttons[Number(event.key) - 1]?.click();
  }
});

// ---------------------------------------------------------------------------
// Study studios (owner, 27 Dec 2026: the four mockups "Fiches, Résumé, Audio, Notes").
// Each tool gets a wide three-column stage; the existing controls are moved, never removed,
// so every function keeps working. Colours come from the theme (Néon futuriste glows).
// ---------------------------------------------------------------------------
const STUDIO_PANELS = new Set(["cards", "summaryPane", "audio", "notesPane"]);
const studio = {podcast: 0, noteQuery: ""};

function studioGrid(panelId, {left = true, kicker, title, accent}) {
  const panel = byId(panelId);
  if (!panel || panel.querySelector(":scope > .studio-grid")) return null;
  panel.classList.add("studio-panel");
  const hero = panel.querySelector(":scope > .feature-hero");
  const head = node("header", undefined, "studio-head");
  const h = node("h2", undefined, "studio-title");
  h.append(document.createTextNode(title + " "), node("span", accent, "studio-accent"));
  head.append(h, node("span", "", "studio-tag"));
  if (kicker) head.append(node("p", kicker, "studio-kicker"));
  const grid = node("div", undefined, "studio-grid" + (left ? "" : " studio-grid--two"));
  const cols = {left: left ? node("div", undefined, "studio-col studio-left") : null,
    main: node("div", undefined, "studio-col studio-main"), right: node("div", undefined, "studio-col studio-right")};
  if (cols.left) grid.append(cols.left);
  grid.append(cols.main, cols.right);
  if (hero) hero.hidden = true;
  panel.prepend(head);
  head.after(grid);
  return cols;
}
const studioMove = (target, ...ids) => ids.forEach(id => {
  const el = typeof id === "string" ? (/[.#\s]/.test(id) ? document.querySelector(id) : byId(id)) : id;
  if (el) target.append(el);
});
function studioBox(className, title) {
  const box = node("section", undefined, "studio-box " + className);
  if (title) box.append(node("h3", title, "studio-box-title"));
  return box;
}
function studioCourseTag() {
  const name = byId("documents")?.selectedOptions?.[0]?.textContent || "";
  document.querySelectorAll(".studio-tag").forEach(tag => {
    tag.textContent = name ? name.slice(0, 60) : "";
    tag.hidden = !name;
  });
}

function buildStudios() {
  // Fiches · Mode Focus
  const c = studioGrid("cards", {title: t("Fiches", "Flashcards"), accent: t("Mode Focus", "Focus mode"),
    kicker: t("Une carte à la fois : réponds dans ta tête, retourne, puis dis comment ça s’est passé.", "One card at a time: answer in your head, flip it, then rate how it went.")});
  if (c) {
    const mastery = studioBox("cards-mastery", t("Maîtrise par chapitre", "Mastery by chapter"));
    mastery.append(node("div", "", "mastery-list"), node("p", t("Clique sur un chapitre pour créer ses fiches.", "Click a chapter to make its cards."), "studio-hint"));
    c.left.append(mastery);
    studioMove(c.main, "cardView", "manualCardForm", "allCardsList");
    const session = studioBox("cards-session", t("Session du jour", "Today’s session"));
    session.append(node("div", "", "session-ring"), node("div", "", "session-stats"), node("div", "", "session-weak"));
    c.right.append(session);
    const tools = studioBox("cards-tools", t("Créer et gérer", "Create and manage"));
    studioMove(tools, ".cards-coverage-card", "#cards .scope-picker-row", ".cards-cta-stack", ".cards-quick-links", "cardsDeckSummary", "pdfFiguresBox");
    c.right.append(tools);
  }
  // Résumé · Fil de l'essentiel
  const r = studioGrid("summaryPane", {left: false, title: t("Résumé", "Summary"), accent: t("Fil de l’essentiel", "The essential thread"),
    kicker: t("L’idée principale d’abord, puis les points clés avec leurs pages, puis le fil du chapitre.", "The main idea first, then key points with their pages, then the chapter’s thread.")});
  if (r) {
    studioMove(r.main, "summaryProgress", "summaryResults");
    const check = studioBox("summary-check", t("Ai-je bien compris ?", "Did I get it?"));
    check.append(node("div", "", "summary-check-list"));
    const map = studioBox("summary-map", t("Les notions liées", "Related ideas"));
    map.append(node("div", "", "summary-map-stage"));
    const make = studioBox("summary-make", t("Créer un résumé", "Make a summary"));
    studioMove(make, "#summaryPane .summary-head-bar", "#summaryPane .scope-picker-row");
    const go = studioBox("summary-go");
    go.append(node("div", "", "summary-go-actions"));
    r.right.append(check, map, go, make);
  }
  // Audio · Studio podcast
  const a = studioGrid("audio", {left: false, title: "Audio", accent: t("Studio podcast", "Podcast studio"),
    kicker: t("On voit qui parle, les phrases s’affichent en grand, et un clic sur une réplique repart de là.", "See who is talking, the sentence shows large, and a click on a line plays from there.")});
  if (a) {
    studioMove(a.main, "podcasts", "stopPodcast");
    const episodes = studioBox("podcast-episodes", t("Mes épisodes", "My episodes"));
    episodes.append(node("div", "", "episode-list"));
    const make = studioBox("podcast-make", t("Nouvel épisode", "New episode"));
    studioMove(make, "#audio .podcast-builder");
    a.right.append(episodes, make);
  }
  // Notes · Cahier intelligent
  const n = studioGrid("notesPane", {title: t("Notes", "Notes"), accent: t("Cahier intelligent", "Smart notebook"),
    kicker: t("Tes notes restent liées au cours : pages, moments de vidéo, et tes définitions deviennent des fiches.", "Your notes stay tied to the course: pages, video moments, and your definitions become cards.")});
  if (n) {
    const list = studioBox("notes-list");
    const search = node("input", undefined, "notes-search");
    search.type = "search";
    search.placeholder = t("🔎 Chercher dans mes notes…", "🔎 Search my notes…");
    search.addEventListener("input", () => { studio.noteQuery = search.value.trim().toLowerCase(); renderNotesList(); });
    list.append(search, node("div", "", "notes-items"));
    n.left.append(list);
    const editor = studioBox("notes-editor");
    studioMove(editor, "noteTitle", ".notes-topbar", "noteContent", "#notesPane .notes-footer");
    n.main.append(editor);
    const marks = studioBox("notes-marks", t("🧭 Repères de cette note", "🧭 This note’s markers"));
    studioMove(marks, "noteBookmarks");
    marks.append(node("p", t("Ajoute « 📍 Page 12 » ou utilise « 📝 Noter » pendant la leçon ou une vidéo.", "Add “📍 Page 12” or use “📝 Note” during the lesson or a video."), "studio-hint notes-marks-empty"));
    const help = studioBox("notes-help", t("✨ Le professeur t’aide", "✨ The teacher helps"));
    help.append(node("div", "", "notes-help-cards"));
    studioMove(help, "#notesPane .notes-callout");
    const more = studioBox("notes-more", t("Partir d’un modèle", "Start from a template"));
    studioMove(more, "#notesPane .note-templates", "#notesPane .notes-scope-row");
    n.right.append(marks, help, more);
  }
}

function cardsInChapter(cards, chapter) {
  return cards.filter(card => Number(card.page) >= chapter.start && Number(card.page) <= chapter.end);
}
const cardKnown = card => (card.reviews || 0) > 0 && (Number(card.interval) || 0) >= 3;

function renderCardsStudio(cards) {
  const panel = byId("cards");
  if (!panel?.classList.contains("studio-panel")) return;
  const now = new Date();
  const due = cards.filter(card => new Date(card.due) <= now);
  const list = panel.querySelector(".mastery-list");
  const chapters = quizChapters || [];
  const rows = chapters.map((chapter, index) => {
    const own = cardsInChapter(cards, chapter);
    return {chapter, index, total: own.length, pct: own.length ? Math.round(100 * own.filter(cardKnown).length / own.length) : 0};
  });
  list?.replaceChildren(...(rows.length ? rows.map(row => {
    const item = button("", () => {
      const box = byId("cardsScopeList");
      box?.querySelectorAll("input[type=checkbox]").forEach((input, i) => { input.checked = i === row.index; input.dispatchEvent(new Event("change", {bubbles: true})); });
      byId("cardsScopePicker")?.setAttribute("open", "");
      byId("cardsScopePicker")?.scrollIntoView({block: "nearest"});
    });
    item.className = "mastery-row";
    const top = node("span", undefined, "mastery-top");
    top.append(node("span", (row.index + 1) + " · " + (row.chapter.title || t("Chapitre", "Chapter")), "mastery-name"),
      node("strong", row.total ? row.pct + " %" : "—"));
    const bar = node("span", undefined, "mastery-bar");
    const fill = node("i");
    fill.style.width = Math.max(row.total ? 3 : 0, row.pct) + "%";
    bar.append(fill);
    item.append(top, bar, node("small", row.total ? t(`${row.total} fiche(s)`, `${row.total} card(s)`) : t("pas encore de fiche", "no card yet")));
    item.title = t("Préparer les fiches de ce chapitre", "Prepare this chapter’s cards");
    return item;
  }) : [node("p", t("Les chapitres du cours apparaîtront ici.", "The course chapters will appear here."), "studio-hint")]));

  const ring = panel.querySelector(".session-ring");
  if (ring) {
    const done = cards.length ? Math.round(100 * (cards.length - due.length) / cards.length) : 0;
    ring.style.setProperty("--pct", done + "%");
    ring.replaceChildren(node("strong", String(due.length)), node("span", t("à revoir maintenant", "due now")));
  }
  const reviewed = cards.filter(card => (card.reviews || 0) > 0);
  const future = cards.map(card => new Date(card.due)).filter(d => d > now).sort((x, y) => x - y)[0];
  const fmt = d => d.toLocaleString(byId("language")?.value === "en" ? "en-CA" : "fr-CA", {weekday: "short", hour: "2-digit", minute: "2-digit"});
  const stats = panel.querySelector(".session-stats");
  if (stats) {
    const line = (label, value) => { const row = node("div", undefined, "session-stat"); row.append(node("span", label), node("strong", value)); return row; };
    stats.replaceChildren(line(t("Fiches au total", "Cards in total"), String(cards.length)),
      line(t("Déjà révisées", "Already reviewed"), cards.length ? Math.round(100 * reviewed.length / cards.length) + " %" : "—"),
      line(t("Bien retenues", "Well known"), String(cards.filter(cardKnown).length)),
      line(t("Prochaine révision", "Next review"), due.length ? t("maintenant", "now") : (future ? fmt(future) : "—")));
  }
  const weak = panel.querySelector(".session-weak");
  if (weak) {
    const low = rows.filter(row => row.total).sort((x, y) => x.pct - y.pct).slice(0, 3);
    weak.replaceChildren();
    if (low.length) {
      weak.append(node("p", t("À retravailler :", "To work on:"), "studio-hint"));
      const chips = node("div", undefined, "weak-chips");
      low.forEach(row => chips.append(node("span", row.chapter.title || t("Chapitre ", "Chapter ") + (row.index + 1), "weak-chip")));
      weak.append(chips);
    }
  }
  const review = panel.querySelector(".flashcard-review");
  if (review && !review.querySelector(".flashcard-chip")) {
    const card = due[0];
    const chapterIndex = card ? chapters.findIndex(ch => Number(card.page) >= ch.start && Number(card.page) <= ch.end) : -1;
    review.prepend(node("p", t(`Fiche ${cards.length - due.length + 1} sur ${cards.length}`, `Card ${cards.length - due.length + 1} of ${cards.length}`) +
      (chapterIndex >= 0 ? t(" · Chapitre ", " · Chapter ") + (chapterIndex + 1) : "") + (card?.page ? " · p. " + card.page : ""), "flashcard-chip"));
    const stack = node("div", undefined, "flashcard-stack");
    stack.setAttribute("aria-hidden", "true");
    review.before(stack);
  }
}

function firstSentence(text) {
  const clean = String(text || "").replace(/\[(?:page|p\.)\s*\d+\]/gi, "").replace(/\s+/g, " ").trim();
  const match = clean.match(/^.{20,320}?[.!?](?=\s|$)/);
  return match ? match[0] : clean.slice(0, 260);
}

function renderSummaryStudio(sessions) {
  const panel = byId("summaryPane");
  if (!panel?.classList.contains("studio-panel")) return;
  const turns = (sessions || []).flatMap(session => session.turns).reverse().filter(turn => turn.mode === "summary");
  const turn = turns[Math.min(activeSummaryIndex, turns.length - 1)];
  const article = byId("summaryResults")?.querySelector(".summary-article");
  const sections = Array.isArray(turn?.sections) ? turn.sections.filter(sec => sec?.title) : [];
  if (article && turn && !article.querySelector(".summary-idea")) {
    const idea = node("div", undefined, "summary-idea");
    idea.append(node("span", t("L’idée en une phrase", "The idea in one sentence"), "studio-kick"), node("p", firstSentence(sections[0]?.content || turn.answer)));
    const keys = node("div", undefined, "summary-keys");
    const icons = ["🚀", "🧩", "🔁", "🎯", "🛡️", "📌"];
    sections.slice(0, 3).forEach((sec, i) => {
      const key = node("div", undefined, "summary-key key-" + i);
      key.append(node("span", icons[i], "summary-key-icon"), node("strong", sec.title), node("p", firstSentence(sec.content)));
      if (sec.pages?.length) key.append(sourceButtons(sec.pages.slice(0, 2)));
      keys.append(key);
    });
    const meta = article.querySelector(".summary-meta");
    (meta || article.firstChild)?.after?.(idea);
    idea.after(keys);
    if (sections.length) {
      const flow = node("span", t("Le fil du chapitre", "The chapter’s thread"), "studio-kick summary-flow-kick");
      keys.after(flow);
      article.querySelector(".summary-accordion")?.classList.add("summary-flow");
    }
  }
  const checkList = panel.querySelector(".summary-check-list");
  if (checkList) {
    checkList.replaceChildren();
    if (sections.length) {
      sections.slice(0, 3).forEach(sec => {
        const item = node("label", undefined, "summary-check-item");
        const box = node("input");
        box.type = "checkbox";
        item.append(box, node("span", t(`Je sais expliquer : ${sec.title}`, `I can explain: ${sec.title}`)));
        checkList.append(item);
      });
      const quiz = button(t("❓ Vérifier avec un quiz de 3 questions", "❓ Check with a 3-question quiz"), () => showPanel("quiz"));
      quiz.className = "studio-wide-btn";
      checkList.append(quiz);
    } else {
      checkList.append(node("p", t("Crée un résumé : tu pourras ensuite vérifier chaque point.", "Make a summary: you can then check each point."), "studio-hint"));
    }
  }
  const map = panel.querySelector(".summary-map-stage");
  if (map) {
    map.replaceChildren();
    const center = node("span", (turn?.chapter_titles?.[0] || byId("documents")?.selectedOptions?.[0]?.textContent || t("Le cours", "The course")).split(/[—(:]/)[0].trim().slice(0, 30), "map-core");
    map.append(center);
    sections.slice(0, 6).forEach((sec, i) => {
      const chip = node("span", sec.title.slice(0, 28), "map-node map-node-" + i);
      map.append(chip);
    });
    map.closest(".studio-box").hidden = !sections.length;
  }
  const go = panel.querySelector(".summary-go-actions");
  if (go) {
    go.replaceChildren();
    const tools = article?.querySelector(".summary-audio");
    if (tools) {
      tools.querySelectorAll("button").forEach(b => go.append(b));
      const cardsBtn = button(t("🗂️ En faire des fiches", "🗂️ Make cards from it"), () => { showPanel("cards"); byId("cardsScopePicker")?.setAttribute("open", ""); });
      go.append(cardsBtn);
      const status = article.querySelector(".summary-audio-status");
      const mount = article.querySelector(".summary-player");
      if (status) go.append(status);
      if (mount) go.append(mount);
    }
    go.closest(".studio-box").hidden = !go.children.length;
  }
}

function renderPodcastStudio(podcasts) {
  const panel = byId("audio");
  if (!panel?.classList.contains("studio-panel")) return;
  const cards = [...byId("podcasts").querySelectorAll(":scope > .podcast-card")];
  studio.podcast = Math.min(studio.podcast, Math.max(0, cards.length - 1));
  cards.forEach((card, i) => { card.hidden = i !== studio.podcast; });
  const list = panel.querySelector(".episode-list");
  if (!list) return;
  const gradients = ["ep-g0", "ep-g1", "ep-g2", "ep-g3"];
  list.replaceChildren(...(podcasts.length ? podcasts.map((podcast, i) => {
    const words = String(podcast.script || "").split(/\s+/).filter(Boolean).length;
    const item = button("", () => {
      if (i === studio.podcast) return;
      stopSpeaking();
      cards[studio.podcast]?.querySelector(".podcast-play")?.textContent.includes("⏸") && cards[studio.podcast].querySelector(".podcast-play").click();
      studio.podcast = i;
      renderPodcastStudio(podcasts);
    });
    item.className = "episode" + (i === studio.podcast ? " is-active" : "");
    const info = node("span", undefined, "episode-info");
    info.append(node("strong", podcast.chapter_titles?.length ? podcast.chapter_titles.join(" · ").slice(0, 60) : t("Tout le cours", "The whole course")),
      node("small", (podcast.format === "lesson" ? t("Cours audio", "Audio lesson") : t("Podcast", "Podcast")) + " · " + t(`${Math.max(1, Math.round(words / 150))} min`, `${Math.max(1, Math.round(words / 150))} min`)));
    item.append(node("span", "", "episode-cover " + gradients[i % 4]), info);
    return item;
  }) : [node("p", t("Tes épisodes apparaîtront ici.", "Your episodes will appear here."), "studio-hint")]));
}

function renderNotesList() {
  const box = document.querySelector("#notesPane .notes-items");
  if (!box) return;
  const notes = [...(state.data?.notes || [])].sort((x, y) => String(y.updated || "").localeCompare(String(x.updated || "")));
  const q = studio.noteQuery;
  const shown = q ? notes.filter(n => (n.title + " " + n.content).toLowerCase().includes(q)) : notes;
  const dots = ["dot-0", "dot-1", "dot-2", "dot-3", "dot-4"];
  box.replaceChildren(...shown.map((note, i) => {
    const item = button("", () => {
      const selector = byId("noteSelector");
      selector.value = note.id;
      selector.dispatchEvent(new Event("change"));
      renderNotesList();
      renderNotesHelp();
    });
    item.className = "note-item" + (note.id === state.noteId ? " is-active" : "");
    const marks = (String(note.content || "").match(/📍|🎬/gu) || []).length;
    const words = String(note.content || "").split(/\s+/).filter(Boolean).length;
    item.append(node("strong", note.title || t("Note sans titre", "Untitled note")),
      node("small", t(`${words} mot(s)`, `${words} word(s)`) + (marks ? t(` · ${marks} repère(s)`, ` · ${marks} marker(s)`) : ""), dots[i % 5]));
    return item;
  }), ...(shown.length ? [] : [node("p", q ? t("Aucune note ne correspond.", "No note matches.") : t("Pas encore de note : écris à droite, elle s’enregistre toute seule.", "No note yet: write on the right, it saves itself."), "studio-hint")]));
  const add = button(t("+ Nouvelle note", "+ New note"), () => { byId("newNoteBtn")?.click(); renderNotesList(); renderNotesHelp(); });
  add.className = "studio-wide-btn note-add";
  box.prepend(add);
}

function renderNotesHelp() {
  const box = document.querySelector("#notesPane .notes-help-cards");
  if (!box) return;
  const content = byId("noteContent")?.value || "";
  const pairs = content.split(/\r?\n/).filter(line => /^\s*(?:[-*]\s*)?[^:\n]{2,80}\s:\s*\S/.test(line) || /^\s*Q\s*:/i.test(line)).length;
  box.replaceChildren();
  const tip = node("div", undefined, "help-card " + (pairs ? "is-ready" : ""));
  tip.append(node("p", pairs
    ? t(`${pairs} fiche(s) prête(s) à partir de tes définitions.`, `${pairs} card(s) ready from your definitions.`)
    : t("Écris « Terme : définition » : chaque ligne deviendra une fiche.", "Write “Term: definition”: each line becomes a card.")));
  box.append(tip);
  const marks = document.querySelector("#notesPane .notes-marks-empty");
  if (marks) marks.hidden = !byId("noteBookmarks")?.hidden;
}

const showCardsStudioBase = showCards;
showCards = function (cards) {  // eslint-disable-line no-func-assign
  showCardsStudioBase(cards);
  renderCardsStudio(cards || []);
};
const showStudyAidsStudioBase = showStudyAids;
showStudyAids = function (sessions) {  // eslint-disable-line no-func-assign
  showStudyAidsStudioBase(sessions);
  renderSummaryStudio(sessions);
};
const showPodcastsStudioBase = showPodcasts;
showPodcasts = function (podcasts) {  // eslint-disable-line no-func-assign
  showPodcastsStudioBase(podcasts);
  renderPodcastStudio(podcasts || []);
};
const showNotesStudioBase = showNotes;
showNotes = function (...args) {  // eslint-disable-line no-func-assign
  showNotesStudioBase(...args);
  renderNotesList();
  renderNotesHelp();
};
const showPanelStudioBase = showPanel;
showPanel = function (name) {  // eslint-disable-line no-func-assign
  showPanelStudioBase(name);
  document.querySelector("main")?.classList.toggle("studio-layout", STUDIO_PANELS.has(name));
  if (STUDIO_PANELS.has(name)) {
    studioCourseTag();
    if (name === "cards") renderCardsStudio(state.data?.cards || []);
  }
};
const renderQuizChaptersStudioBase = renderQuizChapters;
renderQuizChapters = function (...args) {  // eslint-disable-line no-func-assign
  renderQuizChaptersStudioBase(...args);
  renderCardsStudio(state.data?.cards || []);
};
byId("noteContent")?.addEventListener("input", () => renderNotesHelp());
byId("noteTitle")?.addEventListener("change", () => setTimeout(renderNotesList, 1500));
buildStudios();

// ---------------------------------------------------------------------------
// Owner 27 Dec 2026 (mockups accepted): summary length/level, questions to the podcast hosts,
// a quick question during the podcast, and "Il manque peut-être" in the notes.
// All of them run only when the learner presses the button.
// ---------------------------------------------------------------------------
function summaryChoice() {
  const length = localStorage.getItem("summaryLength") || "standard";
  const focus = localStorage.getItem("summaryFocus") || "";
  return {summary_length: ["short", "standard", "detailed"].includes(length) ? length : "standard",
    ...(focus === "beginner" || focus === "exam" ? {summary_focus: focus} : {})};
}

function buildSummaryChoice() {
  const head = document.querySelector("#summaryPane .studio-head");
  if (!head || head.querySelector(".summary-choice")) return;
  const wrap = node("div", undefined, "summary-choice");
  const group = (key, options, label, fallback = options[0][0]) => {
    const box = node("div", undefined, "seg-group");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", label);
    const sync = () => box.querySelectorAll("button").forEach(b => {
      const on = (localStorage.getItem(key) ?? fallback) === b.dataset.value;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-pressed", String(on));
    });
    options.forEach(([value, text, title]) => {
      const b = button(text, () => { localStorage.setItem(key, value); sync(); });
      b.dataset.value = value;
      b.title = title;
      box.append(b);
    });
    sync();
    return box;
  };
  wrap.append(
    group("summaryLength", [["short", t("1 min", "1 min"), t("Résumé très court, lu en une minute", "Very short, read in one minute")],
      ["standard", t("5 min", "5 min"), t("Résumé normal", "Normal summary")],
      ["detailed", t("Détaillé", "Detailed"), t("Résumé détaillé avec exemples", "Detailed with examples")]], t("Longueur du résumé", "Summary length"), "standard"),
    group("summaryFocus", [["", t("Normal", "Normal"), t("Niveau choisi dans tes réglages", "Level from your settings")],
      ["beginner", t("Débutant", "Beginner"), t("Mots simples, chaque terme expliqué", "Plain words, every term explained")],
      ["exam", t("Examen", "Exam"), t("Ce que l’examen demande et les pièges", "What the exam asks, and the traps")]], t("Niveau du résumé", "Summary level")),
  );
  const go = button(t("✨ Résumer", "✨ Summarize"), () => byId("generateSummary")?.click());
  go.className = "primary summary-choice-go";
  wrap.append(go);
  head.append(wrap);
}

var studyFeatures = {quick_question: false, note_gaps: false};
fetch("/study/features").then(r => (r.ok ? r.json() : {})).catch(() => ({})).then(found => {
  Object.assign(studyFeatures, found || {});
  document.querySelectorAll(".podcast-flash-btn").forEach(b => { b.hidden = !studyFeatures.quick_question; });
  const gap = document.querySelector("#notesPane .note-gap");
  if (gap) gap.hidden = !studyFeatures.note_gaps;
});
const podcastSessions = {};
function podcastHostVoice(voices, name, fallbackIndex) {
  const gender = PODCAST_HOST_GENDER[String(name || "").toLowerCase()];
  if (gender && voices?.byGender && gender in voices.byGender) return voices.byGender[gender];
  return fallbackIndex ? voices?.second : voices?.first;
}

function podcastAsk(podcast, card, speakers) {
  const box = card.querySelector(".podcast-qa");
  if (!box) return;
  box.hidden = false;
  if (!box.querySelector("form")) {
    const form = node("form", undefined, "podcast-qa-form");
    const input = node("input");
    input.type = "text";
    input.maxLength = 600;
    input.placeholder = t("Ta question sur ce passage…", "Your question about this part…");
    const send = node("button", t("Envoyer", "Send"));
    send.type = "submit";
    send.className = "primary";
    const mic = button("🎙️", event => dictate(event.currentTarget, text => { input.value = text; form.requestSubmit(); }));
    mic.title = t("Dicter ta question", "Dictate your question");
    const close = button("✕", () => { box.hidden = true; });
    close.title = t("Fermer", "Close");
    form.append(input, mic, send, close);
    const thread = node("div", undefined, "podcast-qa-thread");
    box.append(form, thread);
    form.addEventListener("submit", event => {
      event.preventDefault();
      const question = input.value.trim();
      if (!question) return;
      if (state.busy) { notice(t("Un autre traitement est en cours, réessaie dans un instant.", "Something else is running, try again in a moment.")); return; }

      input.value = "";
      const host = speakers[0] || t("Professeure", "Teacher");
      const mine = node("div", undefined, "qa-bubble is-me");
      mine.append(node("strong", t("Toi", "You")), node("span", question));
      const reply = node("div", undefined, "qa-bubble is-host");
      reply.append(node("strong", host), node("span", t("… je réfléchis", "… thinking"), "qa-wait"));
      thread.append(mine, reply);
      reply.scrollIntoView({block: "nearest", behavior: "smooth"});
      send.disabled = true;
      run(async () => {
        try {
          const topic = podcast.chapter_titles?.length ? podcast.chapter_titles.join(", ") : t("tout le cours", "the whole course");
          const result = await api("/study/tutor", {data: {...context(), mode: "question", source_mode: "source", conversational: true,
            question: t(`(Question posée pendant le podcast sur « ${topic} ».) `, `(Asked during the podcast about “${topic}”.) `) + question,
            pages: (podcast.sources || []).slice(0, 15), session: podcastSessions[podcast.id] || null,
            request_id: newTutorRequestId()}, sendRemote: remote()});
          podcastSessions[podcast.id] = result.session || podcastSessions[podcast.id];
          const text = String(result.answer || "").trim();
          const body = node("span");
          appendCitedText(body, text);
          reply.replaceChildren(node("strong", host), body);
          const voices = await podcastVoices(podcast.language);
          await play({text: text.replace(/\[(?:page|p\.)\s*\d+\]/gi, ""), language: podcast.language,
            voice: podcastHostVoice(voices, host, 0) || undefined, continuous: true, quiet: true,
            mount: card.querySelector(".podcast-audio-mount"), audioStatus: card.querySelector(".podcast-status")});
        } catch (error) {
          reply.replaceChildren(node("strong", host), node("span", t("Je n’ai pas pu répondre : ", "I could not answer: ") + (error?.message || "")));
          throw error;
        } finally {
          send.disabled = false;
        }
      });
    });
  }
  box.querySelector("input")?.focus();
}

async function podcastFlash(podcast, card) {
  const box = card.querySelector(".podcast-flash");
  if (!box) return;
  if (state.busy) { notice(t("Un autre traitement est en cours, réessaie dans un instant.", "Something else is running, try again in a moment.")); return; }

  box.hidden = false;
  box.replaceChildren(node("span", t("⚡ Question éclair", "⚡ Quick question"), "studio-kick"), node("p", t("Je prépare une question sur ce que tu viens d’écouter…", "Preparing a question on what you just heard…"), "studio-hint"));
  card.querySelector(".podcast-flash-btn")?.classList.remove("is-suggested");
  await run(async () => {
    try {
      const quiz = await api("/study/quick-question", {data: {...context(), count: 1, ...(podcast.sources?.length ? {pages: podcast.sources.slice(0, 15)} : {})}});
      const row = quiz.questions?.[0];
      if (!row) {
        box.replaceChildren(node("span", t("⚡ Question éclair", "⚡ Quick question"), "studio-kick"),
          node("p", t("Pas de question sûre ici : ces pages du cours n’ont pas assez de phrases précises pour une question vérifiable. Je préfère ne rien inventer.",
            "No safe question here: these course pages do not have enough precise sentences for a checkable question. I would rather not invent one."), "studio-hint"));
        return;
      }
      const entry = buildQuizQuestionCard(row, 0, "flash-" + quiz.id);
      const check = button(t("Vérifier", "Check"), () => run(async () => {
        const value = entry.quizValue?.();
        if (value === null || value === undefined || value === "" || (Array.isArray(value) && !value.length)) {
          notice(t("Choisis une réponse d’abord.", "Pick an answer first."));
          return;
        }
        check.disabled = true;
        const result = await api("/study/" + requireDoc() + "/quizzes/" + quiz.id + "/submit", {data: {answers: [value]}});
        const detail = result.details?.[0] || {};
        const verdict = node("div", undefined, "flash-verdict " + (detail.correct ? "is-ok" : "is-ko"));
        verdict.append(node("strong", detail.correct ? t("✅ Bonne réponse !", "✅ Correct!") : t("❌ Pas tout à fait.", "❌ Not quite.")));
        if (!detail.correct && detail.expected_text) verdict.append(node("p", t("La bonne réponse : ", "The right answer: ") + detail.expected_text));
        if (detail.explanation) verdict.append(node("p", detail.explanation, "flash-quote"));
        if (detail.page) verdict.append(sourceButtons([detail.page]));
        const again = button(t("⚡ Une autre", "⚡ Another one"), () => void podcastFlash(podcast, card));
        verdict.append(again);
        box.append(verdict);
      }));
      check.className = "primary";
      box.replaceChildren(node("span", t("⚡ Question éclair", "⚡ Quick question"), "studio-kick"), entry, check);
    } catch (error) {
      box.replaceChildren(node("p", t("La question n’a pas pu être préparée : ", "The question could not be prepared: ") + (error?.message || ""), "studio-hint"));
      throw error;
    }
  });
}

function notePages(content) {
  const pages = [...String(content || "").matchAll(/📍\s*(?:Page|p\.)\s*(\d+)/giu)].map(m => Number(m[1]));
  const scope = typeof selectedScopeInfo === "function" ? selectedScopeInfo("notesScopeList") : {pages: []};
  return [...new Set([...pages, ...(scope.pages || [])])].filter(n => n > 0).slice(0, 15);
}

function buildNoteGapTool() {
  const help = document.querySelector("#notesPane .notes-help");
  if (!help || help.querySelector(".note-gap")) return;
  const gap = node("div", undefined, "help-card note-gap");
  gap.hidden = true;
  gap.append(node("p", t("Je compare ta note aux notions que le cours définit sur ses pages, avec la phrase exacte du cours.", "I compare your note with the notions the course defines on its pages, quoting the course."), "studio-hint"));
  const result = node("div", undefined, "note-gap-result");
  const ask = button(t("🔍 Il manque peut-être… (vérifier)", "🔍 Something missing? (check)"), () => {
    const content = byId("noteContent")?.value.trim() || "";
    if (state.busy) { notice(t("Un autre traitement est en cours, réessaie dans un instant.", "Something else is running, try again in a moment.")); return; }
    if (content.split(/\s+/).length < 8) {
      notice(t("Écris d’abord quelques lignes dans ta note.", "Write a few lines in your note first."));
      return;
    }
    const pages = notePages(content);
    if (!pages.length) {
      result.replaceChildren(node("p", t("Dis-moi d’abord à quelles pages ta note se rapporte : ajoute un repère 📍 Page N ou coche un chapitre plus bas.",
        "First tell me which pages your note is about: add a 📍 Page N marker or tick a chapter below."), "studio-hint"));
      return;
    }
    ask.disabled = true;
    result.replaceChildren(node("p", t("… je compare ta note au cours", "… comparing your note with the course"), "studio-hint"));
    run(async () => {
      try {
        const reply = await api("/study/note-gaps", {data: {document_id: requireDoc(), language: byId("language").value,
          note: ((byId("noteTitle")?.value || "") + "\n" + content).slice(0, 8000), pages}});
        const body = node("div", undefined, "note-gap-answer");
        const where = t("pages ", "pages ") + (reply.pages || pages).join(", ");
        if (reply.status === "no_terms") {
          body.append(node("p", t(`Je ne trouve pas de notion définie clairement sur les ${where} pour comparer. Je préfère ne rien inventer.`,
            `I find no clearly defined notion on ${where} to compare with. I would rather not invent anything.`), "studio-hint"));
        } else if (!reply.missing?.length) {
          body.append(node("strong", t("✅ Rien ne manque", "✅ Nothing missing")),
            node("p", t(`Ta note parle des ${reply.checked} notions que le cours définit sur les ${where}.`,
              `Your note covers the ${reply.checked} notions the course defines on ${where}.`)));
        } else {
          body.append(node("strong", t("Il manque peut-être :", "Maybe missing:")));
          const list = node("ul", undefined, "note-gap-list");
          reply.missing.forEach(item => {
            const li = node("li");
            li.append(node("b", item.term));
            if (item.meaning) li.append(node("span", " — " + item.meaning));
            li.append(node("q", item.quote, "note-gap-quote"), sourceButtons([item.page]));
            list.append(li);
          });
          body.append(list);
          if (reply.more) body.append(node("p", t(`Et ${reply.more} autre(s) notion(s) de ces pages.`, `And ${reply.more} more notion(s) on these pages.`), "studio-hint"));
          const add = button(t("➕ Ajouter à ma note", "➕ Add to my note"), () => {
            const area = byId("noteContent");
            area.value = area.value.trim() + "\n\n## " + t("À compléter", "To complete") + "\n"
              + reply.missing.map(item => `- ${item.term} : ${item.meaning || item.quote} (📍 Page ${item.page})`).join("\n");
            area.dispatchEvent(new Event("input"));
            add.disabled = true;
          });
          body.append(add);
        }
        result.replaceChildren(body);
      } catch (error) {
        result.replaceChildren(node("p", t("La vérification n’a pas pu se faire : ", "The check could not run: ") + (error?.message || ""), "studio-hint"));
        throw error;
      } finally {
        ask.disabled = false;
      }
    });
  });
  ask.className = "studio-wide-btn note-gap-btn";
  gap.append(ask, result);
  help.querySelector(".notes-help-cards")?.after(gap);
  byId("noteSelector")?.addEventListener("change", () => result.replaceChildren());
}

buildSummaryChoice();
buildNoteGapTool();
