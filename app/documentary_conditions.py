"""Typed semantic verification of atomic documentary conditions (AUD-CGPT-01/02).

Deterministic, revision-scoped feature guards (thresholds, negations, exceptions and
scope restrictions) complement the batched model verifier implemented in
documentary_integration.verify_conditions(). A condition is never considered covered
merely because its parent evidence id is cited.
"""
from __future__ import annotations

import re
import unicodedata

COVERED = "covered"
OMITTED = "omitted"
CONTRADICTED = "contradicted"
UNVERIFIED = "unverified"
AMBIGUOUS = "ambiguous"
STATUSES = frozenset({COVERED, OMITTED, CONTRADICTED, UNVERIFIED})

PAGE_REF = re.compile(r"\[(?:Page|p\.)\s*\d+\]", re.I)
PREFIX = re.compile(r"^\s*(?:Extrait essentiel du support|Essential excerpt from the material)\s*:\s*", re.I)

_STOPWORDS = frozenset("""
a an the of to for in on with at by from as is are was were be been being this that these those it its
le la les un une des de du d l au aux et ou mais donc car pour par sur avec sans dans en entre vers chez
est sont etre être ete été a ont avoir ai as avons avez peux peut peuvent pouvons pouvez doit doivent
ce cette ces cet celui celle ceux celles il elle ils elles se sa son ses leur leurs nous vous je tu on
que qui quoi dont lequel laquelle lesquels lesquelles plus meme même aussi tres très tout tous toute toutes
chaque autre autres plusieurs certains certaine certaines tel telle tels telles
fonctionne fonctionnent fonctionner fonctionnalite fonctionnement marche marchent marcher work works working
explique expliquent expliquer expliquez dire dit signifiant signifie mean means
permet permettent permettre peuvent peut autoriser
when lorsque quand si if then alors
""".split())

_GROUP_TERMS = {
    "enrollment": "inscription inscriptions inscrit inscrite inscrits inscrites inscrire enrollment enrolled enrolling enroll enrolement enrôlement enrole enrôlé enroles enrôlés",
    "device": "appareil appareils device devices terminal terminaux poste postes equipement équipement equipements équipements",
    "personal": "personnel personnels personnelle personnelles personal personnellement",
    "access": "acces accès access autorise autorisée autorisés autorisees autorisées allowed allow permis permise permitted permission connecter connexion signin",
    "approval": "approbation approbations approval approvals autorisation autorisations authorization accord gate",
    "period": "periode période grace grâce delai délai period deadline fenetre fenêtre duree durée",
    "mandatory": "must doit doivent exige exigent exiger exigez requires require required requirement obligation obligatoire obligatoires mandatory need needs necessary",
    "gam": "gam mam application applications app apps",
    "gpm": "gpm mdm",
    "data": "donnee données data informations information",
    "protection": "protection protege protège proteger protéger protect protects secured secure",
    "applicable": "applique appliquent appliquer apply applies applicable",
}
_TOKEN_CONCEPT = {}
for _concept, _terms in _GROUP_TERMS.items():
    for _term in _terms.split():
        _TOKEN_CONCEPT[_term] = _concept

_PHRASES = {
    "gestion des applications mobiles": "gam",
    "mobile application management": "gam",
    "applications mobiles": "gam",
    "mobile applications": "gam",
    "gestion des appareils mobiles": "gpm",
    "mobile device management": "gpm",
    "appareils mobiles": "gpm",
    "mobile devices": "gpm",
}

_NEG_RE = re.compile(r"\b(?:sans|non|pas|jamais|aucun|aucune|without|not|no|never|ne|n)\b", re.I)
_EXCEPTION_RE = re.compile(
    r"\b(?:sauf|except(?:e|es|ee|ees|ion|ions|ing)?|unless|hors|other\s+than)\b|"
    r"\b(?:a|à)\s+l['’]exception\s+de\b", re.I)
_INCLUSION_RE = re.compile(
    r"\by\s+compris\b|\bincluant\b|\bincluding\b|\bincludes\b|\btous\s+les\b|\btoutes\s+les\b|"
    r"\beven\s+on\b|\btoujours\b|\balways\b|\bevery\b|\bmeme\s+les\b|\bmême\s+les\b", re.I)
_UNIT_RE = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(%|go|gb|gio|mo|mb|mio|jours?|days?|day|heures?|hours?|hour|"
    r"minutes?|mins?|secondes?|seconds?|semaines?|weeks?|mois|months?|ans?|years?)(?![\w])", re.I)
_BARE_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")

_UNIT_CANON = {"%": "pct", "go": "gb", "gb": "gb", "gio": "gb", "mo": "mb", "mb": "mb", "mio": "mb"}

def _strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", str(value or "").casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def normalize_text(text: str) -> str:
    value = _strip_accents(PAGE_REF.sub(" ", str(text or "")))
    return " ".join(re.sub(r"[^a-z0-9%]+", " ", value).split())


def _number(value: str) -> str:
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        return value
    return str(int(number)) if number.is_integer() else f"{number:g}"


def _unit(token: str) -> str:
    token = token.casefold()
    if token in _UNIT_CANON:
        return _UNIT_CANON[token]
    if token.startswith(("jour", "day")):
        return "day"
    if token.startswith(("heure", "hour")):
        return "hour"
    if token.startswith(("minute", "min")):
        return "minute"
    if token.startswith(("seconde", "second")):
        return "second"
    if token.startswith(("semaine", "week")):
        return "week"
    if token.startswith(("mois", "month")):
        return "month"
    if token.startswith(("an", "year")):
        return "year"
    return token


def _concepts(text: str) -> set[str]:
    normalized = normalize_text(text)
    for phrase, token in _PHRASES.items():
        normalized = re.sub(r"\b" + re.escape(phrase) + r"\b", token, normalized)
    concepts = set()
    markers = {"sauf", "except", "unless", "hors", "sans", "non", "pas", "without", "not", "no"}
    for token in re.findall(r"[a-z]+", normalized):
        if token in _STOPWORDS or token in markers:
            continue
        concept = _TOKEN_CONCEPT.get(token)
        if not concept:
            stem = token[:-1] if len(token) > 4 and token.endswith("s") else token
            stem = stem[:-2] if len(stem) > 5 and stem.endswith("es") else stem
            concept = _TOKEN_CONCEPT.get(stem, stem)
        concepts.add(concept)
    return concepts


def _numbers(text: str):
    normalized = normalize_text(text)
    numbers, bare = set(), set()
    for match in _UNIT_RE.finditer(normalized):
        numbers.add((_unit(match.group(2)), _number(match.group(1))))
    for match in _BARE_RE.finditer(normalized):
        if _UNIT_RE.match(normalized[match.start():]):
            continue
        bare.add(_number(match.group(0)))
    return numbers, bare


def _exception_tail(text: str) -> str:
    normalized = _strip_accents(PAGE_REF.sub(" ", str(text or "")))
    match = re.search(
        r"\b(?:sauf|except(?:e|es|ee|ees|ion|ions|ing)?|unless|hors|other\s+than)\b|"
        r"\b(?:a|à)\s+l['’]exception\s+de\b", normalized, re.I)
    if not match:
        return ""
    return normalized[match.end():]


def features(text: str, kind: str | None = None) -> dict:
    clean = PAGE_REF.sub(" ", str(text or ""))
    normalized = normalize_text(clean)
    numbers, bare = _numbers(clean)
    exception = bool(_EXCEPTION_RE.search(_strip_accents(clean)))
    return {
        "kind": kind or "",
        "normalized": normalized,
        "concepts": _concepts(clean),
        "numbers": numbers,
        "bare": bare,
        "negation": bool(_NEG_RE.search(normalized)),
        "exception": exception,
        "inclusion": bool(_INCLUSION_RE.search(_strip_accents(clean))),
        "exception_concepts": _concepts(_exception_tail(clean)) if exception else set(),
        "raw": clean,
    }


def condition_features(condition: dict) -> dict:
    text = condition.get("text", "")
    result = features(text, condition.get("critical_kind") or "")
    result["source_concepts"] = _concepts(condition.get("source_text") or text)
    return result

def _result(condition, status, reason, claim_ids=None):
    return {
        "condition_id": condition.get("condition_id", "") if isinstance(condition, dict) else "",
        "status": status,
        "supporting_claim_ids": list(dict.fromkeys(claim_ids or [])),
        "reason": reason,
    }


def classify_condition(condition: dict, claim: dict) -> dict:
    """Classify one condition against one accepted claim using typed semantic guards."""
    if (not isinstance(condition, dict) or not condition.get("condition_id")
            or not str(condition.get("text") or "").strip()):
        return _result(condition, UNVERIFIED, "malformed_condition")
    if (not isinstance(claim, dict) or not claim.get("id")
            or not str(claim.get("text") or "").strip()):
        return _result(condition, UNVERIFIED, "malformed_claim")
    if (condition.get("revision") and claim.get("revision") is not None
            and str(claim.get("revision")) != str(condition.get("revision"))):
        return _result(condition, UNVERIFIED, "stale_claim")
    c = condition_features(condition)
    cl = features(claim.get("text", ""))
    kind = c["kind"] or "constraint"
    claim_id = claim.get("id")

    def out(status, reason):
        ids = [claim_id] if status in (COVERED, CONTRADICTED) else []
        return _result(condition, status, reason, ids)

    def number_verdict():
        nums_c, bare_c = c["numbers"], c["bare"]
        nums_l, bare_l = cl["numbers"], cl["bare"]
        if nums_c:
            if nums_c <= nums_l:
                condition_units = {item[0] for item in nums_c}
                if any(item[0] in condition_units and item not in nums_c for item in nums_l):
                    return CONTRADICTED, "threshold_changed"
                return COVERED, "threshold_preserved"
            if any(item[0] in {unit for unit, _ in nums_c} for item in nums_l):
                return CONTRADICTED, "threshold_changed"
            if nums_l:
                return AMBIGUOUS, "threshold_paraphrase"
            return OMITTED, "threshold_absent"
        if bare_c:
            if bare_c <= bare_l:
                return COVERED, "threshold_preserved"
            if bare_l:
                return CONTRADICTED, "threshold_changed"
            return OMITTED, "threshold_absent"
        return None

    context = c["concepts"] & cl["concepts"]

    if kind == "threshold" or (c["numbers"] and kind != "exception"):
        verdict = number_verdict()
        if verdict is None:
            verdict = (AMBIGUOUS, "threshold_context_unclear")
        status, reason = verdict
        if status == COVERED:
            if not c["concepts"] or context:
                return out(COVERED, reason)
            return out(AMBIGUOUS, "threshold_context_unclear")
        if status == AMBIGUOUS and context:
            return out(AMBIGUOUS, reason)
        if status == OMITTED and context:
            return out(AMBIGUOUS, "threshold_paraphrase")
        return out(status, reason)

    if kind == "exception" or c["exception"]:
        exc_c = c["exception_concepts"] or c["concepts"]
        exc_l = cl["exception_concepts"] if cl["exception"] else set()
        if cl["exception"]:
            object_covered = not exc_c or exc_c <= exc_l
            if not object_covered:
                if context:
                    return out(AMBIGUOUS, "exception_object_paraphrase")
                return out(OMITTED, "exception_object_mismatch")
            if c["numbers"]:
                verdict = number_verdict()
                if verdict and verdict[0] == CONTRADICTED:
                    return out(CONTRADICTED, verdict[1])
                if verdict and verdict[0] == OMITTED:
                    return out(OMITTED, verdict[1])
            elif c["bare"] and not (c["bare"] <= cl["bare"]):
                # Bare labels/indices (e.g. approval 1 vs approval 2) are not covered
                # by this condition; they are not treated as a numeric contradiction.
                return out(OMITTED, "threshold_absent")
            return out(COVERED, "exception_preserved")
        if exc_c and exc_c <= cl["concepts"]:
            if cl["inclusion"]:
                return out(CONTRADICTED, "exception_reversed")
            return out(AMBIGUOUS, "exception_missing")
        if context:
            return out(OMITTED, "exception_missing")
        return out(OMITTED, "relation_absent")

    if kind == "scope_negation" or "enrollment" in c["concepts"]:
        shared = c["concepts"] & cl["concepts"]
        c_scope = "enrollment" in c["concepts"]
        l_scope = "enrollment" in cl["concepts"]
        if c_scope and not l_scope:
            # A claim that does not express the enrollment scope is incomplete,
            # not a contradiction (it may simply be generic teaching prose).
            return out(OMITTED, "enrollment_scope_missing")
        if c["negation"] != cl["negation"]:
            if shared:
                return out(CONTRADICTED, "negation_scope_reversed")
            return out(OMITTED, "scope_relation_absent")
        if c["concepts"]:
            coverage = len(shared) / len(c["concepts"])
            if coverage >= 0.5 and shared:
                return out(COVERED, "scope_condition_covered")
            if shared:
                return out(AMBIGUOUS, "scope_paraphrase")
            return out(OMITTED, "scope_relation_absent")
        if cl["negation"] != c["negation"]:
            return out(CONTRADICTED, "negation_scope_reversed")
        return out(AMBIGUOUS, "scope_context")

    shared = c["concepts"] & cl["concepts"]
    if c["negation"] != cl["negation"] and shared:
        return out(CONTRADICTED, "polarity_reversed")
    if c["concepts"]:
        coverage = len(shared) / len(c["concepts"])
        if coverage >= 0.55:
            return out(COVERED, "constraint_preserved")
        if shared and coverage >= 0.25:
            return out(AMBIGUOUS, "constraint_paraphrase")
        return out(OMITTED, "relation_absent")
    return out(AMBIGUOUS, "constraint_context") if cl["concepts"] else out(OMITTED, "relation_absent")

def classify_addendum(condition: dict, addendum: dict) -> dict:
    """Verify one addendum individually against one condition (never automatic)."""
    if (not isinstance(condition, dict) or not condition.get("condition_id")
            or not str(condition.get("text") or "").strip()):
        return _result(condition, UNVERIFIED, "malformed_condition")
    if not isinstance(addendum, dict) or not addendum.get("addendum"):
        return _result(condition, UNVERIFIED, "addendum_flag_missing")
    if not addendum.get("id") or not str(addendum.get("text") or "").strip():
        return _result(condition, UNVERIFIED, "malformed_addendum")
    if (condition.get("revision") and addendum.get("revision") is not None
            and str(addendum.get("revision")) != str(condition.get("revision"))):
        return _result(condition, UNVERIFIED, "stale_addendum")
    parent = condition.get("parent_evidence_id") or condition.get("id")
    evidence_ids = addendum.get("evidence_ids") or []
    if parent not in evidence_ids:
        return _result(condition, UNVERIFIED, "provenance_mismatch")
    clean = PREFIX.sub("", str(addendum.get("text") or ""))
    c = condition_features(condition)
    if c["normalized"] and c["normalized"] in normalize_text(clean):
        return _result(condition, COVERED, "verified_addendum_evidence", [addendum.get("id")])
    pseudo = {"id": addendum.get("id"), "text": clean,
              "revision": addendum.get("revision", condition.get("revision"))}
    result = classify_condition(condition, pseudo)
    if result["status"] == OMITTED:
        result["reason"] = "addendum_" + result["reason"]
    return result



