/* Connexion du tableau SVG à l’application existante, sans modifier son moteur. */
(function connectInteractiveBoard() {
  "use strict";

  const board = window.ProfesseurBoard;
  const player = document.getElementById("player");
  if (!board || !player || typeof window.play !== "function") return;

  const byId = id => document.getElementById(id);
  const notice = text => {
    const status = byId("status");
    if (status) status.textContent = text;
  };

  board.configure({
    play: (entry, onClip) => window.play(entry, onClip),
    player,
    showPanel: name => window.showPanel(name),
    notice,
    stopSpeaking: options => window.stopSpeaking(options),
    context: () => ({
      language: byId("language")?.value || "fr",
      profile: byId("profile")?.value || "principal",
      docId: byId("documents")?.value || "global",
    }),
  });

  function routeBoardCommand(text) {
    try {
      return board.handleCommand(text);
    } catch (error) {
      notice(byId("language")?.value === "en"
        ? "The board command could not be completed."
        : "La commande du tableau n’a pas pu être exécutée.");
      console.error("Interactive board command failed", error);
      return true;
    }
  }

  // La capture intercepte uniquement les commandes explicites du tableau. Les
  // autres soumissions continuent vers les gestionnaires existants du tuteur.
  for (const [formId, inputId] of [["questionForm", "question"], ["voiceQuestionForm", "voiceQuestion"]]) {
    const form = byId(formId);
    const input = byId(inputId);
    if (!form || !input) continue;
    form.addEventListener("submit", event => {
      const question = input.value.trim();
      if (!question || !routeBoardCommand(question)) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      input.value = "";
    }, true);
  }

  // Le micro principal passe par cette fonction publique de l’application.
  const originalDictate = window.dictate;
  if (typeof originalDictate === "function") {
    window.dictate = function dictateWithBoard(control, done) {
      return originalDictate.call(this, control, async text => {
        const question = byId("question");
        if (question) question.value = text;
        if (routeBoardCommand(text)) return;
        return done?.(text);
      });
    };
  }

  // Le micro de l’avatar utilise l’explication de passage. Une commande de
  // tableau court-circuite uniquement cet appel et la reprise de leçon associée.
  const originalExplain = window.explainSelectedPassage;
  const originalResume = window.resumeInterruptedLesson;
  let skipAvatarResume = false;
  if (typeof originalExplain === "function") {
    window.explainSelectedPassage = function explainWithBoard(excerpt, options = {}) {
      if (!options?.preserveLessonSeq || !routeBoardCommand(excerpt)) {
        return originalExplain.call(this, excerpt, options);
      }
      skipAvatarResume = true;
      window.setProfessorAvatar?.("hidden");
      window.setTimeout(() => { skipAvatarResume = false; }, 0);
      return Promise.resolve();
    };
  }
  if (typeof originalResume === "function") {
    window.resumeInterruptedLesson = function resumeWithBoard(...args) {
      if (skipAvatarResume) {
        skipAvatarResume = false;
        return Promise.resolve();
      }
      return originalResume.apply(this, args);
    };
  }
})();
