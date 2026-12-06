/* Interactive first-launch spotlight onboarding tour for Professeur IA Local.
 * Pure vanilla JS + CSSOM (zero inline style attributes, 100% strict CSP compliant). */
(() => {
  const STORAGE_KEY = "profia_onboarding_done_v1";
  const VOICE_KEY = "profia_onboarding_voice_v1";

  const STEPS = [
    {
      id: "welcome",
      selector: null,
      badgeFr: "Bienvenue · Visite guidée",
      badgeEn: "Welcome · Guided Tour",
      titleFr: "Bonjour ! Je suis votre Professeur IA",
      titleEn: "Hello! I am your AI Professor",
      bodyFr: "Bienvenue sur Professeur IA ! En moins d’une minute, je vais vous montrer à quoi sert chaque bouton principal pour importer vos cours, lancer une leçon interactive et étudier avec la voix ou les schémas IA.",
      bodyEn: "Welcome to Professeur IA! In under a minute, I will walk you through every main button so you can import courses, launch an interactive lesson, and study with voice and AI visuals.",
      tipFr: "Astuce : utilisez les flèches ← / → du clavier, ou activez la lecture vocale 🔊 ci-dessous pour m’écouter expliquer chaque bouton.",
      tipEn: "Tip: use the ← / → keyboard arrows, or toggle voice narration 🔊 below to hear me explain each button aloud.",
    },
    {
      id: "upload",
      selector: "#uploadForm",
      prefer: "right",
      badgeFr: "Bibliothèque · Importer",
      badgeEn: "Library · Import",
      titleFr: "Importer vos propres fichiers de cours",
      titleEn: "Import your own course files",
      bodyFr: "Ce bloc sert à charger un PDF, un document Word (.docx), un fichier Markdown, des sous-titres (.srt/.vtt), un audio ou une vidéo. Professeur IA extrait tout le contenu et le transforme en cours prêt à étudier.",
      bodyEn: "Use this box to upload a PDF, Word document (.docx), Markdown, subtitles (.srt/.vtt), audio, or video. Professeur IA extracts everything into a structured study source.",
      tipFr: "Cliquez sur « Choisir un fichier » puis sur « Importer le fichier ».",
      tipEn: "Pick a file, then click “Import file”.",
    },
    {
      id: "platforms",
      selector: ".sidebar-platforms",
      prefer: "right",
      badgeFr: "Formations gratuites",
      badgeEn: "Free Training Catalogs",
      titleFr: "Accéder aux plateformes de cours intégrées",
      titleEn: "Browse built-in free training platforms",
      bodyFr: "Ces boutons ouvrent directement les catalogues officiels gratuits : Microsoft Learn, Google, Amazon AWS, CompTIA (A+, Network+, Security+…), Udemy, ServiceNow et NovaSavo. Un seul clic suffit pour importer un cours complet !",
      bodyEn: "These shortcuts open built-in official catalogs: Microsoft Learn, Google, Amazon AWS, CompTIA (A+, Network+, Security+…), Udemy, ServiceNow, and NovaSavo. Import full multi-chapter courses in one click.",
      tipFr: "Vous pouvez aussi synchroniser vos profils et badges Microsoft, Google et Credly dans chaque catalogue.",
      tipEn: "You can also sync your public Microsoft, Google, and Credly badges inside each catalog.",
    },
    {
      id: "linkImport",
      selector: "#linkForm",
      prefer: "right",
      badgeFr: "Lien Web",
      badgeEn: "Web Link Import",
      titleFr: "Importer un cours depuis un lien Internet",
      titleEn: "Import a course from a web link",
      bodyFr: "Collez ici l’adresse d’un cours officiel (Microsoft Learn, Google, AWS, Python, MDN, NovaSavo…), cochez la case d’autorisation, puis cliquez sur « Importer depuis le lien ».",
      bodyEn: "Paste any official course URL (Microsoft Learn, Google, AWS, Python, MDN, NovaSavo…), confirm authorization, and click “Import from link”.",
    },
    {
      id: "settings",
      selector: "#openSettingsModal",
      prefer: "right",
      badgeFr: "Configuration essentielle",
      badgeEn: "Essential Settings",
      titleFr: "Ouvrir les paramètres IA, Voix et Clés API",
      titleEn: "Open AI, Voice & API Key Settings",
      bodyFr: "Ce bouton ouvre la fenêtre de configuration complète. À l’étape suivante, je vais l’ouvrir automatiquement pour vous montrer comment régler la voix, l’IA locale et les clés API.",
      bodyEn: "This button opens the full Settings window. On the next step, I will open it automatically to show you how to configure voices, local AI, and API keys.",
      tipFr: "Cliquez sur « Suivant → » pour explorer l’intérieur des Paramètres.",
      tipEn: "Click “Next →” to walk inside Settings.",
    },
    {
      id: "settingsVoice",
      selector: "#readingEngineRow",
      openSettings: true,
      prefer: "right",
      badgeFr: "Paramètres · Voix & Gemini",
      badgeEn: "Settings · Voice & Gemini",
      titleFr: "Configurer la voix et réparer Gemini en 1 clic",
      titleEn: "Configure reading voice & 1-click Gemini repair",
      bodyFr: "Choisissez ici la voix du professeur : Microsoft Edge Neural (Vivienne, Rémy…) est 100 % gratuit, sans clé API et avec synchronisation mot-à-mot exacte. Pour le mode hors ligne, choisissez Voix locale (Piper). Et si Gemini ne répond plus, cliquez simplement sur « 🔧 Réparer Gemini » juste en dessous !",
      bodyEn: "Choose the professor’s voice here: Microsoft Edge Neural (Vivienne, Rémy, Emma…) is 100% free, requires no API key, and offers exact word-level sync. Use Local voice (Piper) offline, or click “🔧 Repair Gemini” right below if Gemini ever stops responding.",
    },
    {
      id: "settingsLocalAi",
      selector: "#localAiGroup",
      openSettings: true,
      prefer: "right",
      badgeFr: "Paramètres · IA locale",
      badgeEn: "Settings · Local AI",
      titleFr: "IA locale (Ollama) — 100 % hors ligne et privé",
      titleEn: "Local AI (Ollama) — 100% offline & private",
      bodyFr: "Si vous utilisez Ollama sur votre PC, sélectionnez ici votre modèle local (llama3.2, qwen2.5, gemma3…) et votre voix locale de secours. Aucune donnée ne quitte votre ordinateur.",
      bodyEn: "When running Ollama on your computer, pick your installed local model (llama3.2, qwen2.5, gemma3…) and offline backup voice here. Nothing leaves your PC.",
    },
    {
      id: "settingsOnlineAi",
      selector: "#onlineAiGroup",
      openSettings: true,
      prefer: "left",
      badgeFr: "Paramètres · IA en ligne & Clés API",
      badgeEn: "Settings · Online AI & API Keys",
      titleFr: "Activer Gemini ou Groq (gratuit) et enregistrer",
      titleEn: "Enable free Gemini or Groq & save settings",
      bodyFr: "Cliquez sur « IA en ligne » juste au-dessus pour coller votre clé API gratuite Google Gemini (aistudio.google.com) ou Groq (console.groq.com) : cela débloque le tuteur rapide et les images contextuelles IA. Vos clés sont chiffrées localement (DPAPI). Cliquez ensuite sur « Appliquer » en bas à droite.",
      bodyEn: "Switch to “Online AI” right above to paste your free Google Gemini (aistudio.google.com) or Groq (console.groq.com) API key, unlocking fast tutoring and contextual AI images. Keys are encrypted locally (DPAPI). Then click “Apply” at the bottom right.",
      tipFr: "Astuce : cochez « Toujours autoriser Gemini… » pour éviter les confirmations répétées pendant un cours.",
      tipEn: "Tip: check “Always allow Gemini…” to avoid repeated prompts during lessons.",
    },
    {
      id: "studyNav",
      selector: ".study-nav",
      prefer: "right",
      badgeFr: "Navigation d’étude",
      badgeEn: "Study Navigation",
      titleFr: "Basculer entre tous vos outils d’apprentissage",
      titleEn: "Switch between all study tools",
      bodyFr: "Cette colonne regroupe tous vos ateliers : Professeur (chat), Conversation vocale, Quiz interactifs, Fiches mémoire, Résumé, Podcast Audio, Notes, Carte mentale, Progression et catalogues de formations.",
      bodyEn: "This menu switches between every study tool: Tutor chat, live Voice Conversation, Quizzes, Flashcards, Summary, Audio Podcast, Notes, Mind Map, Progress tracking, and training catalogs.",
      tipFr: "Le bouton « ⊟ Icônes » tout en haut permet de compacter ce menu si vous voulez plus d’espace.",
      tipEn: "Use “Icons only” at the top to collapse this rail for extra screen space.",
    },
    {
      id: "avatar",
      selector: "#openAvatarPicker",
      prefer: "bottom",
      badgeFr: "Avatar du Professeur",
      badgeEn: "Professor Avatar",
      titleFr: "Choisir votre professeur animé (Aria & Léo)",
      titleEn: "Pick your animated professor (Aria & Leo)",
      bodyFr: "Ce bouton « 🎭 Avatar » permet de choisir le duo animé bilingue Aria & Léo (60 FPS, synchronisation labiale et regard qui suit le cours), l’avatar vidéo Temi, ou même d’importer votre propre photo ou vidéo.",
      bodyEn: "Click “🎭 Avatar” to choose our 60 FPS bilingual animated duo Aria & Leo (with real-time lip-sync and course-following gaze), the Temi video avatar, or upload your own photo/video.",
    },
    {
      id: "visuals",
      selector: "#bgEffectSelect",
      prefer: "bottom",
      badgeFr: "Ambiance & Thèmes",
      badgeEn: "Backdrops & Themes",
      titleFr: "Personnaliser le fond animé et le thème",
      titleEn: "Customize animated backdrops & themes",
      bodyFr: "Choisissez votre fond animé (✦ Wire Terrain 4, ✦ ASCII Rain, ✦ Lattice Flight, ✦ Particle Drift ou Fond fixe) et changez de thème juste à côté (OriginKit, Emerald, Nuit OLED ou Jour / Papier).",
      bodyEn: "Pick an animated backdrop (✦ Wire Terrain 4, ✦ ASCII Rain, ✦ Lattice Flight, ✦ Particle Drift, or Static) and switch visual themes right beside it (OriginKit, Emerald, Night OLED, or Day / Warm Paper).",
    },
    {
      id: "language",
      selector: "#language",
      prefer: "bottom",
      badgeFr: "Bilingue FR / EN",
      badgeEn: "Bilingual FR / EN",
      titleFr: "Changer la langue de l’interface",
      titleEn: "Switch interface language",
      bodyFr: "Basculez instantanément toute l’application entre le Français et l’Anglais grâce à ce sélecteur.",
      bodyEn: "Instantly switch the entire interface between French and English using this selector.",
    },
    {
      id: "toggleReader",
      selector: "#toggleReader",
      prefer: "bottom",
      badgeFr: "Lecteur & Plein écran",
      badgeEn: "Course Reader & Full-Screen",
      titleFr: "Ouvrir la vue document et le mode grand écran",
      titleEn: "Open Document View & Full-Screen mode",
      bodyFr: "Ce bouton affiche votre cours en grand avec le Sommaire détaillé cliquable de toutes les leçons, la barre de progression en haut, le lecteur YouTube intégré et le mode grand écran immersif.",
      bodyEn: "Open your course side-by-side with the clickable Detailed Table of Contents, live top progress bar, built-in YouTube player, and immersive full-screen focus mode.",
    },
    {
      id: "chatMode",
      selector: ".chat-mode-switch",
      prefer: "bottom",
      badgeFr: "Mode de réponse",
      badgeEn: "Answer Mode",
      titleFr: "Chat avec la source ou Chat libre avec l’IA",
      titleEn: "Chat with Source vs. Free AI Chat",
      bodyFr: "En mode « Chat avec la source », le professeur répond strictement d’après votre cours en citant les pages [Page N]. Passez sur « Chat avec l’IA » pour poser n’importe quelle question hors programme.",
      bodyEn: "In “Chat with source”, the professor answers strictly from your course with [Page N] citations. Switch to “Chat with AI” for open-ended questions on any topic.",
    },
    {
      id: "lessonBtn",
      selector: "#lesson",
      prefer: "top",
      badgeFr: "Leçon guidée",
      badgeEn: "Guided Lesson",
      titleFr: "Lancer un cours guidé étape par étape",
      titleEn: "Start a step-by-step guided lesson",
      bodyFr: "Cliquez sur « Commencer une leçon » pour que le professeur annonce le plan complet à voix haute et vous explique chaque chapitre pas à pas. Utilisez ensuite « Étape suivante » ou « Faire une synthèse ».",
      bodyEn: "Click “Start a lesson” so the professor announces the complete roadmap aloud and teaches each chapter step by step, then continue with “Next step” or “Summarize”.",
    },
    {
      id: "composer",
      selector: "#questionForm",
      prefer: "top",
      badgeFr: "Questions, Micro & Images IA",
      badgeEn: "Questions, Mic & AI Images",
      titleFr: "Poser vos questions, parler au micro ou créer une image IA",
      titleEn: "Ask questions, use your mic, or generate AI visuals",
      bodyFr: "Écrivez votre question ici, cliquez sur « Enregistrer une question » pour dicter au micro, ou cliquez sur « 🎨 Image IA » / « Expliquer avec un visuel » pour générer une illustration éducative HD exportable en PNG !",
      bodyEn: "Type your question here, click “Record a question” to dictate with your microphone, or click “🎨 AI Image” / “Explain with a visual” to generate an HD educational illustration exportable as PNG.",
    },
    {
      id: "finish",
      selector: "#startOnboardingTourBtn",
      prefer: "bottom",
      badgeFr: "C’est parti !",
      badgeEn: "All set!",
      titleFr: "Vous êtes prêt à utiliser Professeur IA",
      titleEn: "You’re ready to study with Professeur IA",
      bodyFr: "Vous connaissez maintenant tous les boutons essentiels. Vous pourrez relancer cette visite guidée à tout moment en cliquant simplement sur ce bouton « 🧭 Guide » en haut de l’écran. Bon apprentissage !",
      bodyEn: "You now know every essential control. You can replay this interactive walkthrough anytime by clicking the “🧭 Guide” button at the top. Happy learning!",
    },
  ];

  let active = false;
  let visibleSteps = [];
  let currentIndex = 0;
  let rootEl = null;
  let spotlightEl = null;
  let cardEl = null;
  let arrowEl = null;
  let badgeEl = null;
  let counterEl = null;
  let progressFillEl = null;
  let titleEl = null;
  let bodyEl = null;
  let tipEl = null;
  let speakBtn = null;
  let autoVoiceCheck = null;
  let dontShowCheck = null;
  let prevBtn = null;
  let nextBtn = null;
  let skipBtn = null;
  let closeBtn = null;
  let highlightedEl = null;
  let sidebarWasCollapsed = false;
  let settingsOpenedByTour = false;
  let speaking = false;
  let rafId = 0;

  function syncSettingsPreview(shouldOpen) {
    const dlg = document.getElementById("settingsDialog");
    if (!dlg) return;
    if (shouldOpen) {
      if (!dlg.open) {
        try {
          dlg.classList.add("is-tour-preview");
          dlg.show();
          settingsOpenedByTour = true;
        } catch (_) {}
      } else if (!dlg.classList.contains("is-tour-preview")) {
        // Already open via showModal(): reopen non-modal for spotlight stacking
        try {
          dlg.close();
          dlg.classList.add("is-tour-preview");
          dlg.show();
          settingsOpenedByTour = true;
        } catch (_) {}
      }
    } else if (settingsOpenedByTour) {
      try {
        dlg.classList.remove("is-tour-preview");
        if (dlg.open) dlg.close();
      } catch (_) {}
      settingsOpenedByTour = false;
    }
  }

  function isEnglish() {
    const sel = document.getElementById("language");
    const val = (sel && sel.value) || document.documentElement.lang || "fr";
    return String(val).toLowerCase().startsWith("en");
  }

  function isElementVisible(el) {
    if (!el || el.hidden) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 4 && rect.height > 4;
  }

  function stopSpeech() {
    speaking = false;
    if (speakBtn) {
      speakBtn.setAttribute("aria-pressed", "false");
      speakBtn.textContent = isEnglish() ? "🔊 Listen" : "🔊 Écouter";
    }
    try {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    } catch (_) {
      // ignore speech synthesis errors
    }
  }

  function speakCurrentStep() {
    if (!("speechSynthesis" in window)) return;
    const step = visibleSteps[currentIndex];
    if (!step) return;
    stopSpeech();
    const en = isEnglish();
    const text = `${en ? step.titleEn : step.titleFr}. ${en ? step.bodyEn : step.bodyFr}`;
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = en ? "en-US" : "fr-FR";
    utter.rate = 1.02;
    try {
      const voices = window.speechSynthesis.getVoices() || [];
      const prefix = en ? "en" : "fr";
      const preferred = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(prefix) && /natural|online|neural|google|microsoft|hortense|denise|vivienne|remy|henri/i.test(v.name))
        || voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(prefix));
      if (preferred) utter.voice = preferred;
    } catch (_) {
      // use browser default voice
    }
    speaking = true;
    if (speakBtn) {
      speakBtn.setAttribute("aria-pressed", "true");
      speakBtn.textContent = en ? "⏹ Stop" : "⏹ Arrêter";
    }
    utter.onend = () => {
      speaking = false;
      if (speakBtn) {
        speakBtn.setAttribute("aria-pressed", "false");
        speakBtn.textContent = isEnglish() ? "🔊 Listen" : "🔊 Écouter";
      }
    };
    utter.onerror = utter.onend;
    try {
      window.speechSynthesis.speak(utter);
    } catch (_) {
      stopSpeech();
    }
  }

  function ensureDom() {
    if (rootEl) return;

    rootEl = document.createElement("div");
    rootEl.id = "onboardingTourOverlay";
    rootEl.className = "tour-overlay";
    rootEl.hidden = true;
    rootEl.setAttribute("role", "dialog");
    rootEl.setAttribute("aria-modal", "true");
    rootEl.setAttribute("aria-labelledby", "tourCardTitle");

    const backdrop = document.createElement("div");
    backdrop.className = "tour-backdrop-click";
    backdrop.addEventListener("click", () => {
      // Clicking outside does not accidentally close mid-tour; gently pulse card
      if (cardEl) {
        cardEl.classList.remove("is-nudged");
        void cardEl.offsetWidth;
        cardEl.classList.add("is-nudged");
      }
    });

    spotlightEl = document.createElement("div");
    spotlightEl.id = "tourSpotlight";
    spotlightEl.className = "tour-spotlight";
    spotlightEl.setAttribute("aria-hidden", "true");

    cardEl = document.createElement("div");
    cardEl.id = "tourCard";
    cardEl.className = "tour-card";

    arrowEl = document.createElement("div");
    arrowEl.className = "tour-arrow";
    arrowEl.setAttribute("aria-hidden", "true");

    const head = document.createElement("div");
    head.className = "tour-head";

    const identity = document.createElement("div");
    identity.className = "tour-identity";

    const avatarBadge = document.createElement("span");
    avatarBadge.className = "tour-prof-avatar";
    avatarBadge.setAttribute("aria-hidden", "true");
    avatarBadge.textContent = "🎓";

    const headMeta = document.createElement("div");
    headMeta.className = "tour-head-meta";

    badgeEl = document.createElement("span");
    badgeEl.className = "tour-badge";

    counterEl = document.createElement("span");
    counterEl.className = "tour-counter";

    headMeta.append(badgeEl, counterEl);
    identity.append(avatarBadge, headMeta);

    closeBtn = document.createElement("button");
    closeBtn.id = "tourCloseBtn";
    closeBtn.type = "button";
    closeBtn.className = "tour-close-btn";
    closeBtn.setAttribute("aria-label", "Fermer la visite guidée");
    closeBtn.textContent = "✕";
    closeBtn.addEventListener("click", () => finishTour(true));

    head.append(identity, closeBtn);

    const progressTrack = document.createElement("div");
    progressTrack.className = "tour-progress-track";
    progressTrack.setAttribute("aria-hidden", "true");
    progressFillEl = document.createElement("span");
    progressFillEl.className = "tour-progress-fill";
    progressTrack.appendChild(progressFillEl);

    titleEl = document.createElement("h3");
    titleEl.id = "tourCardTitle";
    titleEl.className = "tour-title";

    bodyEl = document.createElement("p");
    bodyEl.id = "tourCardBody";
    bodyEl.className = "tour-body";

    tipEl = document.createElement("p");
    tipEl.id = "tourCardTip";
    tipEl.className = "tour-tip";
    tipEl.hidden = true;

    const voiceRow = document.createElement("div");
    voiceRow.className = "tour-voice-row";

    speakBtn = document.createElement("button");
    speakBtn.id = "tourSpeakBtn";
    speakBtn.type = "button";
    speakBtn.className = "tour-speak-btn";
    speakBtn.setAttribute("aria-pressed", "false");
    speakBtn.addEventListener("click", () => {
      if (speaking) stopSpeech();
      else speakCurrentStep();
    });

    const autoVoiceLabel = document.createElement("label");
    autoVoiceLabel.className = "tour-check";
    autoVoiceCheck = document.createElement("input");
    autoVoiceCheck.type = "checkbox";
    autoVoiceCheck.id = "tourAutoVoice";
    try {
      autoVoiceCheck.checked = localStorage.getItem(VOICE_KEY) === "1";
    } catch (_) {
      autoVoiceCheck.checked = false;
    }
    autoVoiceCheck.addEventListener("change", () => {
      try {
        localStorage.setItem(VOICE_KEY, autoVoiceCheck.checked ? "1" : "0");
      } catch (_) {}
      if (autoVoiceCheck.checked) speakCurrentStep();
      else stopSpeech();
    });
    const autoVoiceText = document.createElement("span");
    autoVoiceText.id = "tourAutoVoiceLabel";
    autoVoiceLabel.append(autoVoiceCheck, autoVoiceText);

    voiceRow.append(speakBtn, autoVoiceLabel);

    const footer = document.createElement("div");
    footer.className = "tour-footer";

    const dontShowLabel = document.createElement("label");
    dontShowLabel.className = "tour-check tour-dont-show";
    dontShowCheck = document.createElement("input");
    dontShowCheck.type = "checkbox";
    dontShowCheck.id = "tourDontShow";
    dontShowCheck.checked = true;
    const dontShowText = document.createElement("span");
    dontShowText.id = "tourDontShowLabel";
    dontShowLabel.append(dontShowCheck, dontShowText);

    const actions = document.createElement("div");
    actions.className = "tour-actions";

    skipBtn = document.createElement("button");
    skipBtn.id = "tourSkipBtn";
    skipBtn.type = "button";
    skipBtn.className = "tour-btn-ghost";
    skipBtn.addEventListener("click", () => finishTour(true));

    prevBtn = document.createElement("button");
    prevBtn.id = "tourPrevBtn";
    prevBtn.type = "button";
    prevBtn.className = "tour-btn-secondary";
    prevBtn.addEventListener("click", () => goToStep(currentIndex - 1));

    nextBtn = document.createElement("button");
    nextBtn.id = "tourNextBtn";
    nextBtn.type = "button";
    nextBtn.className = "tour-btn-primary primary";
    nextBtn.addEventListener("click", () => {
      if (currentIndex >= visibleSteps.length - 1) {
        finishTour(true);
      } else {
        goToStep(currentIndex + 1);
      }
    });

    actions.append(skipBtn, prevBtn, nextBtn);
    footer.append(dontShowLabel, actions);

    cardEl.append(arrowEl, head, progressTrack, titleEl, bodyEl, tipEl, voiceRow, footer);
    rootEl.append(backdrop, spotlightEl, cardEl);
    document.body.appendChild(rootEl);
  }

  function clearHighlight() {
    if (highlightedEl) {
      highlightedEl.classList.remove("tour-target-active");
      highlightedEl = null;
    }
  }

  function positionElements() {
    if (!active || !rootEl || !cardEl || !spotlightEl) return;
    const step = visibleSteps[currentIndex];
    if (!step) return;

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const margin = 14;

    if (!step.selector) {
      spotlightEl.classList.add("is-centered");
      spotlightEl.style.top = `${Math.round(vh / 2)}px`;
      spotlightEl.style.left = `${Math.round(vw / 2)}px`;
      spotlightEl.style.width = "0px";
      spotlightEl.style.height = "0px";

      cardEl.classList.add("is-centered");
      cardEl.style.top = `${Math.max(margin, Math.round((vh - cardEl.offsetHeight) / 2))}px`;
      cardEl.style.left = `${Math.max(margin, Math.round((vw - cardEl.offsetWidth) / 2))}px`;
      arrowEl.hidden = true;
      return;
    }

    const target = document.querySelector(step.selector);
    if (!target || !isElementVisible(target)) {
      spotlightEl.classList.add("is-centered");
      cardEl.classList.add("is-centered");
      cardEl.style.top = `${Math.max(margin, Math.round((vh - cardEl.offsetHeight) / 2))}px`;
      cardEl.style.left = `${Math.max(margin, Math.round((vw - cardEl.offsetWidth) / 2))}px`;
      arrowEl.hidden = true;
      return;
    }

    const rect = target.getBoundingClientRect();
    const pad = 7;
    const sTop = Math.max(4, rect.top - pad);
    const sLeft = Math.max(4, rect.left - pad);
    const sWidth = Math.min(vw - sLeft - 4, rect.width + pad * 2);
    const sHeight = Math.min(vh - sTop - 4, rect.height + pad * 2);

    spotlightEl.classList.remove("is-centered");
    spotlightEl.style.top = `${Math.round(sTop)}px`;
    spotlightEl.style.left = `${Math.round(sLeft)}px`;
    spotlightEl.style.width = `${Math.round(Math.max(24, sWidth))}px`;
    spotlightEl.style.height = `${Math.round(Math.max(24, sHeight))}px`;

    cardEl.classList.remove("is-centered");
    const cw = cardEl.offsetWidth || 370;
    const ch = cardEl.offsetHeight || 240;
    const gap = 16;

    const placements = {
      right: {
        fits: sLeft + sWidth + gap + cw + margin <= vw,
        left: sLeft + sWidth + gap,
        top: sTop + sHeight / 2 - ch / 2,
        arrow: "left",
      },
      left: {
        fits: sLeft - gap - cw - margin >= 0,
        left: sLeft - gap - cw,
        top: sTop + sHeight / 2 - ch / 2,
        arrow: "right",
      },
      bottom: {
        fits: sTop + sHeight + gap + ch + margin <= vh,
        left: sLeft + sWidth / 2 - cw / 2,
        top: sTop + sHeight + gap,
        arrow: "top",
      },
      top: {
        fits: sTop - gap - ch - margin >= 0,
        left: sLeft + sWidth / 2 - cw / 2,
        top: sTop - gap - ch,
        arrow: "bottom",
      },
    };

    const order = [step.prefer || "bottom", "right", "bottom", "top", "left"];
    let chosen = null;
    for (const dir of order) {
      if (placements[dir] && placements[dir].fits) {
        chosen = placements[dir];
        break;
      }
    }
    if (!chosen) {
      // Fallback: place in the roomiest area without overflowing viewport
      const spaceBelow = vh - (sTop + sHeight);
      const spaceAbove = sTop;
      const spaceRight = vw - (sLeft + sWidth);
      if (spaceRight >= cw * 0.7) chosen = placements.right;
      else if (spaceBelow >= spaceAbove) chosen = placements.bottom;
      else chosen = placements.top;
    }

    const clampedLeft = Math.max(margin, Math.min(vw - cw - margin, Math.round(chosen.left)));
    const clampedTop = Math.max(margin, Math.min(vh - ch - margin, Math.round(chosen.top)));

    cardEl.style.left = `${clampedLeft}px`;
    cardEl.style.top = `${clampedTop}px`;

    // Position directional arrow toward target center
    arrowEl.hidden = false;
    arrowEl.className = `tour-arrow tour-arrow-${chosen.arrow}`;
    const targetCx = sLeft + sWidth / 2;
    const targetCy = sTop + sHeight / 2;
    if (chosen.arrow === "left" || chosen.arrow === "right") {
      const ay = Math.max(22, Math.min(ch - 26, Math.round(targetCy - clampedTop - 7)));
      arrowEl.style.top = `${ay}px`;
      arrowEl.style.left = "";
    } else {
      const ax = Math.max(24, Math.min(cw - 28, Math.round(targetCx - clampedLeft - 7)));
      arrowEl.style.left = `${ax}px`;
      arrowEl.style.top = "";
    }
  }

  function schedulePosition() {
    if (!active) return;
    if (rafId) cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      positionElements();
    });
  }

  function renderStep() {
    const step = visibleSteps[currentIndex];
    if (!step) return;
    const en = isEnglish();

    stopSpeech();
    clearHighlight();
    syncSettingsPreview(Boolean(step.openSettings));

    badgeEl.textContent = en ? step.badgeEn : step.badgeFr;
    counterEl.textContent = `${currentIndex + 1} / ${visibleSteps.length}`;
    const pct = Math.round(((currentIndex + 1) / visibleSteps.length) * 100);
    progressFillEl.style.width = `${pct}%`;

    titleEl.textContent = en ? step.titleEn : step.titleFr;
    bodyEl.textContent = en ? step.bodyEn : step.bodyFr;

    const tip = en ? step.tipEn : step.tipFr;
    if (tip) {
      tipEl.textContent = tip;
      tipEl.hidden = false;
    } else {
      tipEl.textContent = "";
      tipEl.hidden = true;
    }

    speakBtn.textContent = en ? "🔊 Listen" : "🔊 Écouter";
    const autoVoiceLabel = document.getElementById("tourAutoVoiceLabel");
    if (autoVoiceLabel) autoVoiceLabel.textContent = en ? "Auto-read each step" : "Lire chaque étape automatiquement";
    const dontShowLabel = document.getElementById("tourDontShowLabel");
    if (dontShowLabel) dontShowLabel.textContent = en ? "Don’t show automatically next time" : "Ne plus afficher au démarrage";

    skipBtn.textContent = en ? "Skip" : "Passer";
    prevBtn.textContent = en ? "← Back" : "← Précédent";
    prevBtn.hidden = currentIndex === 0;
    const isLast = currentIndex === visibleSteps.length - 1;
    nextBtn.textContent = isLast
      ? (en ? "Finish ✓" : "Terminer ✓")
      : (en ? "Next →" : "Suivant →");
    closeBtn.setAttribute("aria-label", en ? "Close guided tour" : "Fermer la visite guidée");

    if (step.selector) {
      const target = document.querySelector(step.selector);
      if (target) {
        highlightedEl = target;
        highlightedEl.classList.add("tour-target-active");
        try {
          target.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
        } catch (_) {}
      }
    }

    positionElements();
    setTimeout(positionElements, 180);

    if (autoVoiceCheck && autoVoiceCheck.checked) {
      setTimeout(speakCurrentStep, 160);
    }
  }

  function goToStep(index) {
    if (!active) return;
    const clamped = Math.max(0, Math.min(visibleSteps.length - 1, index));
    currentIndex = clamped;
    renderStep();
  }

  function startTour(forceAll) {
    ensureDom();

    // Temporarily reveal left sidebar if user collapsed it so sidebar steps are visible
    sidebarWasCollapsed = document.body.classList.contains("sidebar-collapsed");
    if (sidebarWasCollapsed) {
      document.body.classList.remove("sidebar-collapsed");
    }

    visibleSteps = STEPS.filter((step) => {
      if (!step.selector) return true;
      const el = document.querySelector(step.selector);
      if (step.openSettings) return Boolean(el);
      return forceAll ? Boolean(el && isElementVisible(el)) : Boolean(el && isElementVisible(el));
    });
    if (!visibleSteps.length) return;

    active = true;
    currentIndex = 0;
    rootEl.hidden = false;
    document.body.classList.add("tour-open");
    renderStep();
    if (nextBtn) nextBtn.focus({ preventScroll: true });
  }

  function finishTour(savePreference) {
    if (!active) return;
    stopSpeech();
    clearHighlight();
    syncSettingsPreview(false);
    active = false;
    if (rootEl) rootEl.hidden = true;
    document.body.classList.remove("tour-open");

    if (sidebarWasCollapsed) {
      document.body.classList.add("sidebar-collapsed");
      sidebarWasCollapsed = false;
    }

    if (savePreference && (!dontShowCheck || dontShowCheck.checked)) {
      try {
        localStorage.setItem(STORAGE_KEY, "1");
      } catch (_) {}
    }
  }

  function onKeyDown(event) {
    if (!active) return;
    if (event.key === "Escape") {
      event.preventDefault();
      finishTour(true);
    } else if (event.key === "ArrowRight" || (event.key === "Enter" && document.activeElement !== prevBtn && document.activeElement !== skipBtn && document.activeElement !== closeBtn && document.activeElement !== speakBtn)) {
      event.preventDefault();
      if (currentIndex >= visibleSteps.length - 1) finishTour(true);
      else goToStep(currentIndex + 1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (currentIndex > 0) goToStep(currentIndex - 1);
    }
  }

  function bindControls() {
    const btn = document.getElementById("startOnboardingTourBtn");
    if (btn) {
      btn.addEventListener("click", () => startTour(true));
    }
    const langSel = document.getElementById("language");
    if (langSel) {
      langSel.addEventListener("change", () => {
        if (active) renderStep();
      });
    }
    window.addEventListener("resize", schedulePosition, { passive: true });
    window.addEventListener("scroll", schedulePosition, { passive: true, capture: true });
    document.addEventListener("keydown", onKeyDown);
  }

  function maybeAutoStart() {
    const params = new URLSearchParams(window.location.search);
    const forced = params.get("tour") === "1";
    if (forced) {
      setTimeout(() => startTour(true), 450);
      return;
    }
    if (navigator.webdriver) return;
    let done = false;
    try {
      done = localStorage.getItem(STORAGE_KEY) === "1";
    } catch (_) {
      done = false;
    }
    if (!done) {
      setTimeout(() => {
        // Don't interrupt if user already opened a modal dialog
        if (document.querySelector("dialog[open]")) return;
        startTour(true);
      }, 850);
    }
  }

  window.ProfesseurOnboardingTour = {
    start: () => startTour(true),
    close: () => finishTour(true),
    reset: () => {
      try {
        localStorage.removeItem(STORAGE_KEY);
      } catch (_) {}
    },
    isActive: () => active,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      bindControls();
      maybeAutoStart();
    });
  } else {
    bindControls();
    maybeAutoStart();
  }
})();
