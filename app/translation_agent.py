"""Agent 7 (translation): bilingual accuracy of the lesson, without a model.

French Microsoft courses use translated acronyms (GPM, GAM) while the exam, the portals and
the documentation use the English ones (MDM, MAM). The professor gives the English term the
first time a translated acronym comes up in a French lesson, and uses the English acronym in an
English lesson taught from a French course. Known machine-translation slips in the French
course text (« case activée » for « check ») are read as the intended French words.
"""
from __future__ import annotations

import re

# translated acronym -> (English acronym, English name)
ACRONYMS = {
    "GPM": ("MDM", "Mobile Device Management"),
    "GAM": ("MAM", "Mobile Application Management"),
}

# machine-translation slips of the French course text, read as the intended words
_FR_SLIPS = [
    (re.compile(r"\bde case activée\b"), "de vérifier"),
    (re.compile(r"\bcase activée\b"), "vérifier"),
    (re.compile(r"\b([Uu])n organization\b"), lambda m: ("U" if m.group(1) == "U" else "u") + "ne organisation"),
    (re.compile(r"\b([Ll])e gestion\b"), lambda m: m.group(1) + "a gestion"),
    (re.compile(r"\b([Ll])es gestion des\b"), lambda m: m.group(1) + "a gestion des"),
    (re.compile(r"\borganization\b"), "organisation"),
]


def _word(term):
    return re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])")


_BEFORE_ACRONYM = re.compile(r"([^.!?;:,()]{1,90}?)\s*\(([A-Z]{2,6})\)")
_FR_OPENERS = {"c’est", "c'est", "comprendre", "voici"}


def _drop_french_names(text):
    """An English lesson keeps the acronym, not a French full name before it.

    Unit 97 EN (prepared lesson): "Here the hospital uses only C’est là que la gestion des
    applications mobiles (MAM), mobile application management". The French words that run
    up to "(MAM)", starting at a French article or opener with no English word after it,
    are removed and the acronym stays.
    """
    from . import language_quality

    changes = []

    def fix(match):
        words = match.group(1).split()
        for i, word in enumerate(words):
            tail = words[i:]
            folded = [w.casefold().strip("’'") for w in tail]
            opener = word.casefold() in _FR_OPENERS or word.casefold() in language_quality.FR_STOP
            if opener and not set(folded) & language_quality.EN_STOP and \
                    set(folded) & (language_quality.FR_STOP - {"a", "on"}):
                changes.append(f"french_name_dropped:{match.group(2)}")
                lead = " ".join(words[:i])
                return (lead + " " if lead else (" " if match.group(1)[:1].isspace() else "")) + match.group(2)
        return match.group(0)

    return _BEFORE_ACRONYM.sub(fix, text), changes


def localize_segment(text, language, seen):
    """(text, changes). `seen` keeps the acronyms already explained in this lesson."""
    changes: list[str] = []
    text = str(text or "")
    if language == "en":
        # Local 8031 test (23 Dec): the local model glued the acronym to the next word,
        # "two approaches: GPMand MAM", which the word match could not see.
        def unglue(value):
            return re.sub(r"(?<![\w-])(GPM|GAM|MDM|MAM)(and|or|et|ou)(?=\s)", r"\1 \2", value)
        glued = unglue(text)
        if glued != text:
            text = glued
            changes.append("glued_acronym_split")
        text, spliced = _drop_french_names(text)
        changes += spliced
        # Local 8031 re-run (23 Dec): "mobiles (GPM)and MAM" became "GPMand" only after the
        # French name was dropped, so the split runs again afterwards.
        if unglue(text) != text:
            text = unglue(text)
            changes.append("glued_acronym_split")
        for fr, (en, _) in ACRONYMS.items():
            if _word(fr).search(text):
                text = _word(fr).sub(en, text)
                changes.append(f"acronym_en:{fr}->{en}")
        return text, changes
    for pattern, replacement in _FR_SLIPS:
        new = pattern.sub(replacement, text)
        if new != text:
            changes.append("fr_slip:" + pattern.pattern[:24])
            text = new
    for fr, (en, _) in ACRONYMS.items():
        if fr in seen or not _word(fr).search(text):
            continue
        if re.search(r"(?<![\w-])" + en + r"(?![\w-])", text):
            seen.add(fr)
            continue
        inside = re.compile(r"\((" + re.escape(fr) + r")\)")
        if inside.search(text):
            text = inside.sub(rf"(\1, en anglais {en})", text, count=1)
        else:
            text = _word(fr).sub(f"{fr} (en anglais {en})", text, count=1)
        seen.add(fr)
        changes.append(f"english_term:{fr}={en}")
    return text, changes


def translate_quiz(rows, target, source, generate=None):
    """Agent 7: a quiz built in the course language, translated for the learner.

    Each question (its text, options, items, left column and explanation) goes to the local
    model as one small batch; the keys (answer indices, quoted course sentences) are kept.
    A batch that does not come back whole, or loses a blank (____), leaves that question as
    it was. Returns (rows, translated: True when every question was translated).
    """
    if not rows:
        return rows, False
    if generate is None:
        from . import core, model

        def generate(prompt, schema):
            token = model.max_tokens.set(1200)
            try:
                return core.generate_json(prompt, schema)
            finally:
                model.max_tokens.reset(token)
    out, every = [], True
    for row in rows:
        done = _translate_row(row, target, source, generate)
        every = every and done is not None
        out.append(done or row)
    return out, every


def _translate_row(row, target, source, generate):
    import json

    fields = [("question", None)]
    for key in ("options", "items", "left"):
        fields += [(key, j) for j in range(len(row.get(key) or []))]
    fields.append(("explanation", None))
    texts = [str(row.get(k) or "") if j is None else str(row[k][j]) for k, j in fields]
    names = {"fr": "French", "en": "English"}
    schema = {"type": "object", "required": ["strings"], "additionalProperties": False,
              "properties": {"strings": {"type": "array", "items": {"type": "string"},
                                         "minItems": len(texts), "maxItems": len(texts)}}}
    prompt = (f"Translate each string of this JSON list from {names.get(source, source)} to "
              f"{names.get(target, target)}. Keep acronyms, product names, numbers and blanks (____) "
              f"exactly as they are; a part already in {names.get(target, target)} stays as it is. Return the same number of strings, in the same order, "
              f"as {{\"strings\": [...]}}.\n" + json.dumps(texts, ensure_ascii=False))
    try:
        got = json.loads(generate(prompt, schema)).get("strings") or []
    except Exception:  # noqa: BLE001 - an untranslated question is better than no question
        return None
    if len(got) != len(texts) or any(t.strip() and not str(g).strip() for t, g in zip(texts, got)) or any(
            ("____" in a) != ("____" in str(b)) for a, b in zip(texts, got)):
        return None
    row = dict(row, **{k: list(row[k]) for k in ("options", "items", "left") if row.get(k)})
    for (key, j), text in zip(fields, got):
        text = str(text).strip()
        if target == "en":
            text = localize_segment(text, "en", set())[0]
        if j is None:
            row[key] = text
        else:
            row[key][j] = text
    return row
