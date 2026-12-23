"""Contextual learner intent, answer evaluation and adaptive state machine (Round 4).

The LLM produces natural pedagogical prose; this module owns pedagogical
decisions (intent, evaluation, state transitions, hint level, progression).
"""
from __future__ import annotations

import hashlib
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache

from . import documentary_conditions as doc_conditions
from .learner_state import AnswerEvaluation, LearnerIntent, LearnerState, update_checkpoint

_YES = frozenset({"oui", "yes", "vrai", "true", "exact", "exactly", "correct", "d'accord", "daccord", "ok"})
_NO = frozenset({"non", "no", "faux", "false", "incorrect", "pas du tout", "not at all", "jamais", "never"})
_INTERRUPTION_RE = re.compile(
    r"^\s*(?:stop|arr[êe]te(?:-toi)?|pause|attends|attendez|silence|chut|hold on|wait|one second|"
    r"une seconde|un instant|tais-toi|stoppe|je t['’]arr[êe]te|interruption)\b[\s.!?]*$", re.I)
_REPEAT_RE = re.compile(
    r"(?:r[ée]p[èe]te|repeter|r[ée]p[ée]ter|repeat|say\s+(?:that\s+)?again|encore\s+une\s+fois|"
    r"^\W*pardon\W*$|^\W*comment\W*$|peux[- ]tu\s+r[ée]p[ée]ter|tu\s+peux\s+r[ée]p[ée]ter|"
    r"r[ée]p[ée]tez|je\s+n['’]ai\s+pas\s+entendu|i\s+didn['’]t\s+hear|come\s+again|"
    r"can\s+you\s+repeat|could\s+you\s+repeat|what\s+did\s+you\s+say)", re.I)
_UNCERTAINTY_RE = re.compile(
    r"(?:je\s+ne\s+sais\s+pas|je\s+sais\s+pas|j['’]en\s+sais\s+rien|aucune\s+id[ée]e|"
    r"je\s+ne\s+comprends\s+pas|je\s+comprends\s+pas|je\s+suis\s+perdu|je\s+suis\s+bloqu[ée]|"
    r"je\s+bloque|pas\s+s[ûu]r|je\s+ne\s+suis\s+pas\s+s[ûu]r|incertain|peut-[êe]tre|peut\s+etre|"
    r"i\s+don['’]t\s+know|i\s+dont\s+know|no\s+idea|i\s+don['’]t\s+understand|"
    r"i\s+do\s+not\s+understand|i['’]m\s+lost|i\s+am\s+lost|not\s+sure|i['’]m\s+not\s+sure|"
    r"help\s+me|aide[- ]moi|je\s+n['’]y\s+comprends\s+rien|je\s+rame|maybe|"
    r"je\s+n['’]ai\s+(?:toujours\s+)?pas\s+(?:bien\s+)?compris|j['’]ai\s+pas\s+compris|"
    r"i\s+(?:still\s+)?(?:did\s+not|didn['’]t)\s+understand)", re.I)
# Round 10 forensic (D07): Whisper rarely punctuates; a spoken question often has no "?"
# and starts with "Oui, j'aimerais savoir pourquoi…". These cues mark a question anywhere.
_CAUSAL_CONNECTOR_RE = re.compile(r"\b(?:c['’]est|voil[àa]|that['’]s|this\s+is)\s+(?:pourquoi|why)\b", re.I)
_QUESTION_CUE_RE = re.compile(
    r"\b(?:pourquoi|combien|qu['’]est[- ]ce\s+que|qu['’]est[- ]ce\s+qui|est[- ]ce\s+que|c['’]est\s+quoi|"
    r"j['’]aimerais\s+savoir|je\s+voudrais\s+savoir|je\s+veux\s+savoir|j['’]aimerais\s+comprendre|"
    r"je\s+voudrais\s+comprendre|dis[- ]moi|parle[- ]moi|parlez[- ]moi|explique[- ]moi|expliquez[- ]moi|"
    r"donne[- ]moi|donnez[- ]moi|montre[- ]moi|montrez[- ]moi|un\s+(?:autre\s+)?exemple|"
    r"give\s+me|show\s+me|an(?:other)?\s+example|"
    r"why|how\s+many|how\s+much|what\s+is|i\s+would\s+like\s+to\s+know|i\s+want\s+to\s+know|"
    r"tell\s+me|explain\s+to\s+me)\b", re.I)
_CLARIFICATION_RE = re.compile(
    r"^\s*(?:pourquoi|comment|peux[- ]tu\s+(?:expliquer|pr[ée]ciser|clarifier|dire)|peux[- ]tu|"
    r"pourrais[- ]tu|explique(?:-moi)?|c['’]est\s+quoi|qu['’]est[- ]ce\s+que|"
    r"que\s+veux[- ]tu\s+dire|qu['’]entends[- ]tu|pr[ée]cise|clarifie|why|how|"
    r"can\s+you\s+explain|could\s+you\s+explain|what\s+do\s+you\s+mean| what\s+does\s+.+?\s+mean|"
    r"explain|clarify)\b", re.I)
_RESUME_RE = re.compile(
    r"^\s*(?:continue|continuer|poursuis|poursuivre|reprends|reprendre|go\s+on|resume|"
    r"on\s+continue|next|suivant|et\s+ensuite|apr[èe]s|where\s+were\s+we|o[ùu]\s+en\s+[ée]tions[- ]nous|"
    r"on\s+[ée]tait\s+o[ùu]|reprends?\s+o[ùu]\s+on\s+[ée]tait)\b[\s.!?,]*$", re.I)
_ACK_RE = re.compile(
    r"^\s*(?:ok|okay|d['’]accord|daccord|merci|compris|j['’]ai\s+compris|jai\s+compris|"
    r"oui\s+j['’]ai\s+compris|oui\s+jai\s+compris|super|tr[èe]s\s+bien|parfait|bien|"
    r"got\s+it|i\s+understand|i\s+got\s+it|thanks|thank\s+you|alright|fine|"
    # Owner (23 Dec 06:18 UTC): "Merci beaucoup" got "Peux-tu reformuler ?".
    r"merci\s+(?:beaucoup|bien|professeur|prof|madame|monsieur|pour\s+(?:tout|l['’]explication|ton\s+aide|votre\s+aide))|"
    r"ah\s+d['’]accord|ok\s+merci|d['’]accord\s+merci|je\s+vois|c['’]est\s+clair|g[ée]nial|cool|excellent|"
    r"thanks\s+a\s+lot|thank\s+you\s+(?:very\s+much|so\s+much|teacher|professor)|i\s+see|great|awesome)"
    r"(?:[\s,]+(?:merci|thanks|professeur|prof|teacher))?\.?[\s!]*$", re.I)
# Owner (23 Dec 06:18 UTC): "si l'élève a mal répondu, il peut corriger l'élève en lui donnant
# la réponse." The learner asks for the answer of a question already asked.
_ANSWER_REQUEST_RE = re.compile(
    r"(?:(?:la|ta|quelle\s+est\s+la|c['’][ée]tait\s+quoi\s+la|donne[- ]moi\s+la|dis[- ]moi\s+la|"
    r"c['’]est\s+quoi\s+la)\s+(?:bonne\s+)?r[ée]ponse|bonne\s+r[ée]ponse|"
    r"j['’]ai\s+(?:mal\s+r[ée]pondu|faux|eu\s+faux|rat[ée])|je\s+me\s+suis\s+tromp[ée]e?|"
    r"o[ùu]\s+(?:est[- ]ce\s+que\s+)?j['’]ai\s+(?:mal\s+r[ée]pondu|fait\s+(?:une\s+)?(?:faute|erreur)|eu\s+faux)|"
    r"pourquoi\s+(?:ma\s+r[ée]ponse\s+est|j['’]ai)\s+faux|"
    r"(?:the|correct|right)\s+answer|what\s+(?:is|was)\s+the\s+answer|i\s+(?:got\s+it|was)\s+wrong|"
    r"i\s+answered\s+(?:it\s+)?wrong|where\s+did\s+i\s+go\s+wrong|why\s+(?:is|was)\s+my\s+answer\s+wrong)", re.I)


def asks_for_answer(text: str) -> bool:
    return bool(_ANSWER_REQUEST_RE.search(str(text or "")))
_OFFTOPIC_TERMS = (
    "météo", "meteo", "weather", "football", "soccer", "basketball", "hockey", "recette", "cuisine",
    "film", "cinéma", "cinema", "musique", "chanson", "blague", "joke", "horoscope", "voyage",
    "vacances", "président", "president", "élection", "election", "politique", "sport", "match",
)
_GENERIC_CONCEPTS = frozenset({
    "chose", "truc", "cours", "notion", "concept", "explication", "question", "reponse", "answer",
    "difference", "expliquer", "explique", "dire", "pense", "crois", "think", "say", "mean",
    "utiliser", "utilise", "faire", "fait", "peut", "doit", "mode", "niveau", "exemple",
    "quelle", "quel", "quels", "quelles", "quoi", "qui", "comment", "pourquoi", "combien",
    "quand", "ou", "est", "sont", "etre", "demain", "tomorrow", "what", "which", "how", "why",
})
_ENTITY_CONCEPTS = frozenset({
    "gam", "gpm", "byod", "intune", "entra", "azure", "rbac", "bitlocker", "wifi",
    "configprofile", "compliance", "compliant", "noncompliant", "notevaluated",
    "workdata", "personaldata", "selectivewipe", "approvedapp", "strongauth", "dataprotection",
})
_ACRONYMS = frozenset({"gam", "gpm", "mam", "mdm", "byod", "rbac", "mfa", "intune", "entra", "wifi"})
_STRONG_NEG_CONCEPTS = frozenset({
    "control", "protection", "enrollment", "wipe", "manage", "assignment", "access", "block",
    "compliance", "approvedapp", "strongauth", "dataprotection", "selectivewipe", "apply",
})
_NEGATION_TOKENS = frozenset({"non", "pas", "plus", "jamais", "aucun", "aucune", "sans", "never", "not", "no"})
_SUBJECT_ENTITIES = frozenset({"gam", "gpm", "byod", "intune", "entra", "azure", "rbac", "bitlocker", "wifi"})

_SYNONYMS = {
    "gestion des appareils mobiles": "gpm", "mobile device management": "gpm",
    "gestion des applications mobiles": "gam", "mobile application management": "gam",
    "applications mobiles": "gam", "mobile applications": "gam",
    "appareils mobiles": "device", "appareil personnel": "byod",
    "appareils personnels": "byod", "personal device": "byod", "personal devices": "byod",
    "bring your own device": "byod", "intune": "intune", "entra id": "entra",
    "azure ad": "entra", "rbac": "rbac", "role based access control": "rbac",
    "bitlocker": "bitlocker", "wi fi": "wifi", "gamme": "gam", "gpn": "gpm", "profil de configuration": "configprofile",
    "profils de configuration": "configprofile", "configuration profile": "configprofile",
    "configuration profiles": "configprofile", "conformite": "compliance", "compliance": "compliance",
    "conforme": "compliant", "compliant": "compliant", "non conforme": "noncompliant",
    "noncompliant": "noncompliant", "not compliant": "noncompliant", "non evalue": "notevaluated",
    "not evaluated": "notevaluated", "donnees professionnelles": "workdata",
    "professional data": "workdata", "business data": "workdata", "donnees personnelles": "personaldata",
    "personal data": "personaldata", "effacement selectif": "selectivewipe",
    "effacer selectivement": "selectivewipe", "selective wipe": "selectivewipe",
    "application approuvee": "approvedapp", "approved app": "approvedapp",
    "authentification forte": "strongauth", "strong authentication": "strongauth",
    "isolation": "dataprotection", "protege": "protection", "proteger": "protection",
    "protect": "protection", "protects": "protection", "protecting": "protection",
    "securise": "protection", "securiser": "protection", "securisee": "protection",
    "securisees": "protection", "securisent": "protection", "donnees d entreprise": "workdata",
    "company data": "workdata", "sensitive data": "workdata",
    "protegent": "protection", "protegeait": "protection", "protegee": "protection",
    "controle": "control", "controler": "control", "control": "control",
    "detruit": "destroy", "detruisent": "destroy", "destruction": "destroy",
    "destroy": "destroy", "destroys": "destroy", "destroyed": "destroy",
    "supprime": "destroy", "suppriment": "destroy", "delete": "destroy", "deletes": "destroy",
    "applique": "apply", "appliquent": "apply", "applies": "apply", "apply": "apply",
    "configure": "apply", "configurer": "apply", "configurent": "apply",
    "fonctionne": "operate", "fonctionnent": "operate", "fonctionner": "operate",
    "works": "operate", "work": "operate", "operates": "operate",
    "application": "application", "applications": "application", "app": "application",
    "apps": "application", "corporate data": "workdata", "company data": "workdata",
    "appareil entier": "fulldevice", "entier": "fulldevice", "inscrit": "enrollment",
    "inscrire": "enrollment", "inscription": "enrollment", "enrolled": "enrollment",
    "enrollment": "enrollment", "sans inscription": "enrollment", "sans etre inscrit": "enrollment",
    "effacer": "wipe", "effacement": "wipe", "gerer": "manage", "gere": "manage",
    "manage": "manage", "manages": "manage", "managing": "manage", "managed": "manage",
    "mdm": "gpm", "mam": "gam",
    "affectation": "assignment", "affecter": "assignment",
    "assignment": "assignment", "groupe": "group", "groupes": "group", "group": "group",
    "groups": "group", "identite": "identity", "identites": "identity", "identity": "identity",
    "jointure": "join", "hybride": "hybrid", "exigence": "requirement", "requirement": "requirement",
    "etat": "state", "statut": "state", "state": "state", "action": "action",
    "delai": "delay", "duree": "duration", "jours": "day", "jour": "day", "days": "day",
    "heures": "hour", "hours": "hour", "minutes": "minute", "pourcentage": "pct",
}


@lru_cache(maxsize=512)
def _normalized(text) -> str:
    return doc_conditions.normalize_text(text)


def _replace_synonyms(normalized: str) -> str:
    value = normalized
    for phrase, token in sorted(_SYNONYMS.items(), key=lambda item: len(item[0]), reverse=True):
        value = re.sub(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", token, value)
    return value


def _fuzzy_map_tokens(normalized: str) -> str:
    single = {key: value for key, value in _SYNONYMS.items()
              if " " not in key and len(key) >= 4 and key != value}
    mapped = []
    for token in normalized.split():
        if token in _SYNONYMS or token in set(_SYNONYMS.values()):
            mapped.append(token)
            continue
        best_key, best_ratio = "", 0.0
        if len(token) >= 5:
            for key in single:
                if abs(len(key) - len(token)) > 2:
                    continue
                ratio = SequenceMatcher(None, token, key).ratio()
                if ratio > best_ratio:
                    best_key, best_ratio = key, ratio
        if best_ratio >= 0.84:
            mapped.append(single[best_key])
        else:
            mapped.append(token)
    return " ".join(mapped)


@lru_cache(maxsize=512)
def _concepts(text) -> frozenset[str]:
    normalized = _fuzzy_map_tokens(_replace_synonyms(_normalized(text)))
    masked = re.sub(r"\b(?:applications?|apps?)\b", "appli", normalized)
    result = set(doc_conditions._concepts(masked))
    for token in re.findall(r"[a-z][a-z0-9_]+", normalized):
        if token in set(_SYNONYMS.values()):
            result.add(token)
    if re.search(r"\b(?:application|applications|app|apps|appli)\b", normalized):
        result.add("application")
    return frozenset(concept for concept in result
                     if concept not in _GENERIC_CONCEPTS and concept != "appli" and len(concept) > 1)


def _raw_tokens(text) -> list[str]:
    return re.findall(r"[a-z0-9]+", _normalized(text))


def _token_similar(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) >= 4 and len(b) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.84:
        return True
    if a in _ACRONYMS and b in _ACRONYMS:
        return False
    if a in _ACRONYMS and b in _ACRONYMS:
        return False
    if len(a) >= 3 and len(b) >= 3 and (a in _ACRONYMS or b in _ACRONYMS):
        if abs(len(a) - len(b)) <= 1:
            edits = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
            return edits <= 1
    return False


def _has_topic_overlap(text, reference_texts) -> bool:
    concepts = _concepts(text)
    ref_concepts = set()
    for item in reference_texts:
        if isinstance(item, dict):
            ref_concepts |= _concepts(item.get("text") or item.get("pending_question") or "")
        else:
            ref_concepts |= _concepts(item)
    if concepts & ref_concepts:
        return True
    tokens = _raw_tokens(text)
    ref_tokens = {token for item in reference_texts
                  for token in _raw_tokens(item.get("text") if isinstance(item, dict) else item)}
    return any(_token_similar(token, ref) for token in tokens if len(token) >= 3
               for ref in ref_tokens if len(ref) >= 3)


def is_yes_no_question(question: str | None) -> bool:
    text = _normalized(question or "")
    if not text:
        return False
    if re.match(r"^(?:quelle|quel|quelles|quels|comment|pourquoi|combien|what|which|how|why|who|where|when|explain|explique|decris|describe|donne|give)\b", text):
        return False
    if text.startswith(("est ce que", "est ce qu", "is ", "are ", "does ", "do ", "can ",
                        "should ", "true or false", "vrai ou faux", "oui ou non")):
        return True
    if re.search(r"\b\w+\s+t\s+(?:elle|il|on)\b", text):
        return True
    return False


def is_numeric_question(question: str | None) -> bool:
    text = _normalized(question or "")
    return bool(re.search(
        r"\b(?:combien|quelle duree|quelle periode|quel delai|how many|how much|how long|"
        r"what (?:is|are) the (?:maximum|minimum|number|duration|period|limit))\b", text))


def _expected_yesno(state: LearnerState) -> str | None:
    joined = " | ".join(state.expected_answer_criteria or []).casefold()
    if state.expected_answer and state.expected_answer.casefold() in _YES | _NO:
        return "yes" if state.expected_answer.casefold() in _YES else "no"
    if "__yes__" in joined:
        return "yes"
    if "__no__" in joined:
        return "no"
    return None

_BOARD_WRAPPER_RE = re.compile(
    r"\s*(?:\n\s*\n(?:Enseigne en t[’']appuyant sur le tableau\.|Teach using the board\.)|"
    # Round 10 (owner video test 2, 2026-12-21): the board's "ask" button appends this
    # instruction; it was read as the learner's answer after their question.
    r"\s(?:R[ée]ponds directement en deux ou trois phrases\.|Answer directly in two or three sentences\.)).*$", re.S)


def strip_board_wrapper(text: str) -> str:
    """Remove the UI board-writing instruction appended to learner messages."""
    return _BOARD_WRAPPER_RE.sub("", str(text or "")).strip()


def _reference_texts(state: LearnerState | None, evidence=None, reference=None) -> list[str]:
    refs: list[str] = []
    if reference:
        refs.extend([str(item.get("text") if isinstance(item, dict) else item) for item in reference])
    if state is not None:
        refs.extend([state.pending_question or "", state.expected_answer or ""])
        refs.extend(state.expected_answer_criteria or [])
    for item in evidence or []:
        if isinstance(item, dict):
            refs.append(str(item.get("text") or ""))
        else:
            refs.append(str(item))
    return [text for text in refs if str(text).strip()]


_CLARIFY_PENDING_RE = re.compile(
    r"(?:que\s+veux[- ]tu\s+dire|que\s+voulez[- ]vous\s+dire|qu['’]entends[- ]tu|qu['’]entendez[- ]vous|"
    r"(?:ta|votre)\s+question|reformule|pr[ée]cise[rz]?|je\s+ne\s+comprends\s+pas\s+la\s+question|"
    r"what\s+do\s+you\s+mean|your\s+question|rephrase)", re.I)


_DEFINITION_QUESTION_RE = re.compile(
    r"(?:c['’]est\s+quoi|qu['’]est[- ]ce\s+que\s+(?:c['’]est|l[ae]s?|l['’]|un|une)|d[ée]fini(?:s|ssez|r)[- ]?(?:moi)?|"
    r"que\s+(?:signifie|veut\s+dire)|what\s+is|what\s+are|define|what\s+does\s+\S+\s+mean)", re.I)


def definition_subject(text: str) -> str:
    """The term a definition question asks about ("c'est quoi la GPM ?" -> "GPM")."""
    raw = strip_board_wrapper(text)
    if not _DEFINITION_QUESTION_RE.search(raw):
        return ""
    acronyms = re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", raw)
    if acronyms:
        return acronyms[-1]
    match = re.search(r"(?:c['’]est\s+quoi|qu['’]est[- ]ce\s+que|d[ée]fini\w*(?:[- ]moi)?|signifie|veut\s+dire|what\s+is|define)"
                      r"\s+(?:(?:le|la|les|l['’]|un|une|the|a|an)\s*)?([^?.!,]{3,60})", raw, re.I)
    return match.group(1).strip() if match else ""


def _about_pending_question(raw: str, pending: str | None) -> bool:
    """True when the learner asks about the teacher's pending question, not a question of their own."""
    if _CLARIFY_PENDING_RE.search(raw) and not re.search(r"\bma\s+question\b|\bmy\s+question\b", raw, re.I):
        return True
    asked = _concepts(raw)
    pending_concepts = _concepts(pending or "")
    if not asked:
        return True
    return len(asked & pending_concepts) / len(asked) >= 0.6


def _answer_after_echoed_question(raw: str, pending: str | None) -> str:
    """The statement that follows the learner's own restatement of the pending question."""
    if not pending or "?" not in raw:
        return ""
    head, _, tail = raw.rpartition("?")
    tail = tail.strip(" .!")
    if len([word for word in tail.split() if len(word) > 1]) < 3:
        return ""
    last_question = re.split(r"(?<=[.!?])\s+", head.strip())[-1]
    shared = _concepts(last_question) & _concepts(pending)
    words = {w for w in re.findall(r"\w{5,}", _normalized(last_question))}
    pending_words = {w[:5] for w in re.findall(r"\w{5,}", _normalized(pending))}
    if shared or {w[:5] for w in words} & pending_words:
        return tail
    return ""


_GREETING_ONLY_RE = re.compile(
    r"^\W*(?:(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good\s+(?:morning|afternoon|evening))"
    r"(?:\s+(?:professeur|professeure|prof|madame|monsieur|teacher|à\s+toi|à\s+vous|tout\s+le\s+monde))?"
    r"(?:\W+(?:comment\s+(?:ça|ca)\s+va|ça\s+va|ca\s+va|how\s+are\s+you))?)\W*$", re.I)


def is_greeting(text: str) -> bool:
    """Owner video 11: "Bonjour professeur" alone is a greeting, never an answer nor a request."""
    return bool(_GREETING_ONLY_RE.match(str(text or "").strip()))


def greeting_reply(state: LearnerState | None, language: str = "fr") -> str:
    pending = (state.pending_question or "") if state is not None else ""
    if language == "en":
        return ("Hello! I'm here. Ask me a question about the course, or say \"continue\" to resume the lesson."
                + (f" My question is still waiting for you: {pending}" if pending else ""))
    return ("Bonjour ! Je suis là. Pose-moi une question sur le cours, ou dis « continue » pour reprendre la leçon."
            + (f" Ma question t'attend toujours : {pending}" if pending else ""))


def classify_learner_intent(text: str, state: LearnerState | None = None, *,
                            evidence=None, reference=None) -> LearnerIntent:
    """Interpret the learner utterance in the context of the pending question/stage."""
    raw = str(text or "").strip()
    normalized = _normalized(raw)
    if not normalized:
        return LearnerIntent.AMBIGUOUS
    if _INTERRUPTION_RE.match(raw):
        return LearnerIntent.INTERRUPTION
    if _REPEAT_RE.search(raw) and (len(raw.split()) <= 12 or "?" in raw):
        return LearnerIntent.REPEAT_REQUEST
    if _UNCERTAINTY_RE.search(raw):
        return LearnerIntent.UNCERTAINTY
    if _RESUME_RE.match(raw):
        return LearnerIntent.RESUME_REQUEST
    pending = state.pending_question if state is not None else None
    refs = _reference_texts(state, evidence=evidence, reference=reference)
    simple_tokens = [token for token in _raw_tokens(raw) if len(token) > 1]
    simple_yesno = normalized.strip(" .!") in _YES | _NO | {"d'accord", "daccord"}
    is_question = (raw.rstrip().endswith("?") or raw.casefold().startswith(("pourquoi", "comment", "why", "how"))
                   or bool(_QUESTION_CUE_RE.search(_CAUSAL_CONNECTOR_RE.sub(" ", raw))))
    explicit_offtopic = any(_normalized(term) in normalized for term in _OFFTOPIC_TERMS)
    topic_overlap = _has_topic_overlap(raw, refs) if refs else True
    raw_concepts = _concepts(raw)
    concept_overlap = any(raw_concepts & _concepts(item) for item in refs) if refs else True

    if pending:
        expected_yesno = _expected_yesno(state) if state is not None else None
        if simple_yesno:
            # "oui"/"non" only answers when the pending question is a yes/no question.
            return LearnerIntent.ANSWER_ATTEMPT if expected_yesno else LearnerIntent.AMBIGUOUS
        if _ACK_RE.match(raw):
            return LearnerIntent.ACKNOWLEDGEMENT
        if explicit_offtopic and not concept_overlap:
            return LearnerIntent.OFF_TOPIC
        # Round 10 (owner video test 2026-12-21): the learner restates the teacher's question
        # and then answers it ("Comment vais-je procéder ? En utilisant le mode GPM.").
        tail = "" if _DEFINITION_QUESTION_RE.search(raw) else _answer_after_echoed_question(raw, pending)
        if tail:
            return LearnerIntent.ANSWER_ATTEMPT
        if _DEFINITION_QUESTION_RE.search(raw) and not _CLARIFY_PENDING_RE.search(raw):
            return LearnerIntent.QUESTION  # "c'est quoi la GPM ?" asks for a definition
        if _CLARIFICATION_RE.match(raw) and _about_pending_question(raw, pending):
            return LearnerIntent.CLARIFICATION_REQUEST
        if is_question or _CLARIFICATION_RE.match(raw):
            # A question of the learner's own ("Entra ID joue-t-il le rôle d'Active
            # Directory ?") is answered, even with a term the chapter does not use; only a
            # question about the pending question itself is a clarification request.
            if _about_pending_question(raw, pending):
                return LearnerIntent.CLARIFICATION_REQUEST
            return LearnerIntent.QUESTION
        if len(simple_tokens) == 0 or normalized in {"euh", "hmm", "bof", "ben", "heu", "hum"}:
            return LearnerIntent.AMBIGUOUS
        if normalized in {"pas vraiment", "not really", "je ne crois pas", "i guess", "peut etre que non"}:
            return LearnerIntent.AMBIGUOUS
        if expected_yesno and not topic_overlap and len(simple_tokens) <= 1:
            return LearnerIntent.AMBIGUOUS
        # A short topic sentence or well-formed content response is an answer attempt.
        if not topic_overlap and len(simple_tokens) > 10:
            return LearnerIntent.AMBIGUOUS
        return LearnerIntent.ANSWER_ATTEMPT

    if _ACK_RE.match(raw):
        return LearnerIntent.ACKNOWLEDGEMENT
    if explicit_offtopic and not concept_overlap:
        return LearnerIntent.OFF_TOPIC
    if _CLARIFICATION_RE.match(raw) or is_question:
        if refs and not topic_overlap and not _CLARIFICATION_RE.match(raw):
            return LearnerIntent.OFF_TOPIC
        return LearnerIntent.QUESTION
    if not topic_overlap and len(simple_tokens) > 8:
        return LearnerIntent.AMBIGUOUS
    # Owner video 7: "la stratégie se crée dans Intune ou dans Entra ID." (spoken, so no
    # "?") got "Peux-tu reformuler ?" twice. With nothing pending, an on-topic sentence
    # (an "A ou B" alternative above all) is the learner's question, not noise.
    if topic_overlap and concept_overlap and len(simple_tokens) >= 3:
        return LearnerIntent.QUESTION
    return LearnerIntent.AMBIGUOUS


def classify_learner_input(text: str, state: LearnerState | None = None, *,
                           evidence=None, reference=None) -> str:
    """Compatibility helper (Qwen proposal): returns a contextual category label."""
    intent = classify_learner_intent(text, state, evidence=evidence, reference=reference)
    if intent == LearnerIntent.ANSWER_ATTEMPT and state is not None:
        normalized = _normalized(text)
        expected_yesno = _expected_yesno(state)
        if normalized.strip(" .!") in _YES | _NO:
            return "answer_yesno"
        if re.fullmatch(r"[\d.,]+\s*(?:%|go|gb|mo|mb|jours?|days?|heures?|hours?|minutes?)?", normalized):
            return "answer_numeric"
        if expected_yesno:
            return "answer_yesno"
        return "answer_direct"
    return {
        LearnerIntent.CLARIFICATION_REQUEST: "clarification",
        LearnerIntent.QUESTION: "question",
        LearnerIntent.UNCERTAINTY: "uncertainty",
        LearnerIntent.REPEAT_REQUEST: "repeat_request",
        LearnerIntent.INTERRUPTION: "interruption",
        LearnerIntent.RESUME_REQUEST: "resume_request",
        LearnerIntent.ACKNOWLEDGEMENT: "acknowledgement",
        LearnerIntent.OFF_TOPIC: "off_topic",
        LearnerIntent.AMBIGUOUS: "ambiguous",
    }.get(intent, "other")

_ENTITY_LABELS = {
    "gam": "GAM", "gpm": "GPM", "byod": "BYOD", "intune": "Intune", "entra": "Entra ID",
    "azure": "Azure", "rbac": "RBAC", "bitlocker": "BitLocker", "wifi": "Wi-Fi",
    "configprofile": "profil de configuration", "compliance": "conformité", "compliant": "conforme",
    "noncompliant": "non conforme", "notevaluated": "non évalué", "workdata": "données professionnelles",
    "personaldata": "données personnelles", "selectivewipe": "effacement sélectif",
    "approvedapp": "application approuvée", "strongauth": "authentification forte",
    "dataprotection": "protection des données",
}
_META_CLAUSE_RE = re.compile(
    r"^(?:a la fin de cette unite|a la fin de ce module|vous devriez|de nombreuses organisations|"
    r"par exemple|for example|at the end of this unit|you should|many organizations|"
    r"dans ce module|in this module|scenario|cas d usage|use case|"
    r"le diagramme suivant|le schema suivant|l illustration suivante|the following diagram|"
    r"the following illustration)", re.I)
_ACTION_RE = re.compile(
    r"\b(?:applique|appliquent|concentre|protege|protect|fonctionne|works|permet|controle|"
    r"inscrit|enroll|gere|manage|affecte|assign|utilise|uses|exige|require|stocke|store|"
    r"execute|evalue|evaluat|bloque|block|empeche|prevent|reduit|restreint|inclut|comprend|fournit)\b", re.I)
_NEG_SCOPE_RE = re.compile(
    r"\b(?:au lieu de|instead of|plutot que|rather than|sans|without|ne\b.*?\bpas|n est pas|"
    r"ne sont pas|not|never|no|non|aucun|aucune|jamais)\b", re.I)
_QUESTION_STOP = frozenset({
    "quel", "quelle", "quels", "quelles", "que", "qui", "quoi", "comment", "pourquoi", "combien",
    "est", "ce", "cette", "ces", "qu", "un", "une", "des", "de", "du", "la", "le", "les", "au",
    "aux", "dans", "pour", "par", "sur", "avec", "sans", "entre", "what", "which", "who", "how",
    "why", "when", "where", "is", "are", "does", "do", "can", "the", "a", "an", "of", "to",
    "in", "on", "for", "with", "explain", "explique", "decris", "describe", "difference",
})


def _entities_in(text: str) -> list[str]:
    concepts = _concepts(text)
    labels = [_ENTITY_LABELS.get(concept, concept) for concept in sorted(concepts & _SUBJECT_ENTITIES)]
    for token in re.findall(r"\b[A-Z][A-Z0-9]{1,}\b", str(text or "")):
        if token.casefold() in _ACRONYMS:
            label = _ENTITY_LABELS.get(token.casefold(), token)
            if label not in labels:
                labels.append(label)
    return labels


def _evidence_clauses(evidence) -> list[dict]:
    clauses, seen = [], set()
    for item in evidence or []:
        if not isinstance(item, dict):
            continue
        evidence_id = str(item.get("id") or item.get("evidence_id") or "")
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        for position, sentence in enumerate(
                [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]):
            sentence = sentence.lstrip("#-* ").strip()
            if len(sentence.split()) < 3 or sentence.endswith("?"):
                continue
            # Round 10 forensic (A11/PK-40): a chunk that starts mid-word ("’entreprise…",
            # "isation de…") yields a fragment, never an expected-answer criterion.
            if position == 0 and re.match(r"^[a-zà-ÿ’']", sentence):
                continue
            parent_labels = _entities_in(sentence)
            parts = re.split(
                r"\s*[;:]\s*|\s*,\s*(?=(?:sans|sauf|avec|mais|et|ou|pour|selon|dans|except|unless|including|with|without|and|or|but)\b)",
                sentence)
            for part in parts:
                part = part.strip(" .;:—-")
                if len(part.split()) < 3:
                    continue
                if re.match(r"^(?:et|ou|mais|qui|que|dont|lequel|laquelle|which|that|who|and|or|but)\b",
                            _normalized(part)):
                    continue
                labels = _entities_in(part)
                if not labels and parent_labels:
                    part = f"{parent_labels[0]} — {part}"
                    labels = [parent_labels[0]]
                key = (_normalized(part), evidence_id)
                if key in seen:
                    continue
                seen.add(key)
                clauses.append({"text": part, "evidence_id": evidence_id, "entities": labels})
    return clauses


def extract_last_question(answer: str) -> str | None:
    text = str(answer or "").replace("[[EXERCICE]]", " ")
    text = re.sub(r"\*\*|__|`", "", text)
    questions = re.findall(r"(?:^|(?<=[.!?])\s+)([^.!?\n]{4,320}\?)", text)
    if not questions:
        return None
    question = " ".join(questions[-1].split()).strip(" -—")
    question = re.sub(r"^(?:question|réponse|answer|q)\s*[:\-—]\s*", "", question, flags=re.I)
    return question.strip() or None


def _expected_yesno_value(question: str, evidence) -> str:
    q_norm = _normalized(question)
    evidence_text = " ".join(str(item.get("text") or "") for item in evidence or [] if isinstance(item, dict))
    ev_norm = _normalized(evidence_text)
    q_concepts = _concepts(question)
    ev_concepts = _concepts(evidence_text)
    ev_neg = bool(doc_conditions._NEG_RE.search(ev_norm))
    q_neg = bool(doc_conditions._NEG_RE.search(q_norm))
    obligation = bool(re.search(r"\b(?:exige|obligatoire|must|require|requires|doit|necessite|always)\b", q_norm))
    if obligation and ev_neg and (q_concepts & ev_concepts):
        return "__no__"
    if q_neg and ev_neg:
        return "__yes__"
    if q_concepts and ev_concepts and not (q_concepts & ev_concepts):
        return "__no__"
    return "__yes__"

def build_expected_criteria(question: str, evidence, *, language: str = "fr",
                             force_open: bool = False) -> dict:
    """Derive short, evidence-grounded expected criteria for a pending question."""
    question = str(question or "").strip()
    clauses = _evidence_clauses(evidence)
    if not question:
        return {"criteria": [], "evidence_ids": [], "expected_answer": ""}
    if is_yes_no_question(question) and not force_open:
        marker = _expected_yesno_value(question, evidence)
        evidence_ids = [clause["evidence_id"] for clause in clauses if clause.get("evidence_id")][:4]
        return {"criteria": [marker], "evidence_ids": evidence_ids[:4],
                "expected_answer": "oui" if marker == "__yes__" else "non"}
    question_concepts = _concepts(question)
    q_tokens = [token for token in _raw_tokens(question) if len(token) > 2 and token not in _QUESTION_STOP]
    question_entities = question_concepts & _SUBJECT_ENTITIES

    def score(clause):
        c_concepts = _concepts(clause["text"])
        c_tokens = _raw_tokens(clause["text"])
        concept_hits = len(c_concepts & question_concepts)
        token_hits = sum(1 for token in q_tokens if any(_token_similar(token, other) for other in c_tokens))
        entity_hits = len(c_concepts & question_entities)
        return concept_hits * 4 + token_hits * 2 + entity_hits * 3

    question_has_intune = "intune" in question_concepts
    # Owner video 10: "Intune" in the question kept only clauses naming Intune, so the
    # clause that answers it ("les stratégies GAM fonctionnent même sur des appareils non
    # inscrits") was dropped. The subject of the whole course does not narrow anything.
    subject = {entity for entity in question_entities
               if clauses and sum(entity in _concepts(c["text"]) for c in clauses) * 3 >= len(clauses)}
    question_entities = question_entities - subject
    filtered_clauses = []
    for clause in clauses:
        normalized_clause = _normalized(clause["text"])
        if _META_CLAUSE_RE.match(normalized_clause):
            continue
        if "microsoft intune est un service cloud" in normalized_clause and not question_has_intune:
            continue
        if question_entities and not (_concepts(clause["text"]) & question_entities):
            continue
        filtered_clauses.append(clause)
    clauses = filtered_clauses or clauses
    def boosted_score(clause):
        value = score(clause)
        if _ACTION_RE.search(_normalized(clause["text"])):
            value += 3
        return value
    scored = sorted(((boosted_score(clause), index, clause) for index, clause in enumerate(clauses)),
                    key=lambda item: (item[0], -item[1]), reverse=True)
    selected: list[dict] = []
    if is_numeric_question(question):
        numeric_scored = [item for item in scored if doc_conditions._numbers(item[2]["text"])[0]]
        if numeric_scored:
            selected = [numeric_scored[0][2]]
    if not selected and scored and scored[0][0] > 0:
        top_score = scored[0][0]
        for value, _, clause in scored:
            if value < max(1, top_score * 0.45) and selected:
                break
            if clause not in selected:
                selected.append(clause)
            if len(selected) >= 4:
                break
    if not selected and clauses:
        selected = clauses[:2]
    for entity in sorted(question_entities):
        if not any(entity in _concepts(clause["text"]) for clause in selected):
            candidate = next((clause for _, _, clause in scored
                              if entity in _concepts(clause["text"])), None)
            if candidate is not None and candidate not in selected:
                selected.append(candidate)
    if not selected:
        selected = [{"text": question, "evidence_id": "", "entities": []}]
    selected = selected[:5]
    criteria = [clause["text"] for clause in selected]
    evidence_ids = list(dict.fromkeys(clause["evidence_id"] for clause in selected if clause.get("evidence_id")))
    return {"criteria": criteria, "evidence_ids": evidence_ids, "expected_answer": " | ".join(criteria)[:1200]}


def _question_id(session_id: str, question: str) -> str:
    return "q_" + hashlib.sha256(f"{session_id}\x1f{_normalized(question)}".encode("utf-8")).hexdigest()[:16]


_NOT_A_CHECK_QUESTION_RE = re.compile(
    r"reformuler|préciser ta (?:question|réponse)|ce que tu voulais dire|as-tu des questions|"
    r"avez-vous des questions|rephrase|what you meant|any questions", re.I)


def update_pending_from_response(state: LearnerState, answer: str, evidence, *,
                                 preserve_pending: bool = False, language: str = "fr") -> LearnerState:
    """Capture the teacher's pending comprehension question and its expected criteria."""
    if preserve_pending and state.pending_question:
        return update_checkpoint(state)
    question = extract_last_question(answer)
    if question and _NOT_A_CHECK_QUESTION_RE.search(question):
        # Owner video 7: "Peux-tu reformuler ce que tu voulais dire ?" became the pending
        # question, then "Revenons à la question : Peux-tu reformuler…" was said.
        question = ""
    if question:
        built = build_expected_criteria(question, evidence, language=language)
        state.pending_question = question
        state.pending_question_id = _question_id(state.session_id, question)
        state.expected_answer_criteria = built["criteria"]
        state.expected_evidence_ids = built["evidence_ids"]
        state.expected_answer = built["expected_answer"]
        state.question_attempts = 0
        state.hint_level = 0
        state.teaching_stage = "check"
        if not state.current_objective_id:
            state.current_objective_id = state.pending_question_id
    elif not state.pending_question:
        state.teaching_stage = state.teaching_stage or "explain"
    return update_checkpoint(state)

_NUMBER_WORDS = {
    "zero": 0, "un": 1, "une": 1, "one": 1, "deux": 2, "two": 2, "trois": 3, "three": 3,
    "quatre": 4, "four": 4, "cinq": 5, "five": 5, "six": 6, "sept": 7, "seven": 7,
    "huit": 8, "eight": 8, "neuf": 9, "nine": 9, "dix": 10, "ten": 10, "onze": 11,
    "eleven": 11, "douze": 12, "twelve": 12, "quinze": 15, "fifteen": 15, "vingt": 20,
    "twenty": 20, "trente": 30, "thirty": 30, "quarante": 40, "forty": 40, "cinquante": 50,
    "fifty": 50, "soixante": 60, "sixty": 60, "cent": 100, "hundred": 100,
}
_TIME_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _numbers_from_text(text: str) -> set[tuple[str, str]]:
    normalized = _normalized(text)
    for word, value in sorted(_NUMBER_WORDS.items(), key=lambda item: len(item[0]), reverse=True):
        normalized = re.sub(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", str(value), normalized)
    return set(doc_conditions._numbers(normalized)[0])


def _number_match(expected: set, actual: set) -> tuple[bool, bool]:
    """Return (matched, contradicted) with simple time-unit equivalence."""
    if not expected:
        return False, False
    if expected <= actual:
        return True, False
    expected_days = {_TIME_DAYS.get(unit, unit) * float(value) if unit in _TIME_DAYS else None
                     for unit, value in expected}
    if None not in expected_days and expected_days:
        actual_days = {_TIME_DAYS[unit] * float(value) for unit, value in actual if unit in _TIME_DAYS}
        if expected_days <= actual_days:
            return True, False
    conflict = False
    for e_unit, e_value in expected:
        for a_unit, a_value in actual:
            if e_unit == a_unit and e_value != a_value:
                conflict = True
            elif e_unit in _TIME_DAYS and a_unit in _TIME_DAYS:
                if _TIME_DAYS[e_unit] * float(e_value) != _TIME_DAYS[a_unit] * float(a_value):
                    conflict = True
    return False, conflict


def _concept_present(concept: str, answer_concepts: set[str], answer_tokens: list[str], text: str) -> bool:
    if concept in answer_concepts:
        return True
    label = _ENTITY_LABELS.get(concept, concept)
    label_tokens = _raw_tokens(label)
    for label_token in label_tokens:
        if any(_token_similar(label_token, token) for token in answer_tokens):
            return True
    normalized = _normalized(text)
    return len(concept) >= 5 and re.search(r"\b" + re.escape(concept) + r"\b", normalized) is not None


def _answer_segment_for(answer: str, entities: set[str]) -> str:
    if not entities:
        return answer
    segments = [item.strip() for item in re.split(
        r"\s*(?:[.;]|\bet\b|\band\b|\bmais\b|\bbut\b|\btandis que\b|\bwhile\b|\balors que\b)\s*",
        answer) if item.strip()]
    matching = [item for item in segments if _concepts(item) & entities]
    return " ; ".join(matching) if matching else answer


def _primary_subject(criterion: str, entities: set[str] | None = None) -> str | None:
    entities = set(entities if entities is not None else (_concepts(criterion) & _SUBJECT_ENTITIES))
    if not entities:
        return None
    normalized = _normalized(criterion)
    def position(entity):
        tokens = _raw_tokens(_ENTITY_LABELS.get(entity, entity))
        needle = tokens[0] if tokens else entity
        found = normalized.find(needle)
        return found if found >= 0 else 10_000
    return min(sorted(entities), key=position)


# Relational semantics: a criterion is not satisfied by naming its subject and
# object alone. When the criterion asserts a relation, the learner must express
# a compatible relation (paraphrases included) and must not assert a conflicting
# one (e.g. "GAM détruit les données" contradicts "GAM protège les données").
_ACTION_FAMILY = {
    "protection": "protect", "protect": "protect", "isolation": "protect",
    "destroy": "destroy", "delete": "destroy", "destruction": "destroy",
    "control": "manage", "manage": "manage", "apply": "manage", "configure": "manage",
    "operate": "operate",
    "enrollment": "enroll", "enroll": "enroll",
    "wipe": "wipe", "selectivewipe": "wipe",
    "assignment": "assign", "assign": "assign",
    "access": "access", "block": "block", "compliance": "comply",
}
_CONFLICTING_FAMILIES = {frozenset({"protect", "destroy"})}
_MASTERY_CONCEPTS = _SUBJECT_ENTITIES | frozenset({
    "application", "protection", "dataprotection", "workdata", "personaldata",
    "selectivewipe", "enrollment", "compliance", "compliant", "noncompliant",
    "approvedapp", "strongauth", "configprofile", "assignment", "identity",
    "manage", "control", "access", "block", "wipe", "device", "aad", "join",
})


def _action_families(concepts) -> set[str]:
    return {_ACTION_FAMILY[concept] for concept in concepts if concept in _ACTION_FAMILY}


def mastery_concepts(criteria) -> list[str]:
    """Curated, concept-level mastery evidence (never raw keyword tokens)."""
    demonstrated: set[str] = set()
    for criterion in criteria or []:
        demonstrated |= set(_concepts(criterion) & _MASTERY_CONCEPTS)
    return sorted(demonstrated)


def _negated_tail(text: str) -> str:
    raw = str(text or "").strip()
    contrast = re.search(r"\b(?:au lieu de|instead of|plut[oô]t que|rather than)\b", raw, re.I)
    if contrast:
        tail_raw = re.split(r"[,;.]|\b(?:mais|but|tandis que|while)\b",
                            raw[contrast.end():], maxsplit=1, flags=re.I)[0]
        return _normalized(tail_raw).strip()
    normalized = _normalized(text)
    marker = _NEG_SCOPE_RE.search(normalized)
    if not marker:
        return ""
    if marker.group(0) in {"sans", "without"}:
        return normalized[marker.end():].strip()
    return normalized[marker.start():].strip()


def _criterion_verdict(criterion: str, answer: str) -> dict:
    c_concepts = _concepts(criterion)
    all_entities = c_concepts & _SUBJECT_ENTITIES
    primary = _primary_subject(criterion, all_entities)
    c_entities = {primary} if primary else set()
    c_predicates = c_concepts - all_entities
    scoped_answer = _answer_segment_for(answer, c_entities)
    a_concepts = _concepts(scoped_answer)
    a_tokens = _raw_tokens(scoped_answer)
    entity_tokens = {token for entity in c_entities
                     for token in _raw_tokens(_ENTITY_LABELS.get(entity, entity))}
    c_tokens = [token for token in _raw_tokens(criterion)
                if len(token) >= 3 and token not in _QUESTION_STOP and token not in entity_tokens]
    subject_ok = all(_concept_present(entity, a_concepts, a_tokens, scoped_answer) for entity in c_entities)
    subject_present = bool(c_entities) and subject_ok
    c_numbers = _numbers_from_text(criterion)
    matched_concepts = {pred for pred in c_predicates
                        if _concept_present(pred, a_concepts, a_tokens, scoped_answer)}
    raw_overlap = [token for token in c_tokens if any(_token_similar(token, a) for a in a_tokens)]
    relation_mismatch = False
    if c_numbers:
        matched_num, contradicted_num = _number_match(c_numbers, _numbers_from_text(answer))
        predicate_match = matched_num
        contradiction = contradicted_num and not matched_num
    else:
        tail_text = _negated_tail(criterion)
        tail_concepts = _concepts(tail_text) if tail_text else set()
        positive_concepts = c_concepts - tail_concepts
        c_action_fams = _action_families(positive_concepts) or _action_families(c_concepts)
        a_action_fams = _action_families(a_concepts)
        contradiction = False
        predicate_match = False
        if c_action_fams:
            # Relational criterion: require an action compatible with the taught
            # relation and at least one stated object/condition (not just the verb).
            compatible = bool(c_action_fams & a_action_fams)
            conflicting = any(
                fs <= (c_action_fams | a_action_fams) and (c_action_fams & fs)
                and (a_action_fams & fs) and not (c_action_fams & a_action_fams)
                for fs in _CONFLICTING_FAMILIES
            )
            action_surfaces = {tok for tok in c_tokens if _action_families(_concepts(tok))}
            object_raw = [tok for tok in raw_overlap if tok not in action_surfaces]
            object_concepts = c_predicates - set(_ACTION_FAMILY)
            object_match = bool(object_raw) or any(
                _concept_present(pred, a_concepts, a_tokens, scoped_answer)
                for pred in object_concepts)
            if conflicting:
                contradiction = True
                relation_mismatch = True
            elif compatible:
                predicate_match = object_match or not object_concepts
            else:
                predicate_match = False
                relation_mismatch = bool(a_action_fams or matched_concepts or object_raw)
        else:
            predicate_match = bool(matched_concepts) or bool(raw_overlap)
        criterion_norm = _normalized(criterion)
        answer_norm = _normalized(scoped_answer)
        neg_scope = _NEG_SCOPE_RE.search(criterion_norm)
        if predicate_match and neg_scope:
            tail_concepts = _concepts(_negated_tail(criterion))
            answer_concepts_set = a_concepts
            overlap = (tail_concepts - _NEGATION_TOKENS) & (
                answer_concepts_set | matched_concepts)
            substantive = bool(overlap & _STRONG_NEG_CONCEPTS) or len(overlap) >= 2
            if substantive:
                answer_neg = bool(_NEG_SCOPE_RE.search(answer_norm))
                if not answer_neg:
                    contradiction = True
        elif predicate_match and _NEG_SCOPE_RE.search(answer_norm) and matched_concepts:
            contradiction = True
        if not contradiction and neg_scope and not predicate_match:
            # A negated-scope condition (e.g. "works without enrollment") is
            # contradicted when the assertion adds the forbidden tail without
            # negation, even if no positive action verb matched.
            tail_concepts = _concepts(_negated_tail(criterion))
            tail_overlap = (tail_concepts - _NEGATION_TOKENS) & (a_concepts | matched_concepts)
            if tail_overlap and not _NEG_SCOPE_RE.search(answer_norm):
                conflict = bool(tail_overlap & _STRONG_NEG_CONCEPTS) or bool(
                    tail_overlap & _ENTITY_CONCEPTS) or len(tail_overlap) >= 1
                if conflict and (a_action_fams or matched_concepts or raw_overlap):
                    contradiction = True
    if not c_entities:
        subject_ok = True
    matched = bool(subject_ok and predicate_match and not contradiction)
    return {
        "matched": matched, "contradiction": bool(contradiction),
        "relation_mismatch": bool(relation_mismatch), "subject_ok": subject_ok,
        "subject_present": subject_present, "entities": c_entities, "predicates": c_predicates,
        "matched_concepts": matched_concepts, "raw_overlap": raw_overlap,
    }

def evaluate_learner_answer(text: str, state: LearnerState | None, evidence, *,
                            language: str = "fr") -> AnswerEvaluation:
    """Evaluate an answer attempt against the pending question's evidence-grounded criteria."""
    answer = str(text or "").strip()
    if state is None or not state.pending_question:
        return AnswerEvaluation("not_an_answer_attempt",
                                evidence_ids=list(state.expected_evidence_ids) if state else [])
    if not answer or not _raw_tokens(answer):
        return AnswerEvaluation("insufficient_information",
                                missing_criteria=list(state.expected_answer_criteria or []),
                                evidence_ids=list(state.expected_evidence_ids))
    evidence_ids = list(state.expected_evidence_ids or [])
    if not evidence_ids:
        evidence_ids = [str(item.get("id")) for item in evidence or []
                        if isinstance(item, dict) and item.get("id")][:4]
    expected_yn = _expected_yesno(state)
    if expected_yn:
        normalized = _normalized(answer)
        tokens = _raw_tokens(answer)
        positive = any(token in _YES for token in tokens) or bool(
            re.search(r"\b(?:oui|yes|vrai|true|exact|correct)\b", normalized))
        negative = any(token in _NO for token in tokens) or bool(
            re.search(r"\b(?:non|no|faux|false|incorrect)\b", normalized))
        if positive == negative:
            opened = build_expected_criteria(state.pending_question, evidence,
                                             language=language, force_open=True)
            if opened.get("criteria"):
                semantic_state = state.copy()
                semantic_state.expected_answer_criteria = opened["criteria"]
                semantic_state.expected_evidence_ids = opened.get("evidence_ids") or evidence_ids
                semantic_state.expected_answer = ""
                return evaluate_learner_answer(answer, semantic_state, evidence, language=language)
            return AnswerEvaluation("insufficient_information",
                                    missing_criteria=[expected_yn], evidence_ids=evidence_ids, confidence=0.25)
        actual = "yes" if positive else "no"
        if actual == expected_yn:
            return AnswerEvaluation("correct", satisfied_criteria=[expected_yn],
                                    evidence_ids=evidence_ids, confidence=0.95)
        misconception = ("Réponse inversée par rapport au support." if language != "en"
                         else "Answer contradicts the course evidence.")
        return AnswerEvaluation("incorrect", missing_criteria=[expected_yn],
                                misconceptions=[misconception], evidence_ids=evidence_ids, confidence=0.9)

    criteria = list(state.expected_answer_criteria or [])
    if not criteria:
        built = build_expected_criteria(state.pending_question, evidence, language=language)
        criteria = built.get("criteria") or []
        if not evidence_ids:
            evidence_ids = built.get("evidence_ids") or []
    if not criteria:
        return AnswerEvaluation("insufficient_information", evidence_ids=evidence_ids, confidence=0.0)

    verdicts = [(criterion, _criterion_verdict(criterion, answer)) for criterion in criteria]
    normalized_question = _normalized(state.pending_question)
    enumerative = bool(re.search(
        r"\b(?:conditions?|exigences?|etapes?|que faut il|quels sont|quelles sont|lesquelles|"
        r"combien|deux|trois|plusieurs|requirements?|steps?|what are|list)\b", normalized_question))
    groups: list[list[int]] = []
    if enumerative:
        groups = [[index] for index in range(len(criteria))]
    else:
        grouped: dict = {}
        for index, criterion in enumerate(criteria):
            primary = _primary_subject(criterion)
            key = (primary,) if primary else ("clause", index)
            grouped.setdefault(key, []).append(index)
        groups = list(grouped.values())
    group_satisfied = [any(verdicts[index][1]["matched"] for index in indices) for indices in groups]
    satisfied = [criterion for criterion, verdict in verdicts if verdict["matched"]]
    missing = [criterion for criterion, verdict in verdicts if not verdict["matched"]
               and criterion not in satisfied]

    misconceptions: list[str] = []
    for criterion, verdict in verdicts:
        if verdict["contradiction"]:
            message = ("Contradiction avec le support : " if language != "en"
                       else "Contradiction with the course material: ") + criterion[:120]
            if message not in misconceptions:
                misconceptions.append(message)
        elif verdict.get("relation_mismatch"):
            # Only surface relation feedback when the answer is not already a
            # validated multi-criterion success; unmatched parallel criteria
            # (e.g. GAM-without-enrollment when GAM core was demonstrated) are
            # not misconceptions of a correct answer.
            pass
    answer_entities = _concepts(answer) & _SUBJECT_ENTITIES
    for criterion, verdict in verdicts:
        if verdict["matched"] or verdict["subject_ok"]:
            continue
        if verdict["matched_concepts"] or len(verdict["raw_overlap"]) >= 2:
            missing_entities = sorted(verdict["entities"])
            wrong_entities = sorted(answer_entities - verdict["entities"])
            if missing_entities and wrong_entities:
                names = " / ".join(_ENTITY_LABELS.get(entity, entity) for entity in missing_entities)
                wrong = " / ".join(_ENTITY_LABELS.get(entity, entity) for entity in wrong_entities)
                message = ((f"Confusion {names}/{wrong} : la réponse attribue à {wrong} "
                            f"un rôle décrit pour {names}.") if language != "en" else
                           (f"{names}/{wrong} confusion: the answer attributes to {wrong} "
                            f"a role described for {names}."))
                if message not in misconceptions:
                    misconceptions.append(message)

    all_groups = bool(groups) and all(group_satisfied)
    any_group = any(group_satisfied)
    has_contradiction = any(verdict["contradiction"] for _, verdict in verdicts)
    if has_contradiction:
        outcome = "incorrect"
    elif all_groups:
        outcome = "correct"
    elif any_group:
        outcome = "partially_correct"
    else:
        topic_overlap = _has_topic_overlap(
            answer, criteria + [str(item.get("text") or "") for item in evidence or [] if isinstance(item, dict)])
        outcome = "incorrect" if topic_overlap else "insufficient_information"
    if outcome == "incorrect":
        for criterion, verdict in verdicts:
            if verdict.get("relation_mismatch") and not verdict.get("contradiction"):
                message = ("Relation incorrecte : la réponse ne décrit pas l'action attendue. "
                           if language != "en" else
                           "Incorrect relationship: the answer does not express the expected action. ") + criterion[:100]
                if message not in misconceptions:
                    misconceptions.append(message)
    if outcome == "incorrect" and not misconceptions:
        detail = ("La réponse ne correspond pas aux éléments attendus du support." if language != "en"
                  else "The answer does not match the expected elements from the course material.")
        misconceptions.append(detail)
    coverage = (sum(1 for satisfied_group in group_satisfied if satisfied_group) / len(groups)) if groups else 0.0
    confidence = round(min(0.95, max(0.15, coverage * 0.85 + (0.05 if not misconceptions else 0.0))), 2)
    if outcome == "insufficient_information":
        confidence = min(confidence, 0.3)
    return AnswerEvaluation(outcome=outcome, satisfied_criteria=satisfied, missing_criteria=missing,
                            misconceptions=misconceptions, evidence_ids=evidence_ids, confidence=confidence)

# --- LEARNER_TRANSITIONS ---







