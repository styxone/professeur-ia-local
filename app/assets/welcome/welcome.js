/* Première ouverture de Professeur IA : questions à l'élève, puis profil.
 * Integrated in the app (owner request, 23 Dec 2026) from the accueil-eleve preview.
 * Lives in <dialog id="studentWelcome">; every id is prefixed "wl-". study.js opens it with
 * ProfesseurWelcome.open({...}) and listens to the cancelable "professeur:profil" event. */
{
  let KEY = "studyWelcomeProfile_v1";
  const root = document.getElementById("studentWelcome");
  const $ = id => document.getElementById("wl-" + id);
  const esc = s => String(s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
  const EMPTY = {
    step: 0, done: false, language: "fr", name: "", subjects: [], subjectOther: "", goal: "", examDate: "",
    level: "", minutesPerDay: 30, days: [1, 2, 3, 4, 5], styles: [], avatar: "duo-f", tone: "patient", voice: ""
  };
  let s = {...EMPTY}, editing = false;
  const t = (fr, en) => s.language === "en" ? en : fr;

  // [valeur, [titre fr, en], [détail fr, en]]
  const SUBJECTS = [
    ["cloud", ["Informatique et cloud", "IT and cloud"], ["Microsoft, AWS, Google", "Microsoft, AWS, Google"]],
    ["security", ["Cybersécurité", "Cybersecurity"], ["Security+, protection des données", "Security+, data protection"]],
    ["code", ["Programmation", "Programming"], ["Python, web, applications", "Python, web, apps"]],
    ["data", ["Données et SQL", "Data and SQL"], ["Bases de données, analyse", "Databases, analysis"]],
    ["science", ["Sciences et maths", "Science and maths"], ["École, collège, université", "School, college, university"]],
    ["own", ["Mes propres cours", "My own courses"], ["J'importe mes PDF, Word ou vidéos", "I'll import my PDFs, Word files or videos"]]
  ];
  const GOALS = [
    ["exam", ["Réussir un examen", "Pass an exam"], ["Certification, concours, contrôle", "Certification or school exam"]],
    ["job", ["Progresser au travail", "Move forward at work"], ["Nouveau poste ou nouvelles tâches", "New role or new tasks"]],
    ["school", ["Suivre mes études", "Keep up with my studies"], ["Comprendre et réviser mes cours", "Understand and revise my classes"]],
    ["curious", ["Apprendre par plaisir", "Learn for pleasure"], ["À mon rythme, sans échéance", "At my own pace, no deadline"]]
  ];
  const LEVELS = [
    ["beginner", ["Débutant", "Beginner"], ["Je pars de zéro, explique-moi tout", "I'm starting from zero, explain everything"]],
    ["intermediate", ["Intermédiaire", "Intermediate"], ["Je connais les bases", "I know the basics"]],
    ["advanced", ["Avancé", "Advanced"], ["Je veux aller dans le détail", "I want to go into detail"]]
  ];
  const STYLES = [
    ["examples", ["Des exemples concrets", "Real examples"], ["Une situation réelle pour chaque notion", "A real situation for each idea"]],
    ["diagrams", ["Des schémas au tableau", "Diagrams on the board"], ["Je comprends mieux en voyant", "I understand better when I see it"]],
    ["practice", ["Des exercices et des quiz", "Exercises and quizzes"], ["J'apprends en pratiquant", "I learn by doing"]],
    ["discussion", ["Une discussion", "A conversation"], ["Je pose des questions, on échange", "I ask questions, we talk it through"]]
  ];
  const AVATARS = [
    ["duo-f", ["Nova", "Nova"], ["Calme et attentive", "Calm and attentive"]],
    ["duo-m", ["Atlas", "Atlas"], ["Posé et curieux", "Steady and curious"]],
    ["duo", ["Nova et Atlas", "Nova and Atlas"], ["Les deux professeurs ensemble", "Both professors together"]],
    ["off", ["Voix seule", "Voice only"], ["Aucun avatar à l'écran", "No avatar on screen"]]
  ];
  const VOICES = [
    ["female", ["Voix féminine", "Female voice"], ["Le timbre d'une professeure", "Sounds like a woman teaching"]],
    ["male", ["Voix masculine", "Male voice"], ["Le timbre d'un professeur", "Sounds like a man teaching"]]
  ];
  const TONES = [
    ["patient", ["Patient", "Patient"], ["Prend son temps et reformule", "Takes time and rephrases"]],
    ["direct", ["Direct", "Direct"], ["Va à l'essentiel", "Gets to the point"]],
    ["demanding", ["Exigeant", "Demanding"], ["Me questionne souvent", "Questions me often"]]
  ];
  const DAYS = [["Lun", "Mon"], ["Mar", "Tue"], ["Mer", "Wed"], ["Jeu", "Thu"], ["Ven", "Fri"], ["Sam", "Sat"], ["Dim", "Sun"]];

  // Tant que l'élève n'a pas choisi, la voix suit le professeur : Atlas masculine, sinon féminine.
  const voice = () => s.voice || (s.avatar === "duo-m" ? "male" : "female");
  const label = (list, v) => { const o = list.find(o => o[0] === v); return o ? t(...o[1]) : ""; };
  const dur = m => m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + String(m % 60).padStart(2, "0") : "");
  const options = (type, name, list) => `<div class="grid">${list.map(([v, a, b]) => `<label class="opt"><input type="${type}" name="${name}" id="wl-${name}-${v}" value="${v}" ${[].concat(name === "voice" ? voice() : s[name]).includes(v) ? "checked" : ""}><span><b>${t(...a)}</b><small>${t(...b)}</small></span></label>`).join("")}</div>`;
  const head = (title, hint) => `<h1 tabindex="-1">${title}</h1><p class="hint">${hint}</p>`;
  const localISO = d => [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(n => String(n).padStart(2, "0")).join("-");
  const parseDay = v => { const [y, m, d] = v.split("-").map(Number); return new Date(y, m - 1, d); };

  // Séances d'étude possibles d'ici l'examen, jour de l'examen exclu.
  function untilExam() {
    if (s.goal !== "exam" || !s.examDate) return null;
    const end = parseDay(s.examDate), d = new Date();
    d.setHours(0, 0, 0, 0);
    let n = 0;
    for (let i = 0; d < end && i < 3700; i++, d.setDate(d.getDate() + 1)) if (s.days.includes((d.getDay() + 6) % 7 + 1)) n++;
    return n;
  }
  function weekText() {
    const n = s.days.length;
    if (!n) return "";
    const x = untilExam();
    return t(`Soit <b>${dur(n * s.minutesPerDay)}</b> par semaine`, `That's <b>${dur(n * s.minutesPerDay)}</b> a week`) +
      (x ? t(`, et ${x} séance${x > 1 ? "s" : ""} avant ton examen.`, `, and ${x} session${x > 1 ? "s" : ""} before your exam.`) : ".");
  }

  const STEPS = [
    {
      say: () => t("Bonjour ! Avant de commencer, j'aimerais te connaître.", "Hello! Before we start, I'd like to get to know you."),
      html: () => head(t("Bienvenue dans Professeur IA", "Welcome to Professeur IA"), t("Sept questions, environ deux minutes. Tes réponses règlent tes leçons, et tu pourras les changer quand tu veux.", "Seven questions, about two minutes. Your answers shape your lessons, and you can change them any time.")) +
        `<label class="field"><span>${t("Comment veux-tu que je t'appelle ?", "What should I call you?")}</span><input id="wl-name" name="name" maxlength="40" autocomplete="given-name" placeholder="${t("Ton prénom", "Your first name")}" value="${esc(s.name)}"></label>`
    },
    {
      say: () => s.name ? t(`Bonjour, ${s.name} ! Dis-moi ce qui t'intéresse.`, `Nice to meet you, ${s.name}! Tell me what interests you.`) : t("Dis-moi ce qui t'intéresse.", "Tell me what interests you."),
      html: () => head(t("Que veux-tu étudier ?", "What do you want to study?"), t("Tu peux choisir plusieurs réponses.", "You can choose more than one.")) + options("checkbox", "subjects", SUBJECTS) +
        `<label class="field"><span>${t("Un sujet ou un cours précis ?", "A specific topic or course?")}</span><input id="wl-subjectOther" name="subjectOther" maxlength="120" placeholder="${t("Par exemple : MD-102, anglais, comptabilité", "For example: MD-102, English, accounting")}" value="${esc(s.subjectOther)}"></label>`,
      check: () => s.subjects.length || s.subjectOther.trim() ? "" : t("Choisis au moins un sujet, ou écris le tien.", "Choose at least one topic, or write your own.")
    },
    {
      say: () => t("Avec un but clair, on avance plus vite.", "A clear goal helps us move faster."),
      html: () => head(t("Quel est ton objectif ?", "What is your goal?"), t("Choisis celui qui compte le plus aujourd'hui.", "Pick the one that matters most today.")) + options("radio", "goal", GOALS) +
        (s.goal === "exam" ? `<label class="field"><span>${t("Date de l'examen, si tu la connais", "Exam date, if you know it")}</span><input type="date" id="wl-examDate" name="examDate" min="${localISO(new Date())}" value="${esc(s.examDate)}"></label>` : ""),
      check: () => !s.goal ? t("Choisis un objectif pour continuer.", "Choose a goal to continue.") : s.goal === "exam" && s.examDate && s.examDate < localISO(new Date()) ? t("Cette date est déjà passée.", "That date has already passed.") : ""
    },
    {
      say: () => t("Il n'y a pas de mauvaise réponse. Je pars de là où tu es.", "There is no wrong answer. I start from where you are."),
      html: () => head(t("Quel est ton niveau ?", "What is your level?"), t("Dans le sujet que tu veux étudier.", "In the topic you want to study.")) + options("radio", "level", LEVELS),
      check: () => s.level ? "" : t("Choisis ton niveau pour continuer.", "Choose your level to continue.")
    },
    {
      say: () => t("Un peu chaque jour vaut mieux que beaucoup d'un coup.", "A little every day beats a lot at once."),
      html: () => head(t("Combien de temps par jour ?", "How much time per day?"), t("Choisis une durée que tu peux vraiment tenir.", "Choose a length you can really keep up.")) +
        `<div class="time" id="wl-time">${dur(s.minutesPerDay)}</div><input type="range" id="wl-minutesPerDay" name="minutesPerDay" min="10" max="180" step="5" value="${s.minutesPerDay}" aria-label="${t("Minutes par jour", "Minutes per day")}" aria-valuetext="${dur(s.minutesPerDay)}">
        <div class="presets">${[15, 30, 45, 60, 90].map(m => `<button type="button" data-min="${m}" aria-pressed="${m === s.minutesPerDay}">${dur(m)}</button>`).join("")}</div>
        <h2>${t("Quels jours ?", "Which days?")}</h2><div class="days">${DAYS.map((d, i) => `<label class="opt"><input type="checkbox" name="days" id="wl-days-${i + 1}" value="${i + 1}" ${s.days.includes(i + 1) ? "checked" : ""}><span>${t(...d)}</span></label>`).join("")}</div>
        <p class="sum" id="wl-sum">${weekText()}</p>`,
      check: () => s.days.length ? "" : t("Choisis au moins un jour.", "Choose at least one day.")
    },
    {
      say: () => t("Je m'adapte à ta façon d'apprendre.", "I'll adapt to the way you learn."),
      html: () => head(t("Comment apprends-tu le mieux ?", "How do you learn best?"), t("Choisis une ou deux réponses.", "Choose one or two.")) + options("checkbox", "styles", STYLES),
      check: () => !s.styles.length ? t("Choisis au moins une réponse.", "Choose at least one.") : s.styles.length > 2 ? t("Garde seulement deux réponses.", "Keep only two answers.") : ""
    },
    {
      say: () => ({
        "duo-f": t("Moi, c'est Nova. On travaille ensemble ?", "I'm Nova. Shall we work together?"),
        "duo-m": t("Moi, c'est Atlas. On travaille ensemble ?", "I'm Atlas. Shall we work together?"),
        duo: t("Nous serons deux pour t'aider !", "There will be two of us to help you!"),
        off: t("D'accord, tu entendras seulement ma voix.", "All right, you'll only hear my voice.")
      })[s.avatar],
      html: () => head(t("Choisis ton professeur", "Choose your professor"), t("Tu pourras en changer pendant une leçon.", "You can switch during a lesson.")) + options("radio", "avatar", AVATARS) + `<h2>${t("Son caractère", "Their manner")}</h2>` + options("radio", "tone", TONES)
    },
    {
      say: () => t("Tu vas m'entendre souvent. Choisis la voix qui te plaît.", "You'll hear me often. Choose the voice you like."),
      html: () => head(t("Quelle voix préfères-tu ?", "Which voice do you prefer?"), t("Elle lira tes leçons et répondra à tes questions, avec n'importe quel professeur.", "It will read your lessons and answer your questions, with any professor.")) + options("radio", "voice", VOICES)
    },
    {
      say: () => s.name ? t(`C'est prêt, ${s.name} ! Voici ce que j'ai retenu.`, `All set, ${s.name}! Here's what I noted.`) : t("C'est prêt ! Voici ce que j'ai retenu.", "All set! Here's what I noted."),
      html: summary
    }
  ];
  const LAST = STEPS.length - 1;

  function summary() {
    const m = s.minutesPerDay, practice = Math.round(m * (s.styles.includes("practice") ? .4 : .25)), review = Math.round(m * .15), lesson = m - practice - review;
    const examText = s.goal === "exam" && s.examDate ? ", " + parseDay(s.examDate).toLocaleDateString(t("fr-CA", "en-CA"), {day: "numeric", month: "long", year: "numeric"}) : "";
    const rows = [
      [0, t("Prénom", "Name"), s.name],
      [1, t("Sujets", "Topics"), [...s.subjects.map(v => label(SUBJECTS, v)), s.subjectOther.trim()].filter(Boolean).join(", ")],
      [2, t("Objectif", "Goal"), label(GOALS, s.goal) + examText],
      [3, t("Niveau", "Level"), label(LEVELS, s.level)],
      [5, t("Méthode", "Method"), s.styles.map(v => label(STYLES, v)).join(", ")],
      [6, t("Professeur", "Professor"), label(AVATARS, s.avatar) + ", " + label(TONES, s.tone).toLowerCase()],
      [7, t("Voix", "Voice"), label(VOICES, voice())]
    ];
    return head(s.name ? t(`Ton profil, ${esc(s.name)}`, `Your profile, ${esc(s.name)}`) : t("Ton profil", "Your profile"), weekText()) +
      `<div class="week">${DAYS.map((d, i) => { const on = s.days.includes(i + 1); return `<div class="${on ? "on" : ""}">${t(...d)}<b>${on ? dur(m).replace(" min", "′") : "–"}</b></div>`; }).join("")}</div>
      <h2>${t("Une séance type", "A typical session")}</h2>
      <div class="parts">${[[lesson, t("Leçon", "Lesson")], [practice, t("Pratique", "Practice")], [review, t("Révision", "Review")]].map(([n, l]) => `<div data-w="${n}"><b>${n} min</b>${l}</div>`).join("")}</div>
      <h2>${t("Tes réponses", "Your answers")}</h2>
      <dl>${rows.map(([n, a, b]) => `<div><dt>${a}</dt><dd>${esc(b) || "–"}</dd><button type="button" data-edit="${n}" aria-label="${t("Modifier", "Edit")} : ${a}">${t("Modifier", "Edit")}</button></div>`).join("")}</dl>`;
  }

  const profile = () => { const {step, done, ...p} = s; return {version: 2, ...p, voice: voice(), examDate: s.goal === "exam" ? s.examDate : ""}; };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch {} };

  function face() {
    $("nova").hidden = s.avatar === "duo-m";
    $("atlas").hidden = s.avatar === "duo-f" || s.avatar === "off";
    $("prof").className = "prof" + (s.avatar === "duo" ? " both" : "") + (s.avatar === "off" ? " quiet" : "");
    $("bubble").textContent = STEPS[s.step].say();
  }
  function render(focus) {
    root.lang = s.language;
    for (const b of root.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", b.dataset.lang === s.language);
    $("step").innerHTML = STEPS[s.step].html();
    for (const e of root.querySelectorAll("[data-w]")) e.style.setProperty("--w", e.dataset.w);
    $("error").textContent = "";
    $("progress").hidden = s.step === 0 || s.step === LAST;
    $("fill").style.setProperty("--p", s.step / (LAST - 1) * 100 + "%");
    $("count").textContent = t(`Question ${s.step} sur ${LAST - 1}`, `Question ${s.step} of ${LAST - 1}`);
    $("back").textContent = t("Retour", "Back");
    $("back").hidden = s.step === 0;
    $("skip").textContent = t("Répondre plus tard", "Answer later");
    $("skip").hidden = s.step === LAST;
    $("next").textContent = s.step === 0 ? t("Commencer", "Start") : s.step === LAST ? t("Entrer dans Professeur IA", "Enter Professeur IA") : editing ? t("Enregistrer", "Save") : t("Continuer", "Continue");
    face();
    if (focus) { $("step").querySelector("h1")?.focus({preventScroll: true}); root.scrollTo(0, 0); }
    save();
  }
  const go = n => { s.step = Math.max(0, Math.min(LAST, n)); render(true); };
  function finish(skipped) {
    s.done = true; save();
    // L'application écoute cet événement : elle applique le profil puis ouvre l'espace d'étude.
    const open = dispatchEvent(new CustomEvent("professeur:profil", {cancelable: true, detail: {skipped, profile: profile()}}));
    if (open) {
      $("error").textContent = "";
      $("bubble").textContent = skipped ? t("Pas de souci. Dans l'application, l'espace d'étude s'ouvrirait maintenant.", "No problem. In the app, the study space would open now.") : t("Profil enregistré. Dans l'application, ta première leçon s'ouvrirait maintenant.", "Profile saved. In the app, your first lesson would open now.");
      root.scrollTo(0, 0);
    }
  }

  function setMinutes(m) {
    s.minutesPerDay = m;
    $("time").textContent = dur(m);
    $("minutesPerDay").value = m;
    $("minutesPerDay").setAttribute("aria-valuetext", dur(m));
    for (const b of root.querySelectorAll("[data-min]")) b.setAttribute("aria-pressed", +b.dataset.min === m);
    $("sum").innerHTML = weekText();
  }
  $("form").addEventListener("input", e => {
    const {name, type, value} = e.target;
    if (type === "checkbox") {
      s[name] = [...root.querySelectorAll(`[name=${name}]:checked`)].map(i => name === "days" ? +i.value : i.value);
      if (name === "days") $("sum").innerHTML = weekText();
    } else if (name === "minutesPerDay") setMinutes(+value);
    else s[name] = value;
    $("error").textContent = "";
    if (name === "goal") { render(); $("goal-" + value).focus(); }
    if (name === "avatar") face();
    save();
  });
  $("form").addEventListener("click", e => {
    const b = e.target.closest("button");
    if (b?.dataset.min) { setMinutes(+b.dataset.min); save(); }
    if (b?.dataset.edit) { editing = true; go(+b.dataset.edit); }
  });
  $("form").addEventListener("submit", e => {
    e.preventDefault();
    s.name = s.name.trim();
    const problem = STEPS[s.step].check?.();
    if (problem) { $("error").textContent = problem; return; }
    if (s.step === LAST) return finish(false);
    const n = editing ? LAST : s.step + 1;
    editing = false;
    go(n);
  });
  $("back").addEventListener("click", () => { const n = editing ? LAST : s.step - 1; editing = false; go(n); });
  $("skip").addEventListener("click", () => finish(true));
  for (const b of root.querySelectorAll("[data-lang]")) b.addEventListener("click", () => { s.language = b.dataset.lang; render(); });

  // The page never closes itself with Escape: "Answer later" is the way out.
  root.addEventListener("cancel", e => e.preventDefault());

  // profileKey: the active study profile; saved: the answers stored on the server (or null);
  // language: the app language, used when nothing was answered yet.
  function open({profileKey = "", saved = null, language = "fr"} = {}) {
    KEY = "studyWelcomeProfile_v1:" + profileKey;
    editing = false;
    let old = null;
    if (saved && typeof saved === "object") old = {...saved, step: LAST};
    if (!old) try { old = JSON.parse(localStorage.getItem(KEY)); } catch {}
    s = old && typeof old === "object" ? {...EMPTY, ...old} : {...EMPTY, language: language === "en" ? "en" : "fr"};
    s.done = false;
    if (!STEPS[s.step]) s.step = 0;
    if (!root.open) root.showModal();
    render(true);
  }
  function close() { if (root.open) root.close(); }
  window.ProfesseurWelcome = {open, close, isOpen: () => root.open};
}
