"""Agent 6 (quality control): accuracy and consistency of what the professor says.

Runs on every validated lesson segment before it is shown and spoken, without a model:
- an acronym explained with another notion's words is corrected to the course's own words
  (« la gestion des applications mobiles (GPM) » becomes « … (GAM) » when the course says so);
- a sentence already said earlier in the same lesson is not said again;
- a number the course never gives is reported (not changed: it may be a reading of the course).
Every correction and finding is logged, so a reviewer can trace what the agent did.
"""
from __future__ import annotations

import re

from . import evaluation_agent

_NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?![\w])")
_SENTENCE = re.compile(r"(?<=[.!?…])\s+")


def course_facts(course_text):
    """What the checks compare with: the course's acronyms, numbers and folded text."""
    passages = [{"page": 1, "text": course_text or ""}]
    sentences = evaluation_agent._sentences(passages)
    pairs = evaluation_agent._acronyms(sentences)
    return {
        "acronyms": {p["term"]: p["expansion"] for p in pairs},
        "numbers": set(_NUMBER.findall(course_text or "")),
        "folded": evaluation_agent.fold(course_text),
    }


def _fix_acronyms(text, acronyms, issues):
    """« <expansion of X> (Y) » with X ≠ Y: the course pairs this expansion with X."""
    by_expansion = {evaluation_agent.fold(exp): term for term, exp in acronyms.items()}
    for term, expansion in acronyms.items():
        pattern = re.compile(re.escape(expansion) + r"\s*\((?P<acr>[A-Z][A-Za-z0-9]{1,9})\)", re.I)
        for match in list(pattern.finditer(text)):
            said = match.group("acr")
            if said != term and said in acronyms:
                text = text[:match.start("acr")] + term + text[match.end("acr"):]
                issues.append(f"acronym_corrected:{said}->{term}")
        # « X (expansion of Y) »
        reverse = re.compile(r"(?<![\w-])" + re.escape(term) + r"\s*\((?P<exp>[^()]{6,80})\)")
        for match in list(reverse.finditer(text)):
            owner = by_expansion.get(evaluation_agent.fold(match.group("exp")))
            if owner and owner != term:
                text = text[:match.start("exp")] + acronyms[term] + text[match.end("exp"):]
                issues.append(f"expansion_corrected:{term}")
    return text


def _near_repeat(key, spoken):
    """The same sentence said again with a few words changed (≥ 85 % of its words)."""
    words = set(key.split())
    if len(words) < 8:
        return False
    for earlier in spoken:
        other = set(earlier.split())
        if len(other) >= 8 and len(words & other) / min(len(words), len(other)) >= 0.85:
            if any(w.isdigit() for w in words ^ other):
                continue  # « étape 2 » after « étape 1 »: a different fact, not a repeat
            return True
    return False


_CAPS = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]{1,7})(?![\w-])")
_RECALL = {"fr": "Peux-tu expliquer avec tes propres mots ce que tu retiens de cette partie ?",
           "en": "Can you explain in your own words what you remember from this part?"}


_QUESTION_LABEL = re.compile(
    r"(?:(?<=[.!?])\s+|^)(?:question\s+de\s+(?:rappel|compr[ée]hension)|(?:recall|comprehension|check)\s+question)\s*[:\-—]\s*",
    re.I)


def _off_course_question(sentence, facts):
    """A question naming an acronym this chapter never uses (owner video 12: « ce que tu
    retiens sur GPM » at the end of the Introduction, which never speaks of GPM)."""
    if not sentence.rstrip().endswith("?") or not facts or not facts.get("folded"):
        return False
    course = set(facts["folded"].split())
    head = sentence.split("(")[0]  # « GPM (en anglais MDM) »: Agent 7's gloss is not the question
    return any(acr.casefold() not in course for acr in _CAPS.findall(head))


def review_segment(text, facts, spoken, language="fr"):
    """(text to say, findings). `spoken` is the set of sentences already said in this lesson."""
    issues: list[str] = []
    text = str(text or "")
    # Local 8031 test (23 Dec): "Recall question: What is…?" was read aloud with its label.
    unlabelled = _QUESTION_LABEL.sub(lambda m: " " if m.start() else "", text)
    if unlabelled != text:
        text = unlabelled
        issues.append("question_label_removed")
    if facts and facts.get("acronyms"):
        text = _fix_acronyms(text, facts["acronyms"], issues)
    kept = []
    for sentence in _SENTENCE.split(text.strip()):
        key = evaluation_agent.fold(sentence)
        if len(key) > 25 and (key in spoken or _near_repeat(key, spoken)):
            # owner video 11: the two examples were said, then said again almost word for word
            issues.append("repeated_sentence_dropped")
            continue
        if _off_course_question(sentence, facts):
            issues.append("off_course_question_replaced")
            sentence = _RECALL["en" if language == "en" else "fr"]
        kept.append(sentence)
        if len(key) > 25:
            spoken.add(key)
    if not kept:  # never drop a whole segment: the lesson order depends on it
        return text, issues + ["whole_segment_repeated"]
    text = " ".join(kept)
    if facts and facts.get("numbers") is not None:
        for number in _NUMBER.findall(text):
            if number not in facts["numbers"] and len(number.replace(",", "").replace(".", "")) >= 2:
                issues.append(f"number_not_in_course:{number}")
    return text, issues
