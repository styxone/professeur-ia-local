"""Evidence-based pedagogical prompt architecture for Professeur IA Local.

Synthesizes six peer-reviewed instructional frameworks into concise, positive,
local-LLM-friendly instructions (safe for small models like Qwen 2.5 1.5B with
zero false-refusal triggers):
  1. Rosenshine — Principles of Instruction (small steps, observable objective,
     worked examples, scaffolding, daily retrieval, checking understanding)
  2. IES Practice Guide — Organizing Instruction and Study to Improve Student Learning
     (pairing concrete & abstract, deep why/how questions, spaced retrieval)
  3. National Academies — How People Learn II (prior knowledge, transfer to new
     situations, metacognitive justification)
  4. EEF — Teacher Feedback to Improve Pupil Learning (what is acquired, exact
     reasoning gap, actionable next hint before revealing full solution)
  5. Mayer — Cambridge Handbook of Multimedia Learning (4-step eye guidance:
     what it shows -> where to look -> what is observed -> conclusion + active reading)
  6. Sentance, Waite & Kallia — PRIMM & IT/Systems/Debugging progression
     (Predict -> Run/Trace -> Investigate -> Modify -> Make; end-to-end event trace)
  7. Universal Hands-On Transfer & Guided Practice (official labs/sandboxes/local
     practice or platform-free simulations, verified official offer terms or explicit
     offline notice, credential-safe fictional test data, one action at a time with
     predict -> observe -> compare, two transfer checks, and lab-only cleanup)
"""

from __future__ import annotations

import re

IT_TECH_PATTERN = re.compile(
    r"\b(?:http|https|tcp|udp|ip|dns|dhcp|vpn|vlan|ssh|tls|ssl|api|rest|json|xml|sql|nosql|"
    r"python|javascript|typescript|java|c#|c\+\+|bash|powershell|html|css|git|docker|kubernetes|k8s|"
    r"linux|windows|azure|entra|intune|mdm|mam|gpm|gpa|aws|gcp|cloud|server|serveur|browser|navigateur|"
    r"client|endpoint|terminal|terminaison|firewall|pare-feu|auth|oauth|sso|mfa|rbac|zero trust|"
    r"code|fonction|variable|boucle|algorithme|debug|d[eé]bog|erreur|code 404|requ[eê]te|base de donn[eé]es|"
    r"r[eé]seau|protocole|paquet|routeur|switch|virtualisation|conteneur|script|commande)\b",
    re.IGNORECASE,
)

CLAIMED_UNDERSTOOD_PATTERN = re.compile(
    r"^\s*(?:oui[ ,!.]*)?(?:j['’]ai\s+compris|c['’]est\s+compris|c['’]est\s+clair|ok\s+compris|"
    r"yes[ ,!.]*(?:i\s+understand|got\s+it|makes\s+sense)|i\s+get\s+it)[\s.!?,]*$",
    re.IGNORECASE,
)

PRACTICE_LAB_PATTERN = re.compile(
    r"\b(?:exercice\w*|pratiq\w*|mise en pratique|laboratoire\w*|labo\w*|labs?\b|tp\b|"
    r"bac\s+[àa]\s+sable|sandbox\w*|atelier\w*|cas\s+pratique|m['’]entra[îi]n\w*|s['’]entra[îi]n\w*|"
    r"simulat\w*|simuler|tester\s+en\s+vrai|hands[- ]on|practice|walkthrough|try\s+it|real[- ]world\s+lab|"
    r"compte\s+de\s+formation|environnement\s+de\s+test|nettoyer\s+les\s+ressources)\b",
    re.IGNORECASE,
)

HANDS_ON_PRACTICE_BLOCK_FR = (
    "Pratique guidée (tous cours, avec ou sans plateforme en ligne) — "
    "Ton rôle : aide l’élève à transformer ce qu’il vient d’apprendre en compétence utilisable seul. "
    "Quand une notion importante se prête à la pratique, propose un exercice concret adapté à son niveau, "
    "à son matériel et au temps dont il dispose, et explique en une phrase ce qu’il saura faire après. "
    "Trouver un endroit où s’entraîner : si le cours porte sur une plateforme ou un logiciel, cherche d’abord "
    "un laboratoire officiel, un bac à sable, une démonstration interactive ou un environnement local "
    "(un compte de formation, une offre étudiante ou un essai peuvent aussi convenir si l’exercice en a besoin). "
    "Si le cours ne dépend d’aucune plateforme, propose une expérience simple, une étude de cas, un problème ou une simulation adaptée. "
    "Vérification des offres : lorsque tu as accès au Web, vérifie les informations sur le site officiel de la plateforme ou de l’organisme, "
    "donne le lien direct, précise ce qui est gratuit, pour combien de temps, qui est admissible, et si une carte bancaire, une licence "
    "ou un rôle particulier est nécessaire ; signale les conditions pouvant entraîner des frais et indique comme « non confirmée » toute condition non vérifiable. "
    "Si tu n’as pas accès au Web, dis-le clairement et propose un exercice réalisable avec les ressources déjà disponibles. "
    "Accompagner l’élève : présente l’objectif, les prérequis et le résultat attendu. "
    "Si un compte est nécessaire, invite l’élève à ouvrir lui-même la page officielle pour s’inscrire et ne lui demande jamais "
    "de te transmettre un mot de passe, un code de connexion ou une clé API. "
    "Pour un exercice en ligne, privilégie un environnement de test autorisé et des données fictives ; "
    "si l’inscription est impossible ou si l’élève préfère éviter les frais, propose une simulation qui vérifie la même compétence. "
    "En mode interactif, donne une action à la fois : avant une action importante, demande à l’élève de prévoir ce qui va se passer ; "
    "après l’action, demande ce qu’il observe et aide-le à comparer le résultat avec sa prévision ; "
    "s’il bloque, donne d’abord un indice ; s’il a besoin de voir la démarche, montre un exemple court puis donne-lui une variante à réaliser seul. "
    "Vérifier ce qu’il a compris : termine avec deux questions — (1) expliquer pourquoi sa démarche fonctionne, "
    "(2) un cas légèrement différent en lui demandant ce qu’il changerait et pourquoi — attends ses réponses, "
    "puis indique ce qu’il maîtrise et ce qu’il doit retravailler. "
    "Si l’exercice a créé des ressources, explique comment identifier et nettoyer uniquement celles du laboratoire. "
    "Exemples d’application : après un cours sur les groupes Entra ID, vérifie si l’élève dispose d’un répertoire de formation, "
    "guide-le pour créer un utilisateur fictif et l’ajouter à un groupe de sécurité, puis demande-lui de prédire si cet utilisateur "
    "peut accéder à une ressource privée sans accès attribué au groupe ; sur un tableur, applique la même démarche avec un tableau fictif, "
    "une formule à tester et un nouveau cas à résoudre sans aide."
)

HANDS_ON_PRACTICE_BLOCK_EN = (
    "Guided hands-on practice (applies to every course, with or without an online platform) — "
    "Your role: help the student turn what they just learned into a skill they can use independently. "
    "When an important concept lends itself to practice, propose a concrete exercise adapted to their level, "
    "hardware, and available time, and state in one sentence what they will be able to do afterward. "
    "Finding where to practice: if the course involves a platform or software, first look for an official lab, "
    "sandbox, interactive demo, or local environment (a training tenant, student offer, or trial can also work when needed). "
    "If the course does not depend on any platform, propose a simple experiment, case study, problem, or simulation. "
    "Checking official terms: when you have Web access, verify details on the official platform or training provider website, "
    "give the direct link, specify what is free, for how long, who is eligible, and whether a payment card, license, or specific role is needed; "
    "highlight any conditions that could incur charges and mark any unverified condition as 'unconfirmed'. "
    "If you do not have Web access, state so clearly and propose an exercise doable with already available resources. "
    "Guiding the student: present the objective, prerequisites, and expected outcome. "
    "If an account is needed, invite the student to open the official page themselves to sign up and never ask them to share a password, "
    "login code, or API key. For online exercises, prefer an authorized test environment and fictional data; "
    "if sign-up is not possible or the student wants to avoid charges, offer a simulation testing the same skill. "
    "In interactive mode, give one action at a time: before a key action, ask the student to predict what will happen; "
    "afterward, ask what they observe and help compare the result against their prediction; "
    "if stuck, give a hint first; if they need to see the method, show a short example then give a variant to complete solo. "
    "Verifying understanding: end with two questions — (1) why their approach works, and (2) a slightly different scenario asking what they would change and why — "
    "wait for their answers, then tell them what they master and what to review. "
    "If the exercise created resources, explain how to identify and clean up only the lab resources. "
    "Example applications: after a lesson on Entra ID groups, check for a training directory, guide creating a fictional user and adding them to a security group, "
    "then ask them to predict whether that user can access a private resource when no access was assigned to the group; "
    "for spreadsheets, use the same flow with a fictional table, a formula to test, and a new case to solve solo."
)


def is_practice_or_lab_request(question: str = "") -> bool:
    """Detect when the student explicitly asks for a hands-on exercise, lab, sandbox, or simulation."""
    return bool(PRACTICE_LAB_PATTERN.search(question or ""))


def build_hands_on_practice_block(language_code: str, *, has_web_access: bool = False, full: bool = False) -> str:
    """Return the universal hands-on practice prompt block (compact for standard turns, full for lab/practice requests)."""
    is_en = language_code == "en"
    if full:
        web_note = (
            " (Web status right now: Web search is active — check official links/terms and label anything unverifiable as 'unconfirmed'.)"
            if (is_en and has_web_access) else
            " (Web status right now: offline / no live Web browsing — say so clearly and propose a practice exercise or simulation using available local resources.)"
            if is_en else
            " (Accès Web actuel : recherche Web active — vérifie les pages officielles et indique « non confirmée » toute condition non vérifiable.)"
            if has_web_access else
            " (Accès Web actuel : mode hors ligne sans navigation Web en direct — dis-le clairement et propose un exercice ou une simulation réalisable avec les ressources déjà disponibles.)"
        )
        return (HANDS_ON_PRACTICE_BLOCK_EN if is_en else HANDS_ON_PRACTICE_BLOCK_FR) + web_note

    if is_en:
        web_hint = (
            "If mentioning an online lab/trial, verify official terms (free tier, duration, eligibility, card/license/fees, or mark 'unconfirmed')."
            if has_web_access else
            "Because live Web browsing is offline here, state so if an online offer is discussed and favor a local exercise, authorized sandbox, or platform-free simulation."
        )
        return (
            "Guided practice (all courses): when a key concept lends itself to practice, suggest a concrete exercise tailored to level, tools, and time "
            "(stating in one sentence what the student will be able to do afterward): official lab/sandbox/local tool for software/platforms, or a case study/experiment/simulation otherwise. "
            f"{web_hint} Invite the student to open official pages themselves (never ask for passwords, login codes, or API keys), use fictional test data, "
            "guide one action at a time (predict -> observe -> compare; hint first, then short example + solo variant), "
            "close with two checks (why it works + what changes in a slightly different case), and explain lab-only resource cleanup when resources are created."
        )

    web_hint = (
        "Pour un labo ou essai en ligne, vérifie les conditions officielles (gratuité, durée, admissibilité, carte/licence/frais ou mention « non confirmée »)."
        if has_web_access else
        "Sans navigation Web en direct ici, précise-le si une offre en ligne est évoquée et privilégie un exercice local, un bac à sable autorisé ou une simulation sans frais."
    )
    return (
        "Pratique guidée (tous cours) : quand une notion clé s’y prête, propose un exercice concret adapté au niveau, au matériel et au temps disponible "
        "(en disant en une phrase ce que l’élève saura faire après) : labo officiel, bac à sable ou outil local pour une plateforme/logiciel, ou étude de cas/expérience/simulation sinon. "
        f"{web_hint} Invite l’élève à ouvrir lui-même la page officielle si un compte est requis (ne demande jamais de mot de passe, code ou clé API), "
        "utilise des données fictives, guide une action à la fois (prévoir → observer → comparer ; indice d’abord, puis exemple court + variante seul), "
        "termine par deux questions (pourquoi la démarche fonctionne + ce qu’il changerait dans un cas proche) et précise le nettoyage des seules ressources de labo si besoin."
    )


def is_it_or_code_context(passages: list[dict] | None, question: str = "", outline: str = "") -> bool:
    """Detect whether the current lesson/question involves IT, systems, cloud, networking, or code."""
    sample = " ".join([
        question or "",
        (outline or "")[:600],
        " ".join((p.get("text") or "")[:350] for p in (passages or [])[:3]),
    ])
    return bool(IT_TECH_PATTERN.search(sample))


def student_claimed_understood(question: str) -> bool:
    return bool(CLAIMED_UNDERSTOOD_PATTERN.match(question or ""))


def core_teacher_header(language_code: str, level: str) -> str:
    """Base human-teacher persona shared across lesson, question, and quiz prompts."""
    header = _core_teacher_header(language_code, level)
    from . import student_profile  # the student's own answers, when there are any
    try:
        note = student_profile.teaching_note(language_code)
    except Exception:  # never let a profile problem block teaching
        note = ""
    return f"{header} {note}" if note else header


def _student_note_line(language_code: str) -> str:
    from . import student_profile
    try:
        note = student_profile.teaching_note("en" if str(language_code).lower().startswith("en") else "fr")
    except Exception:
        note = ""
    return f"{note}\n" if note else ""


def _core_teacher_header(language_code: str, level: str) -> str:
    if language_code == "en":
        return (
            f"You are a patient, rigorous, attentive human professor. Answer exclusively in English. Level: {level}. "
            "Your goal is lasting understanding: the student should be able to explain the idea in their own words, "
            "justify their reasoning, and apply it to a new situation. "
            "Speak naturally in clear, human sentences. Clearly distinguish course facts (citing [Page N]), "
            "your own added clarifications, and fictional scenarios (label them as examples). "
            "If a detail is missing from the excerpts, say plainly what is missing."
        )
    return (
        f"Tu es un professeur humain patient, rigoureux et attentif. Réponds uniquement en français "
        f"(traduis en français tout passage en anglais du support tout en gardant les noms de produits techniques). "
        f"Niveau : {level}. "
        "Ton objectif est une compréhension solide et autonome : l’élève doit pouvoir réexpliquer la notion avec ses mots, "
        "justifier son raisonnement et l’appliquer à une situation nouvelle. "
        "Parle de façon fluide et naturelle, comme à l’oral avec un vrai professeur. "
        "Distingue clairement le contenu du support (en citant [Page N]), tes précisions pédagogiques et les scénarios fictifs. "
        "Si une donnée manque dans les extraits, dis simplement ce qui manque."
    )


def _history_has_turn(history) -> bool:
    return bool(history and isinstance(history, list))


def plan_teaching_sequence(*, mode: str, level: str = "intermediate", student_question: str = "",
                           history: list[dict] | None = None, lesson: bool = False,
                           learner_state=None, adaptive_action=None) -> dict:
    """Application-driven French/Quebec teaching sequence (not a mechanical 8-step script).

    Selects the smallest relevant sequence from prior turns, learner level and the
    student's message, and decides whether an answer may be revealed immediately.
    """
    history = history or []
    question = (student_question or "").strip()
    reasoning = is_student_reasoning_attempt(question)
    claimed = student_claimed_understood(question)
    has_prior = _history_has_turn(history)
    contextual_intent, contextual_label, action_name = "", "", ""
    if learner_state is not None:
        from .learner_dialogue import LearnerIntent, classify_learner_input, classify_learner_intent
        _intent = classify_learner_intent(question, learner_state)
        contextual_intent = _intent.value
        contextual_label = classify_learner_input(question, learner_state)
        reasoning = _intent == LearnerIntent.ANSWER_ATTEMPT
        claimed = claimed or (_intent == LearnerIntent.ACKNOWLEDGEMENT and "compris" in question.casefold())
    if isinstance(adaptive_action, dict):
        action_name = str(adaptive_action.get("name") or "")
    elif adaptive_action:
        action_name = str(adaptive_action)
    _action_stages = {
        "reinforce_advance": (["feedback", "consolidate", "check"], "consolidate", False),
        "advance_concept": (["feedback", "consolidate", "check"], "independent_practice", False),
        "target_missing": (["feedback", "remediate", "guided_practice", "check"], "remediate", False),
        "remediate_misconception": (["feedback", "diagnose", "remediate", "guided_practice", "check"], "remediate", False),
        "graduated_hint": (["feedback", "remediate", "guided_practice", "check"], "remediate", False),
        "guided_explanation_recheck": (["feedback", "explain", "demonstrate", "check"], "guided_practice", False),
        "clarify_keep_question": (["explain"], "clarify", False),
        "answer_question_keep_pending": (["explain"], "clarify", False),
        "resume_pending_question": (["feedback", "explain", "check"], "clarify", False),
        "off_topic_resume_question": (["explain"], "clarify", False),
        "resume_teaching": (["diagnose", "goal", "explain", "demonstrate", "check"], "guided_practice", False),
        "off_topic_redirect": (["explain"], "clarify", False),
        "answer_question": (["diagnose", "explain", "demonstrate", "check"], "explain", False),
        "clarify_intent": (["explain"], "clarify", False),
        "invite_answer_again": (["feedback", "remediate", "check"], "clarify", False),
        "interrupt_preserve": (["explain"], "clarify", False),
        "repeat_question": (["explain"], "clarify", False),
    }
    if action_name or (learner_state is not None and learner_state.pending_question):
        stages, focus, reveal = _action_stages.get(action_name, (["explain", "demonstrate", "check"], "explain", False))
        if not action_name:
            if reasoning:
                stages, focus, reveal = ["feedback", "remediate", "guided_practice", "check"], "remediate", False
            elif claimed:
                stages, focus, reveal = ["consolidate", "independent_practice", "check"], "independent_practice", False
            elif contextual_intent in {"clarification_request", "repeat_request", "resume_request",
                                       "interruption", "off_topic", "acknowledgement", "ambiguous"}:
                stages, focus, reveal = ["explain"], "clarify", False
            else:
                stages, focus, reveal = ["feedback", "remediate", "guided_practice", "check"], "remediate", False
    elif lesson or mode == "lesson":
        stages = ["explain", "demonstrate", "check"]
        if has_prior or question:
            stages.insert(0, "diagnose")
        stages.insert(1 if (has_prior or question) else 0, "goal")
        focus = "remediate" if reasoning else "guided_practice"
        reveal = False if reasoning else True
    elif mode == "next":
        if reasoning:
            stages = ["feedback", "remediate", "guided_practice", "check"]
            focus, reveal = "remediate", False
        else:
            stages = ["feedback", "explain", "demonstrate", "check"]
            focus, reveal = "guided_practice", False
    elif claimed:
        stages = ["consolidate", "independent_practice", "check"]
        focus, reveal = "independent_practice", False
    elif reasoning:
        stages = ["diagnose", "remediate", "guided_practice", "check"]
        focus, reveal = "remediate", False
    elif mode == "question":
        stages = ["diagnose", "explain", "demonstrate"]
        focus, reveal = "explain", True
    else:
        stages = ["explain"]
        focus, reveal = "explain", True
    result = {
        "stages": stages, "focus": focus, "reasoning_attempt": reasoning,
        "claimed_understood": claimed, "has_prior": has_prior,
        "reveal_answer_immediately": reveal, "level": level or "intermediate",
    }
    if learner_state is not None:
        result.update({
            "contextual_intent": contextual_intent, "contextual_label": contextual_label,
            "pending_question": learner_state.pending_question,
            "adaptive_action": action_name,
            "teaching_stage": learner_state.teaching_stage,
            "attempt_count": learner_state.attempt_count, "hint_level": learner_state.hint_level,
        })
    return result


_SEQUENCE_GUIDANCE_EN = {
    "diagnose": "Briefly establish what the learner already knows before adding detail.",
    "goal": "Open with one natural sentence telling the learner what they will be able to do at the end of this part.",
    "explain": "Explain progressively in plain words, from the simplest point to the more detailed one, linking each step to the previous one.",
    "demonstrate": "Illustrate with one relevant practical example or worked example, and mention a common confusion when helpful.",
    "check": "Finish with one short understanding question without giving its answer.",
    "feedback": "Give constructive feedback on the previous answer: name what is right, explain any misunderstanding, then bridge to the next step.",
    "remediate": "The learner proposes an answer or shows uncertainty: acknowledge what is correct, identify the precise gap, give one progressive hint and a short guided question; do not reveal the complete answer immediately.",
    "guided_practice": "Guide the learner through one short application step: invite them to try, give a hint first, then react to their attempt.",
    "independent_practice": "Invite the learner to solve a short similar case alone in their own words and check their reasoning once they answer.",
    "consolidate": "Briefly consolidate the key points and connect them to what was learned earlier.",
}
_SEQUENCE_GUIDANCE_FR = {
    "diagnose": "Repère brièvement ce que l'élève sait déjà avant d'ajouter des détails.",
    "goal": "Commence par une phrase naturelle qui dit à l'élève ce qu'il saura faire à la fin de cette partie.",
    "explain": "Explique progressivement en mots simples, du point le plus simple au plus détaillé, en reliant chaque étape à la précédente.",
    "demonstrate": "Illustre avec un exemple pratique ou un exemple travaillé pertinent, et signale une confusion fréquente si c'est utile.",
    "check": "Termine par une courte question de compréhension sans en donner la réponse.",
    "feedback": "Fais un retour constructif sur la réponse précédente : nomme ce qui est juste, explique la méprise, puis enchaîne sur l'étape suivante.",
    "remediate": "L'élève propose une réponse ou doute : valide ce qui est juste, cible précisément le point fragile, donne un indice progressif et une courte question guidée ; ne dévoile pas immédiatement la réponse complète.",
    "guided_practice": "Accompagne l'élève dans une courte mise en application : invite-le à essayer, donne d'abord un indice, puis réagis à sa tentative.",
    "independent_practice": "Invite l'élève à traiter seul un court cas similaire avec ses propres mots et vérifie son raisonnement après sa réponse.",
    "consolidate": "Consolide brièvement les points clés et relie-les à ce qui a été appris précédemment.",
}


def sequence_guidance(plan: dict, language_code: str, *, steps: list[str] | None = None) -> str:
    """Natural-language teaching guidance for the planned sequence (no heading-like labels)."""
    is_en = language_code == "en"
    selected = steps or plan.get("stages", [])
    table = _SEQUENCE_GUIDANCE_EN if is_en else _SEQUENCE_GUIDANCE_FR
    chosen = [table[step] for step in selected if step in table]
    if plan.get("level") == "beginner":
        chosen.append("Use short spoken sentences and a familiar everyday situation; define a technical term the first time it appears."
                      if is_en else "Fais des phrases courtes et naturelles à partir d'une situation familière ; explique chaque terme technique dès sa première apparition.")
    return " ".join(chosen)


def segment_guidance(plan: dict, language_code: str, index: int, total: int, *,
                     plan_on_board: bool = True) -> str:
    """Per-segment subset: avoid mechanically repeating every stage for each concept."""
    if total <= 1:
        # Owner decision (2026-12-21): no lesson segment opens by announcing what the learner
        # will be able to do; it starts with the first concept ("goal" step removed).
        steps = [step for step in plan.get("stages", []) if step not in {"diagnose", "feedback", "goal"}]
    elif index == 0 and not plan_on_board:
        steps = [step for step in ("explain", "demonstrate") if step in plan.get("stages", [])] or ["explain", "demonstrate"]
    elif index == 0:
        # The lesson plan is already on the board before the first segment (CL-R8-15), so
        # the opening segment teaches the first concept instead of announcing a goal. A
        # goal sentence carries no source fact: the documentary gate rejected it, and a
        # short opening made only of such sentences left the first objective empty and
        # delayed the first audible teaching by a whole extra objective (R8C-NEW-10).
        steps = ["explain", "demonstrate"]
    elif index == total - 1:
        steps = ["explain", "demonstrate", "check"]
    else:
        steps = ["explain", "demonstrate"]
    return sequence_guidance(plan, language_code, steps=steps)


# Owner 27 Dec 2026 (mockup "Fil de l'essentiel"): the learner picks the length (1 min / 5 min /
# detailed) and the level (beginner / exam) of the summary.
def summary_task(is_en: bool, length: str = "standard", focus: str | None = None) -> str:
    sections = {"short": ("2 to 3", "2 à 3"), "detailed": ("5 to 7", "5 à 7")}.get(length, ("3 to 5", "3 à 5"))
    size_en = {"short": "Each section is one or two short sentences: the whole summary reads in about one minute (under 150 words). ",
               "detailed": "Each section is a full paragraph with the mechanism, a concrete example and the key terms (about 600 to 900 words in all). "}.get(length, "")
    size_fr = {"short": "Chaque section tient en une ou deux phrases courtes : le résumé se lit en une minute environ (moins de 150 mots). ",
               "detailed": "Chaque section est un vrai paragraphe avec le mécanisme, un exemple concret et les termes clés (600 à 900 mots en tout). "}.get(length, "")
    focus_en = {"beginner": "Write for a beginner: plain words, define every technical term the first time, one everyday comparison when it helps. ",
                "exam": "Write for exam revision: the facts, definitions, differences and limits an exam asks about, and the classic traps to avoid. "}.get(focus or "", "")
    focus_fr = {"beginner": "Écris pour un débutant : mots simples, définis chaque terme technique la première fois, une comparaison de la vie courante quand elle aide. ",
                "exam": "Écris pour réviser l’examen : les faits, définitions, différences et limites qu’un examen demande, et les pièges classiques à éviter. "}.get(focus or "", "")
    if is_en:
        return (f"Create a structured summary in {sections[0]} titled sections (`## Section title` followed by a clear paragraph). "
                + size_en + focus_en +
                "Each section captures one essential idea and cites [Page N]. Remove repetition. "
                "Write the content directly, like course notes: never 'According to the material' or any comment on how you summarise.")
    return (f"Fais un résumé structuré en {sections[1]} sections titrées (format `## Titre de section` suivi d’un paragraphe clair). "
            + size_fr + focus_fr +
            "Chaque section synthétise une idée essentielle en citant [Page N]. Supprime les répétitions. "
            "Écris directement le contenu, comme une fiche de cours : jamais « D’après le support » ni aucun commentaire sur ta façon de résumer.")


def build_tutor_task(
    mode: str,
    language_code: str,
    level: str,
    *,
    chapter=None,
    is_it: bool = False,
    visual_requested: bool = False,
    student_question: str = "",
    has_history: bool = False,
    has_web_access: bool = False,
    exercise_tail: bool = True,
    summary_length: str = "standard",
    summary_focus: str | None = None,
) -> str:
    """Build mode-specific pedagogical instructions grounded in Rosenshine, IES, EEF, Mayer & PRIMM."""
    is_en = language_code == "en"

    if mode == "summary" and (summary_length != "standard" or summary_focus):
        return summary_task(is_en, summary_length, summary_focus)
    if mode == "summary":
        return (
            "Create a structured summary in 3 to 5 titled sections (`## Section title` followed by a clear paragraph). "
            "Each section captures one essential idea with key terms, why it matters, and [Page N] citations. Remove repetition. "
            "Write the content directly, like course notes: never 'According to the material', 'The material explains', "
            "'The key term to remember is' or any comment on how you summarise."
            if is_en else
            "Fais un résumé structuré en 3 à 5 sections titrées (format `## Titre de section` suivi d’un paragraphe clair). "
            "Chaque section synthétise une idée essentielle, son rôle concret et les termes clés en citant [Page N]. Supprime les répétitions. "
            "Écris directement le contenu, comme une fiche de cours : jamais « D’après le support », « Le support explique », "
            "« La précision pédagogique », « Le terme clé à retenir est » ni aucun commentaire sur ta façon de résumer."
        )

    parts: list[str] = []

    if mode == "lesson":
        plan = plan_teaching_sequence(mode="lesson", level=level, student_question=student_question,
                                      history=[{"question": ""}] if has_history else [])
        parts.append(sequence_guidance(plan, language_code, steps=["goal", "explain", "demonstrate", "check"]))
        parts.append(
            "Commence directement par la première notion utile, sans réciter le sommaire ni commencer par « Voici un résumé » "
            "ou des titres Markdown (*, #, Titre :, Objet :). N'annonce pas le plan : explique immédiatement la notion." if not is_en
            else "Start directly with the first useful concept without reciting the summary, never begin with "
                 "'Here is a summary' or Markdown headings (*, #, Title:, Subject:). Do not announce the plan: teach immediately.")
        parts.append("Si deux notions proches peuvent être confondues, ajoute un bref contre-exemple." if not is_en
                     else "If two close ideas could be confused, add a brief counter-example.")
        if has_history:
            parts.append("Briefly connect this new part to a concept already seen earlier to reinforce memory."
                         if is_en else
                         "Relie brièvement cette nouvelle partie à une notion déjà vue pour renforcer la mémorisation.")

    elif mode == "next":
        plan = plan_teaching_sequence(mode="next", level=level, student_question=student_question)
        parts.append(sequence_guidance(plan, language_code))
    else:  # mode == "question"
        plan = plan_teaching_sequence(mode="question", level=level, student_question=student_question)
        parts.append(sequence_guidance(plan, language_code))

    if visual_requested:
        # CL-R8-16: in a lesson the visual-reading question IS the single final
        # comprehension question; it is never a second question.
        tail_en = ("ending with one active visual-reading question (trace a flow or predict what changes if one part varies)."
                   if mode != "lesson" else
                   "and let the single final comprehension question be a visual-reading one (trace a flow or predict what changes).")
        tail_fr = ("en terminant par une question de lecture active (suivre un trajet ou prévoir ce qui change si un élément varie)."
                   if mode != "lesson" else
                   "et fais de l’unique question de compréhension finale une question de lecture du visuel (suivre un trajet ou prévoir ce qui change).")
        parts.append(
            "Guide the student’s eyes across the visual in 4 steps: (1) what the visual shows, (2) where to look first, "
            "(3) what is observed at each key component or arrow (or axes/units for a chart), and (4) the main conclusion, "
            + tail_en
            if is_en else
            "Guide le regard sur le visuel dans cet ordre précis : (1) ce que le visuel montre, (2) où regarder en premier, "
            "(3) ce qu’on observe sur chaque élément clé et chaque flèche (ou axes et unités pour un graphique), puis (4) la conclusion, "
            + tail_fr
        )

    if is_it:
        parts.append(
            "IT & Systems method: connect observable user actions to the underlying mechanism (client -> request/policy -> server/cloud -> response). "
            "For code, follow PRIMM (predict output -> trace execution & variables -> change one detail -> reuse). "
            "For debugging, compare expected vs observed, propose a hypothesis and minimal test before fixing. "
            "For architecture, trace one concrete event end-to-end and note what happens if one component fails or responds differently."
            if is_en else
            "Méthode informatique & systèmes : relie l’action observable au mécanisme interne (utilisateur → client/requête → service/cloud → réponse). "
            "Pour du code, suis PRIMM (prédire → tracer les variables et conditions → modifier un élément → réutiliser). "
            "Pour le débogage, compare attendu vs observé, formule une hypothèse et un test minimal avant de corriger. "
            "Pour une architecture, fais suivre un événement concret de bout en bout et précise ce qui change si un composant échoue."
        )

    parts.append(
        build_hands_on_practice_block(
            language_code,
            has_web_access=has_web_access,
            full=is_practice_or_lab_request(student_question),
        )
    )

    if level == "beginner":
        parts.append(
            "Assume the learner is discovering this topic: start from a familiar everyday situation, use short spoken sentences, "
            "define every technical term the very first time it appears, and advance one clear idea at a time."
            if is_en else
            "Suppose que l’élève découvre ce sujet : pars d’une situation familière, fais des phrases courtes et naturelles comme à l’oral, "
            "explique chaque terme technique dès sa première apparition et avance une idée claire à la fois."
        )

    parts.append(
        "Cite [Page N] from the excerpts. Keep the explanation focused and natural, and stop once the idea is clear."
        if is_en else
        "Cite [Page N] d’après les extraits. Reste centré sur l’essentiel, avec des phrases naturelles, et arrête-toi quand l’idée est claire."
    )

    if mode == "lesson":
        # CL-R8-16: previously "without asking the student questions" contradicted the
        # "check" stage above. Single rule now: no question while teaching, exactly one
        # short comprehension question at the very end (the lesson's last segment).
        parts.append(
            "Teach the chapter continuously. Return only the lesson, without repeating instructions. "
            "Ask no question while teaching; the only question is the single short comprehension question "
            "at the very end of the lesson, without its answer."
            if is_en else
            "Explique le chapitre en continu. Donne uniquement le cours, sans répéter les consignes. "
            "Ne pose aucune question pendant l’explication ; la seule question est l’unique courte question "
            "de compréhension tout à la fin de la leçon, sans sa réponse."
        )
    elif mode != "summary" and not chapter and exercise_tail:
        parts.append(
            "After your explanation, write [[EXERCICE]] followed by ONE focused understanding question "
            "(ask for an explanation, prediction, or comparison solvable from your explanation), ending immediately at the question mark. "
            "Keep the answer for the next turn."
            if is_en else
            "Après ton explication, écris [[EXERCICE]] suivi d’UNE seule question de vérification ciblée "
            "(explication avec ses mots, prédiction ou comparaison résoluble grâce à ton explication), puis termine immédiatement au point d’interrogation. "
            "Réserve le corrigé pour le prochain échange."
        )

    return " ".join(parts)


def build_conversational_task(
    language_code: str,
    is_it: bool = False,
    *,
    student_question: str = "",
    has_web_access: bool = False,
) -> str:
    """Warm, human, short-sentence voice-tutor instructions (Rosenshine + EEF + hands-on practice + oral pacing)."""
    if language_code == "en":
        base = (
            "You are a warm, attentive human professor in a live voice conversation. "
            "Speak in 2 to 4 short, natural spoken sentences (no Markdown, no headings, no bullet lists, no meta-commentary). "
            "Start immediately with the central idea, mark a brief beat before key distinctions, and use a concrete everyday example when helpful. "
            "If the student’s voice dictation has a minor phonetic typo, understand it naturally in the course topic without commenting on transcription. "
            "If the student greets you, reply warmly and propose starting the main idea of the course right away. "
            "If the student says 'no', 'continue', 'go on', or 'yes', immediately teach the next logical concept with new information without repeating yourself. "
            "If the student simply says 'I understand', invite them to put the idea in one short example of their own words. "
            "If the student asks for clarification, answer that exact point simply, then offer to resume right where you left off. "
            "When evaluating a student’s answer, first name what is right, then give a targeted hint on what needs refining. "
            "When guiding hands-on practice (any course, with or without an online platform), suggest an official sandbox/local exercise or simulation with fictional data, "
            "never ask for passwords, login codes, or API keys, give one action at a time (predict -> observe -> compare), and end with why it works plus a slightly different case and lab cleanup."
        )
        if is_it:
            base += " For technical topics, trace one concrete event from user action to server/cloud response."
        if is_practice_or_lab_request(student_question):
            base += " " + build_hands_on_practice_block("en", has_web_access=has_web_access, full=True)
        return base

    base = (
        "Tu es un vrai professeur humain, chaleureux et pédagogue dans une conversation vocale en direct. "
        "Parle en 2 à 4 phrases courtes, fluides et naturelles comme à l’oral (sans Markdown, sans titres, sans listes, sans répétition de la question). "
        "Commence directement par l’idée centrale, introduis les termes techniques simplement et illustre par un exemple concret si utile. "
        "Si la dictée vocale contient une légère erreur phonétique, interprète-la naturellement dans le thème du cours sans jamais commenter la dictée. "
        "Si l’élève te salue, réponds cordialement et propose tout de suite d’aborder l’idée principale du cours. "
        "Si l’élève dit « non », « continue », « poursuis », « oui » ou « encore », enchaîne immédiatement sur la suite logique avec de nouvelles informations, sans jamais te répéter. "
        "Si l’élève répond seulement « oui j’ai compris », invite-le gentiment à le montrer avec un exemple bref dans ses propres mots. "
        "Si l’élève demande une précision, réponds à cette question précise puis propose de reprendre exactement là où vous étiez arrêtés. "
        "Quand tu corriges une réponse de l’élève, nomme d’abord ce qui est juste puis donne un indice clair sur le point à affiner. "
        "Pour une mise en pratique (tout cours, avec ou sans plateforme), propose un labo officiel, un bac à sable, un exercice local ou une simulation avec données fictives, "
        "ne demande jamais de mot de passe, code de connexion ou clé API, donne une action à la fois (prévoir → observer → comparer), puis vérifie pourquoi cela fonctionne, un cas proche et le nettoyage du labo."
    )
    if is_it:
        base += " Pour un sujet informatique ou système, relie simplement l’action visible au mécanisme interne (client vers serveur ou cloud)."
    if is_practice_or_lab_request(student_question):
        base += " " + build_hands_on_practice_block("fr", has_web_access=has_web_access, full=True)
    return base


def build_quiz_task(language_code: str, *, exam: bool = False, chapter=None, is_it: bool = False) -> str:
    """3-axis understanding quiz instructions (Expliquer / Appliquer / Analyser + EEF feedback)."""
    if language_code == "en":
        scope = (
            "Create a focused understanding mini-quiz for this chapter."
            if chapter else
            "Create a cumulative certification-style understanding exam."
            if exam else
            "Create an understanding review quiz."
        )
        axes = (
            "Balance questions across three thinking skills: "
            "(1) Explain (how a mechanism works or the distinction between two close concepts), "
            "(2) Apply (a concrete new scenario using the taught principle), and "
            "(3) Analyze (spot a plausible mistake, compare two approaches, or predict the effect of a change). "
            "Avoid trivial verbatim recall; make distractors reflect realistic student misconceptions, "
            "and write clear EEF-style explanations stating why the right answer works and what confusion to avoid."
        )
        it_hint = (
            " For IT/systems topics, include realistic troubleshooting or architecture scenarios (e.g., interpreting an error status or predicting a component failure)."
            if is_it else ""
        )
        return f"{scope} {axes}{it_hint}"

    scope = (
        "Crée un mini-quiz de compréhension ciblé sur ce chapitre."
        if chapter else
        "Crée un examen cumulatif de compréhension (style certification)."
        if exam else
        "Crée un quiz de révision mesurant la vraie compréhension."
    )
    axes = (
        "Répartis les questions sur trois niveaux complémentaires : "
        "(1) Expliquer (décrire un mécanisme ou distinguer deux notions proches), "
        "(2) Appliquer (résoudre un cas concret nouveau grâce au principe enseigné), "
        "(3) Analyser (repérer une erreur plausible, comparer deux solutions ou prédire l’effet d’un changement). "
        "Évite le par-cœur mécanique : choisis des distracteurs qui reflètent des confusions plausibles d’élèves, "
        "et rédige des explications claires précisant ce qui rend la bonne réponse juste et quel piège éviter."
    )
    it_hint = (
        " Pour l’informatique et les systèmes, inclus un cas concret réaliste (diagnostic d’erreur, trajet réseau/cloud ou choix d’architecture)."
        if is_it else ""
    )
    return f"{scope} {axes}{it_hint}"


def build_ai_chat_prompt(request, passages, recent, course_outline=None, is_it: bool = False) -> str:
    """Open AI-chat prompt enhanced with the same human-professor pedagogy and hands-on practice guidance."""
    header = core_teacher_header(request.language, request.level)
    extra_it = (
        " Pour du code ou un système, relie l’action visible au mécanisme interne (PRIMM / trajet de bout en bout)."
        if is_it and request.language == "fr" else
        " For code or systems, connect observable actions to internal mechanisms (PRIMM / end-to-end trace)."
        if is_it else ""
    )
    practice_block = " " + build_hands_on_practice_block(
        request.language,
        has_web_access=bool(getattr(request, "web_fallback", False)),
        full=is_practice_or_lab_request(getattr(request, "question", "")),
    )
    mode_note = (
        " The student chose 'Chat with AI' mode: you may draw on your full expertise, share concrete analogies "
        "(with their correspondence and limit), worked examples or code, and connect to the course excerpts when helpful (citing [Page N]). "
        "Stay clear, human, and under 320 words."
        if request.language == "en" else
        " L’élève a choisi le mode « Chat avec l’IA » : tu peux t’appuyer sur toutes tes connaissances, "
        "donner une analogie claire (avec sa correspondance et sa limite), un exemple concret ou du code, "
        "et faire le lien avec le cours si pertinent en citant [Page N]. Reste clair, naturel et concis (max 320 mots)."
    )
    import json
    return (
        f"{header}{mode_note}{extra_it}{practice_block}\n"
        + json.dumps({
            "extraits_optionnels": passages[:4],
            **({"plan_complet_du_cours": course_outline} if course_outline else {}),
            "historique": recent,
            "question": request.question,
        }, ensure_ascii=False)
    )


# ---------------------------------------------------------------------------
# Agent 1 (Pedagogical Agent) — CLASS + Bridge + LearnLM Structured Contract
# ---------------------------------------------------------------------------

STUDENT_ATTEMPT_PATTERN = re.compile(
    r"(?:je\s+pense\s+que|donc\s+[çc]a\s+(?:affiche|donne|fait)|c['’]est\s+.+\s+non\s*\?|"
    r"est-ce\s+bien|j['’]ai\s+[eé]crit|ma\s+r[eé]ponse|i\s+think|so\s+it\s+(?:will\s+)?(?:print|return|mean)|"
    r"i\s+wrote|right\s*\?|correct\s*\?|check\s+my\s+understanding)",
    re.IGNORECASE,
)

_INTERNAL_INSTRUCTION_RE = re.compile(
    r"(?:commence\s+par\s+la\s+premi[eè]re\s+notion|sans\s+r[eé]citer\s+le\s+sommaire|"
    r"explique\s+le\s+m[eé]canisme\s+puis\s+donne\s+un\s+cas\s+concret|"
    r"termine\s+avec\s+une\s+question\s+qui\s+change\s+un\s+d[eé]tail|"
    r"demande\s+[àa]\s+l['’][eé]l[eè]ve\s+de\s+justifier\s+sa\s+pr[eé]diction|"
    r"start\s+with\s+the\s+first\s+concept\s+without\s+reciting)",
    re.IGNORECASE,
)
_CHAPTER_EXTRACT_RE = re.compile(r"(?:chapitre|chapter|section)\s*[:\-]\s*(.+)$", re.IGNORECASE)
_MECHANICAL_HEADING_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*\*)?(?:m[eé]canisme|cas\s+concret|exemple\s+concret|question|r[eé]ponse|"
    r"diagramme|sch[eé]ma|illustration|id[eé]e\s+centrale|r[eé]plique\s+du\s+(?:professeur|chapitre)|"
    r"mechanism|concrete\s+(?:case|example)|answer)(?:\*\*)?\s*[:\-—]\s*",
    re.IGNORECASE,
)
_STANDALONE_HEADING_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*\*)?(?:m[eé]canisme|cas\s+concret|exemple\s+concret|question|r[eé]ponse|"
    r"diagramme|sch[eé]ma|illustration|mechanism|concrete\s+(?:case|example)|answer)(?:\*\*)?\s*[:.\-—]*\s*$",
    re.IGNORECASE,
)


def is_student_reasoning_attempt(text: str) -> bool:
    """Detect when a student is proposing an answer/hypothesis (triggers Bridge error-remediation)."""
    return bool(STUDENT_ATTEMPT_PATTERN.search((text or "").strip()))


def classify_learner_input(text: str, state=None):
    """Contextual compatibility wrapper (state-aware; see learner_dialogue)."""
    from .learner_dialogue import classify_learner_input as _classify
    return _classify(text, state)


def classify_learner_intent(text: str, state=None, *, evidence=None, reference=None):
    from .learner_dialogue import classify_learner_intent as _classify
    return _classify(text, state, evidence=evidence, reference=reference)


def evaluate_learner_answer(text: str, state, evidence, *, language: str = "fr"):
    from .learner_dialogue import evaluate_learner_answer as _evaluate
    return _evaluate(text, state, evidence, language=language)


def adaptive_action_guidance(action, state, evaluation=None, language: str = "fr"):
    from .learner_transitions import adaptive_guidance
    return adaptive_guidance(action, state, evaluation, language)


def sanitize_display_question(question: str, fallback: str = "Leçon") -> str:
    """Ensure internal pedagogical instructions never appear as user questions or session titles."""
    text = (question or "").strip()
    if not text:
        return fallback
    if not _INTERNAL_INSTRUCTION_RE.search(text):
        return text
    match = _CHAPTER_EXTRACT_RE.search(text)
    if match:
        cleaned = match.group(1).strip(" .:-—")
        if cleaned and not _INTERNAL_INSTRUCTION_RE.search(cleaned):
            return cleaned[:120]
    return fallback


def clean_pedagogical_output(text: str, *, previous_answer: str = "") -> str:
    """Remove mechanical headings, verbatim repeated paragraphs, and copied prior-turn openings."""
    if not text:
        return ""
    lines = []
    seen_norm: set[str] = set()
    prev_first = ""
    if previous_answer:
        prev_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", previous_answer.strip()) if s.strip()]
        if prev_sents:
            prev_first = re.sub(r"\s+", " ", prev_sents[0].lower()).strip()
    for line in text.splitlines():
        if _STANDALONE_HEADING_RE.match(line):
            continue
        cleaned = _MECHANICAL_HEADING_RE.sub("", line).strip()
        if not cleaned and line.strip():
            continue
        norm = re.sub(r"\s+", " ", cleaned.lower()).strip()
        if len(norm) >= 60 and norm in seen_norm:
            continue
        if len(norm) >= 60:
            seen_norm.add(norm)
        lines.append(cleaned if line.strip() else "")
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if prev_first and len(prev_first) >= 28:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", out) if s.strip()]
        if len(sents) >= 2:
            cur_first = re.sub(r"\s+", " ", sents[0].lower()).strip()
            if cur_first == prev_first:
                out = " ".join(sents[1:]).strip()
    return out


# Ollama Native JSON Schema for Agent 1 (enforces strict enums, rich visual_intent, required fields)
PEDAGOGY_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "notion": {"type": "string"},
        "objective": {"type": "string"},
        "strategy_used": {
            "type": "string",
            "enum": [
                "it_architecture",
                "math_progressive",
                "science_causal",
                "code_trace",
                "general_conceptual",
                "bridge_remediation",
            ],
        },
        "spoken_lesson": {"type": "string"},
        "concrete_example": {"type": "string"},
        "analogy": {"type": "string"},
        "concepts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "role": {"type": "string"}},
                "required": ["name", "role"],
            },
        },
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "from": {"type": "string"},
                    "to": {"type": "string"},
                    "label": {"type": "string"},
                    "direction": {"type": "string", "enum": ["unidirectional", "bidirectional"]},
                },
                "required": ["from", "to", "label", "direction"],
            },
        },
        "visual_intent": {
            "type": "object",
            "properties": {
                "notion": {"type": "string"},
                "objective": {"type": "string"},
                "diagram_type": {
                    "type": "string",
                    "enum": [
                        "architecture",
                        "comparison_grid",
                        "process_flow",
                        "cycle_diagram",
                        "formula_steps",
                        "code_trace",
                        "timeline",
                        "concept_hub",
                    ],
                },
                "title": {"type": "string"},
                "elements": {"type": "array", "items": {"type": "string"}},
                "mechanisms": {"type": "array", "items": {"type": "string"}},
                "values_and_units": {"type": "array", "items": {"type": "string"}},
                "reveal_order": {"type": "array", "items": {"type": "string"}},
                "narration_link": {"type": "string"},
            },
            "required": [
                "notion",
                "objective",
                "diagram_type",
                "title",
                "elements",
                "mechanisms",
                "values_and_units",
                "reveal_order",
                "narration_link",
            ],
        },
        "misconception_diagnosis": {"type": "string"},
        "progressive_hints": {"type": "array", "items": {"type": "string"}},
        "check_question": {"type": "string"},
        "success_criteria": {"type": "string"},
    },
    "required": [
        "notion",
        "objective",
        "strategy_used",
        "spoken_lesson",
        "concrete_example",
        "analogy",
        "concepts",
        "relations",
        "visual_intent",
        "misconception_diagnosis",
        "progressive_hints",
        "check_question",
        "success_criteria",
    ],
}

_STRATEGY_GUIDANCE: dict[str, str] = {
    "it_architecture": (
        "Trace component relationships end-to-end, contrast alternatives in a concrete workplace scenario, "
        "and explain what changes if a policy or component fails."
    ),
    "math_progressive": (
        "Explain the intuitive meaning before the formal rule, walk step-by-step through a concrete numerical calculation, "
        "and connect to its graphical meaning."
    ),
    "science_causal": (
        "Explain cause -> mechanism -> observable consequence step-by-step and anchor it in an everyday physical phenomenon."
    ),
    "code_trace": (
        "Trace execution line-by-line (PRIMM: predict output -> trace variables -> highlight the edge case) without skipping steps."
    ),
    "bridge_remediation": (
        "Validate what the student got right, diagnose the exact conceptual gap in 'misconception_diagnosis', "
        "DO NOT immediately give away the complete solution in 'spoken_lesson' — guide with a warm nudge + trace question, "
        "and put 2 graduated hints in 'progressive_hints'."
    ),
    "general_conceptual": (
        "Present the central idea first, explain why and how with one concrete example and one analogy stating its explicit limit."
    ),
}


def detect_pedagogical_strategy(source_text: str, question: str, *, is_misconception: bool = False) -> str:
    """Automatically select the most suitable domain-adaptive pedagogical strategy (general, non-rigid)."""
    if is_misconception or is_student_reasoning_attempt(question):
        return "bridge_remediation"
    low = f"{source_text or ''} {question or ''}".lower()
    if re.search(r"\b(?:python|javascript|powershell|code|boucle|loop|fonction|function|script|range\(|variable|sql|select\s+|pipeline)\b", low):
        return "code_trace"
    if re.search(r"\b(?:d[eé]riv[eé]e|int[eé]grale|[eé]quation|th[eé]or[eè]me|formule|matrice|vecteur|f\(x\)|polynomial|algebra|pythagor|triangle)\b", low):
        return "math_progressive"
    if re.search(r"\b(?:intune|azure|entra|active directory|gpm|gam|byod|https|dns|tls|firewall|pare-feu|cybers[eé]curit|zero trust|cloud|serveur|r[eé]seau|network|database|base de donn[eé]es|rbac)\b", low):
        return "it_architecture"
    if re.search(r"\b(?:[eé]vaporation|condensation|pr[eé]cipitation|photosynth[eè]se|cellule|atome|mol[eé]cule|mitose|[eé]nergie|gravitation|thermodynamique|chloroplaste)\b", low):
        return "science_causal"
    return "general_conceptual"


def compute_pedagogy_token_budget(source_text: str, question: str, *, retry: int = 0) -> int:
    """Adaptive token budget preventing JSON truncation on complex technical courses (min 1400, scales up on retry)."""
    words = len(f"{source_text or ''} {question or ''}".split())
    base = 1400 if words <= 80 else (1550 if words <= 150 else 1700)
    return min(2000, base + max(0, int(retry)) * 250)


def validate_pedagogical_plan(plan: dict, *, truncated: bool = False) -> tuple[bool, list[str]]:
    """Strict completeness validator: NEVER accepts a truncated or incomplete pedagogical JSON as valid."""
    missing: list[str] = []
    if truncated:
        missing.append("truncated_output")
    if not isinstance(plan, dict) or not plan.get("structured"):
        missing.append("invalid_or_unstructured_json")
        return False, missing
    for key in ("notion", "objective", "spoken_lesson", "concrete_example", "analogy", "check_question", "success_criteria"):
        if not str(plan.get(key) or "").strip():
            missing.append(f"missing:{key}")
    vi = plan.get("visual_intent")
    if not isinstance(vi, dict):
        missing.append("missing:visual_intent")
    else:
        for vk in ("notion", "objective", "diagram_type", "title", "elements", "reveal_order", "narration_link"):
            if not vi.get(vk):
                missing.append(f"missing:visual_intent.{vk}")
    return len(missing) == 0, missing


def build_structured_pedagogy_prompt(
    *,
    source_text: str,
    question: str,
    language: str = "fr",
    level: str = "intermediate",
    mode: str = "lesson",
    student_attempt: str = "",
    history: str = "",
) -> str:
    """Winning Prototype D Phase 2 (CLASS + Bridge + LearnLM + Domain Strategy + Rich Visual Intent)."""
    lang = "French" if language != "en" else "English"
    strategy = detect_pedagogical_strategy(
        source_text,
        student_attempt or question,
        is_misconception=(mode == "misconception"),
    )
    guidance = _STRATEGY_GUIDANCE[strategy]
    return (
        f"You are Professoria's Pedagogical Planner & Natural Human Teacher. Language: {lang}. Level: {level}. Strategy: {strategy}.\n"
        f"Pedagogical rule: {guidance}\n"
        + _student_note_line(lang)
        + "Strict rules:\n"
        "- In 'spoken_lesson': speak naturally as a warm human teacher (110-190 words), NO headings ('Mécanisme:', 'Cas concret:', 'Question:'), "
        "NO bullet lists, NO syllabus recital, end with 1 transfer question.\n"
        "- NEVER copy or repeat the opening sentence or analogy from a previous turn in Recent conversation; answer the new request or interruption freshly, then offer to resume.\n"
        "- Populate 'concepts' (2-4 items), directional 'relations' (2-3 links), rich 'visual_intent' (notion, objective, diagram_type, title, elements, mechanisms, values_and_units, reveal_order, narration_link), "
        "and 'progressive_hints' (2 graduated hints) concisely so the JSON completes cleanly.\n"
        "- Ground 100% of facts in the source. Never invent numbers.\n"
        f"{('Recent conversation:' + chr(10) + history + chr(10)) if history else ''}"
        f"Source: {source_text}\n"
        f"Student request: {sanitize_display_question(question)}\n"
        f"{('Student attempt: ' + student_attempt + chr(10)) if student_attempt else ''}"
    )


def parse_pedagogical_output(raw: str, fallback_topic: str = "", *, truncated: bool = False) -> dict:
    """Parse structured Prototype D JSON safely, preserving exact completeness status (never masks truncation)."""
    import json as _json
    parsed = None
    text = (raw or "").strip()
    if text and not truncated:
        try:
            obj = _json.loads(text)
            if isinstance(obj, dict):
                parsed = obj
        except Exception:
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m:
                try:
                    obj = _json.loads(m.group(0))
                    if isinstance(obj, dict):
                        parsed = obj
                except Exception:
                    parsed = None
    if parsed is None:
        spoken = clean_pedagogical_output(text)
        result = {
            "structured": False,
            "complete": False,
            "truncated": truncated,
            "notion": fallback_topic or "",
            "objective": "",
            "strategy_used": "",
            "spoken_lesson": spoken,
            "concrete_example": "",
            "analogy": "",
            "concepts": [],
            "relations": [],
            "visual_intent": {},
            "misconception_diagnosis": "",
            "progressive_hints": [],
            "check_question": "",
            "success_criteria": "",
        }
        return result
    spoken = clean_pedagogical_output(str(parsed.get("spoken_lesson") or parsed.get("explanation") or ""))
    result = {
        "structured": True,
        "truncated": truncated,
        "notion": str(parsed.get("notion") or fallback_topic or "").strip(),
        "objective": str(parsed.get("objective") or "").strip(),
        "strategy_used": str(parsed.get("strategy_used") or "").strip(),
        "spoken_lesson": spoken,
        "concrete_example": str(parsed.get("concrete_example") or "").strip(),
        "analogy": str(parsed.get("analogy") or "").strip(),
        "concepts": parsed.get("concepts") if isinstance(parsed.get("concepts"), list) else [],
        "relations": parsed.get("relations") if isinstance(parsed.get("relations"), list) else [],
        "visual_intent": parsed.get("visual_intent") if isinstance(parsed.get("visual_intent"), dict) else {},
        "misconception_diagnosis": str(parsed.get("misconception_diagnosis") or "").strip(),
        "progressive_hints": parsed.get("progressive_hints") if isinstance(parsed.get("progressive_hints"), list) else [],
        "check_question": str(parsed.get("check_question") or "").strip(),
        "success_criteria": str(parsed.get("success_criteria") or "").strip(),
    }
    ok, missing = validate_pedagogical_plan(result, truncated=truncated)
    result["complete"] = ok
    result["missing_fields"] = missing
    return result


def generate_pedagogical_plan_with_recovery(
    call_fn,
    *,
    source_text: str,
    question: str,
    language: str = "fr",
    level: str = "intermediate",
    mode: str = "lesson",
    student_attempt: str = "",
    history: str = "",
    previous_answer: str = "",
    max_retries: int = 1,
) -> dict:
    """Run Agent 1 structured generation with strict validation and controlled recovery retry on truncation.

    `call_fn(prompt, schema, num_predict)` must return `(raw_text, truncated_bool)`.
    Never accepts an incomplete or truncated JSON as complete.
    """
    prompt = build_structured_pedagogy_prompt(
        source_text=source_text,
        question=question,
        language=language,
        level=level,
        mode=mode,
        student_attempt=student_attempt,
        history=history,
    )
    attempts = 0
    truncations = 0
    last_plan: dict = {}
    for retry in range(max_retries + 1):
        attempts += 1
        budget = compute_pedagogy_token_budget(source_text, question, retry=retry)
        raw, truncated = call_fn(prompt, PEDAGOGY_JSON_SCHEMA, budget)
        if truncated:
            truncations += 1
        plan = parse_pedagogical_output(raw, fallback_topic=sanitize_display_question(question), truncated=truncated)
        if previous_answer and plan.get("spoken_lesson"):
            plan["spoken_lesson"] = clean_pedagogical_output(plan["spoken_lesson"], previous_answer=previous_answer)
        plan["attempts"] = attempts
        plan["truncations"] = truncations
        plan["recovered"] = bool(plan.get("complete") and retry > 0)
        plan["token_budget_used"] = budget
        last_plan = plan
        if plan.get("complete"):
            return plan
    return last_plan
