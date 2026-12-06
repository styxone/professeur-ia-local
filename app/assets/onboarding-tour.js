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
      id: "semanticIndex",
      selector: "#indexDocument",
      prefer: "right",
      badgeFr: "Recherche par le sens",
      badgeEn: "Semantic Search",
      titleFr: "Créer l’index sémantique de votre cours",
      titleEn: "Build your course’s semantic index",
      bodyFr: "Ce bouton découpe votre cours en passages et calcule leur empreinte de sens localement via Ollama. Grâce à cet index, le professeur retrouve immédiatement les bonnes pages même si vous posez vos questions avec vos propres mots ou des synonymes.",
      bodyEn: "This button splits your course into passages and computes local meaning embeddings via Ollama. Even when you ask questions in your own words or synonyms, the professor pinpoints the exact right pages instantly.",
      tipFr: "Un seul clic suffit par cours : l’index reste sauvegardé localement pour toutes vos sessions suivantes.",
      tipEn: "One click per course is all it takes — the index stays saved locally for future sessions.",
    },
    {
      id: "settings",
      selector: "#openSettingsModal",
      prefer: "right",
      badgeFr: "Configuration & Mises à jour",
      badgeEn: "Settings & Updates",
      titleFr: "Paramètres IA, Voix, Fond animé et Mises à jour",
      titleEn: "AI, Voice, Backdrop & 1-Click Updates",
      bodyFr: "Ce bouton ouvre la fenêtre complète de configuration : moteurs vocaux, IA locale ou en ligne, choix du fond animé et mises à jour GitHub en 1 clic. Lorsqu’une nouvelle version est disponible, ce bouton s’illumine automatiquement en vert avec une pastille lumineuse !",
      bodyEn: "This button opens the full configuration dialog: voice engines, local or online AI, animated backdrop picker, and 1-click GitHub updates. Whenever a new update is available, this button automatically glows green with a status dot!",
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
      titleFr: "Choisir la voix (Edge, Kokoro hors-ligne, Piper ou Gemini)",
      titleEn: "Choose reading voice (Edge, offline Kokoro, Piper, or Gemini)",
      bodyFr: "Sélectionnez votre voix de lecture : Microsoft Edge Neural (Vivienne, Rémy — gratuit, synchro mot-à-mot exacte), Kokoro Neural (100 % local hors-ligne, zéro quota, qualité studio), ou Piper. Le fond d’écran animé se choisit aussi juste en dessous.",
      bodyEn: "Pick your voice engine: Microsoft Edge Neural (free, exact word-level karaoke sync), Kokoro Neural (100% offline, zero quota, studio quality), or Piper. You can also choose your animated backdrop right below.",
      tipFr: "Si Gemini ne répond plus, le bouton « 🔧 Réparer Gemini » le rétablit en 1 clic.",
      tipEn: "If Gemini ever stops responding, click “🔧 Repair Gemini” to restore it in 1 click.",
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
      badgeFr: "Paramètres · IA en ligne & Mises à jour",
      badgeEn: "Settings · Online AI & Updates",
      titleFr: "Clés API gratuites (Gemini / Groq) et Mise à jour GitHub",
      titleEn: "Free API Keys (Gemini / Groq) & GitHub Update",
      bodyFr: "Basculez sur « IA en ligne » pour coller votre clé gratuite Google Gemini ou Groq (chiffrée localement via DPAPI) afin de débloquer les schémas et illustrations IA HD. En bas à gauche de cette fenêtre, le bouton « 🔄 Mettre à jour (GitHub) » installe les nouveautés en 1 clic.",
      bodyEn: "Switch to “Online AI” to enter your free Google Gemini or Groq API key (locally encrypted via DPAPI) for fast tutoring and HD AI diagrams. At the bottom left of this window, “🔄 Check & Install Update” updates Professeur IA in 1 click.",
      tipFr: "N’oubliez pas de cliquer sur « Appliquer » après une modification.",
      tipEn: "Remember to click “Apply” after changing any setting.",
    },
    {
      id: "studyNav",
      selector: ".study-nav",
      prefer: "right",
      badgeFr: "Ateliers & Examens",
      badgeEn: "Study Tools & Exams",
      titleFr: "Quiz, Simulateur d’examen (/1000), Fiches SM-2 et Notes",
      titleEn: "Quizzes, Certification Exam (/1000), SM-2 Cards & Notes",
      bodyFr: "Cette barre regroupe tous vos ateliers : Professeur, Conversation vocale, Quiz (avec annonce vocale et débriefing automatique), Mode Examen Certification (minuteur, drapeau 🚩 À revoir, score /1000, bilan PDF), Fiches SM-2 (alimentées automatiquement par vos erreurs !), Résumé, Podcast, Notes (export Markdown & PDF) et Progression.",
      bodyEn: "This rail holds all your study workshops: Tutor, Live Voice, Quizzes (with spoken intro and automatic debrief), Certification Exam Simulator (countdown timer, 🚩 flag for review, /1000 score, PDF report), SM-2 Flashcards (auto-fed by your quiz mistakes!), Summary, Podcast, Notes (Markdown & PDF export), and Progress.",
      tipFr: "Le bouton « ⊟ Icônes » tout en haut compacte ce menu — et un bouton identique existe aussi dans le menu du milieu !",
      tipEn: "Use “Icons only” at the top to collapse this rail — the center course menu has the same icon-only toggle!",
    },
    {
      id: "avatar",
      selector: "#openAvatarPicker",
      prefer: "bottom",
      badgeFr: "Avatar du Professeur",
      badgeEn: "Professor Avatar",
      titleFr: "Choisir votre professeur animé (icône 🎭)",
      titleEn: "Pick your animated professor (🎭 icon)",
      bodyFr: "Cliquez sur l’icône « 🎭 » pour choisir votre professeur (Nova & Atlas, Aria & Léo en 60 FPS avec synchronisation labiale, Temi, ou votre propre photo/vidéo). Survolez l’icône pour voir l’avatar actif.",
      bodyEn: "Click the “🎭” icon to choose your professor (Nova & Atlas, Aria & Leo at 60 FPS with lip-sync, Temi, or your own photo/video). Hover the icon to see the active avatar.",
    },
    {
      id: "visuals",
      selector: "#cycleBgBtn",
      prefer: "bottom",
      badgeFr: "Fond animé & Thèmes",
      badgeEn: "Backdrops & Themes",
      titleFr: "Changer le fond animé (✦), le mode nuit (🌙) et le thème",
      titleEn: "Switch animated backdrop (✦), night mode (🌙) & theme",
      bodyFr: "Cliquez sur « ✦ » pour faire défiler en 1 clic les fonds animés (Wire Terrain 4, ASCII Rain, Lattice Flight, Particle Drift ou Fond fixe). Utilisez « 🌙 » pour le mode nuit OLED et le sélecteur juste à côté pour le thème complet.",
      bodyEn: "Click “✦” to cycle animated backdrops in 1 click (Wire Terrain 4, ASCII Rain, Lattice Flight, Particle Drift, or Static). Use “🌙” for OLED night reading and the picker beside it for full themes.",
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
      badgeFr: "Lecteur interactif & Schémas",
      badgeEn: "Interactive Reader & Diagrams",
      titleFr: "Cours interactif, Paragraphes cliquables et Schémas plein écran",
      titleEn: "Interactive Course, Clickable Paragraphs & Fullscreen Diagrams",
      bodyFr: "Dans la vue document : utilisez « ⊟ Icônes » pour compacter la barre du milieu, et naviguez avec « ◀ / ▶ » ou « ⏮️ Étape précédente · ▶️ Continuer · ⏭️ Étape suivante » (changer de page coupe immédiatement l’ancienne explication pour expliquer la nouvelle). Cliquez sur n’importe quel paragraphe pour « 💬 Demander au professeur », « 💡 Exemple » ou « ⭐ Noter » (surlignage persistant).",
      bodyEn: "In Document View: toggle “Icons only” for a compact toolbar, and navigate with “◀ / ▶” or “⏮️ Previous step · ▶️ Continue · ⏭️ Next step” (switching pages immediately stops the old explanation and starts teaching the new one). Click any paragraph to “💬 Ask the professor”, get an “💡 Example”, or “⭐ Note” with persistent highlighting.",
      tipFr: "Astuce : les schémas IA passent automatiquement en plein écran pendant leur explication, et vous pouvez cliquer directement sur une zone du schéma pour la faire réexpliquer !",
      tipEn: "Tip: AI diagrams automatically open fullscreen while being explained, and you can click any zone directly on a diagram to have the professor re-explain that part!",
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
      bodyFr: "Cliquez sur « Commencer une leçon » pour que le professeur annonce le plan complet à voix haute et vous explique chaque chapitre pas à pas, suivi automatiquement d’un mini-quiz (ou des vraies questions officielles sur les pages de vérification des connaissances).",
      bodyEn: "Click “Start a lesson” so the professor announces the roadmap aloud and teaches each chapter step by step, automatically followed by a mini-quiz (or real official interactive questions on Knowledge Check units).",
    },
    {
      id: "composer",
      selector: "#questionForm",
      prefer: "top",
      badgeFr: "Questions, Micro & Images IA",
      badgeEn: "Questions, Mic & AI Images",
      titleFr: "Poser vos questions, parler au micro ou créer une image IA",
      titleEn: "Ask questions, use your mic, or generate AI visuals",
      bodyFr: "Écrivez votre question ici, cliquez sur « Enregistrer une question » pour dicter au micro, ou cliquez sur « 🎨 Image IA » / « Expliquer avec un visuel » pour générer une illustration interactive en plein écran exportable en PNG !",
      bodyEn: "Type your question here, click “Record a question” to dictate with your microphone, or click “🎨 AI Image” / “Explain with a visual” to generate an interactive fullscreen illustration exportable as PNG.",
    },
    {
      id: "finish",
      selector: "#startOnboardingTourBtn",
      prefer: "bottom",
      badgeFr: "Raccourcis & C’est parti !",
      badgeEn: "Shortcuts & All set!",
      titleFr: "Vous maîtrisez Professeur IA !",
      titleEn: "You’re ready to master Professeur IA!",
      bodyFr: "Relancez ce guide à tout moment via l’icône « 🧭 » en haut. Profitez aussi des raccourcis clavier d’étude : Espace (Pause/Reprendre), ← / → (Pages), I (Illustrer), Q (Quiz) et ? (afficher l’aide-mémoire des raccourcis). Bon apprentissage !",
      bodyEn: "Replay this tour anytime via the “🧭” icon at the top. You can also use study keyboard shortcuts: Space (Pause/Resume), ← / → (Pages), I (Illustrate), Q (Quiz), and ? (show shortcuts cheatsheet). Happy learning!",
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
