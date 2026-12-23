"""Agent 5 (evaluation): varied quiz questions built from the chapter's own text.

The owner asked for every kind of question (single choice, several answers, true or false,
missing word, matching, ordering, short answer, practical case), chosen and varied by the
professor, and only on the real chapter. Each question here is built from verbatim course
sentences, so its key can be checked against the course ("source"), and is graded without a
model. The professor chooses the mix from what the chapter offers: a chapter with steps gets
an ordering question, one with acronyms a matching question, a worked example a practical case.
"""
from __future__ import annotations

import random
import re
import unicodedata

QUESTION_TYPES = ("single", "multi", "truefalse", "cloze", "order", "match", "short", "case")
# recall first, then link, then apply (the professor's progression)
_PROGRESSION = ("truefalse", "cloze", "short", "match", "order", "single", "multi", "case")
# when places are few, the richer types come first (a short quiz still links and applies)
_CHOICE_ORDER = ("single", "case", "match", "order", "truefalse", "multi", "cloze", "short")

_LABELS = {
    "fr": {"single": "Choix unique", "multi": "Plusieurs réponses", "truefalse": "Vrai ou faux",
           "cloze": "Mot manquant", "order": "Remettre dans l’ordre", "match": "Associer",
           "short": "Réponse courte", "case": "Cas pratique"},
    "en": {"single": "Single choice", "multi": "Several answers", "truefalse": "True or false",
           "cloze": "Missing word", "order": "Put in order", "match": "Match",
           "short": "Short answer", "case": "Practical case"},
}

_DETERMINERS = {"la", "le", "les", "l", "un", "une", "the", "a", "an", "cette", "ce", "ces", "this", "these"}
_ACRONYM = re.compile(r"\((?P<acr>[A-Z][A-Za-z0-9]{1,9})\)")
_SCENARIO = re.compile(
    r"(?i)\b(?:par exemple|for example|for instance|imaginons|supposons|prenons|contoso|fabrikam|northwind|"
    r"un employé|une employée|une entreprise|une organisation|un utilisateur|une utilisatrice|"
    r"an employee|a company|an organization|a user)\b")
_STEP_MARK = re.compile(r"(?i)^\s*(?:\d+[.)]|étape\s+\d+|step\s+\d+|d['’]abord|ensuite|puis|enfin|first|then|next|finally)\b")


_META = re.compile(r"(?i)\b(?:diagramme|schéma|figure|image|tableau|vidéo|diagram|picture|video|table)\s+"
                   r"(?:suivant|suivante|ci-dessous|ci-dessus|following|below|above)\b|\bthe following (?:diagram|figure)\b")


def fold(text):
    text = unicodedata.normalize("NFD", str(text or "").casefold())
    return " ".join(re.findall(r"\w+", "".join(ch for ch in text if not unicodedata.combining(ch))))


def _sentences(passages):
    seen, rows = set(), []
    for passage in passages or []:
        for raw in re.split(r"(?<=[.!?])\s+|\n+", str(passage.get("text") or "")):
            sentence = re.sub(r"\s+", " ", raw).strip()
            key = fold(sentence)
            if key in seen or not 30 <= len(sentence) <= 280 or sentence[-1] not in ".!?" or sentence.endswith("?"):
                continue
            if _META.search(sentence):
                continue  # « Le diagramme suivant montre … »: about a figure, not a fact to test
            seen.add(key)
            rows.append({"page": int(passage.get("page") or 1), "text": sentence})
    return rows


def _acronyms(sentences):
    """(acronym, expansion, sentence) as the course writes them: « la gestion des appareils mobiles (GPM) »."""
    found = {}
    for row in sentences:
        for match in _ACRONYM.finditer(row["text"]):
            acr = match.group("acr")
            if acr in found or sum(ch.isupper() for ch in acr) < 2:
                continue
            words = re.findall(r"[\w’'-]+", row["text"][:match.start()])[-8:]
            start = max((i + 1 for i, w in enumerate(words) if w.casefold().strip("’'") in _DETERMINERS
                         or w.casefold().endswith(("’", "'"))), default=max(0, len(words) - 5))
            parts = words[start:]
            while parts and parts[0].casefold().strip("’'") in {"des", "du", "de", "d", "of"}:
                parts = parts[1:]
            expansion = " ".join(parts).strip()
            if 2 <= len(expansion.split()) <= 7 and fold(acr) not in fold(expansion):
                found[acr] = {"term": acr, "expansion": expansion, "page": row["page"], "sentence": row["text"],
                              "acronym": True}
    return list(found.values())


_DEF_VERB = re.compile(r"^\s*(?:\)\s*)?(?:,\s*)?(?:est|sont|désigne(?:nt)?|correspond(?:ent)? à|représente(?:nt)?|"
                       r"is|are|means|refers to)\s+", re.I)


_NOT_A_TERM = {"si", "mais", "et", "ou", "donc", "quand", "lorsque", "alors", "ainsi", "if", "when", "but", "and", "so",
               "il", "elle", "ils", "elles", "cela", "ceci", "it", "this", "that", "they"}


def _definitions(passages, taken):
    """Terms the course defines (« Microsoft Entra ID est … »), with what it says about them."""
    from . import illustration_plan
    found = []
    for passage in passages or []:
        try:
            blocks = illustration_plan.board_blocks(passage.get("text") or "")
        except Exception:
            continue
        for block in blocks:
            term, sentence = (block.get("term") or "").strip(), (block.get("sentence") or "").strip()
            if (block.get("kind") != "definition" or not 2 <= len(term) <= 60 or fold(term) in taken
                    or fold(term).split()[0] in _NOT_A_TERM):
                continue
            at = sentence.casefold().find(term.casefold())
            after = sentence[at + len(term):] if at >= 0 else ""
            if after.lstrip().startswith("("):
                continue  # « gestion des applications mobiles (GAM) est … »: already the acronym's pair
            rest = _DEF_VERB.sub("", after, count=1).strip(" ,:;")
            if len(rest.split()) < 4 or not sentence.endswith((".", "!")):
                continue
            taken.add(fold(term))
            found.append({"term": term, "expansion": _clip(rest.rstrip("."), 120), "page": int(passage.get("page") or 1),
                          "sentence": sentence, "acronym": False})
    return found


def _content(text):
    return {w for w in fold(text).split() if len(w) > 3}


def _partner(term, terms):
    """The chapter term most easily confused with this one (GPM and GAM), or None."""
    best, score = None, 0
    for other in terms:
        if other is term or other["acronym"] != term["acronym"]:
            continue
        shared = len(_content(term["term"] + " " + term["expansion"]) & _content(other["term"] + " " + other["expansion"]))
        if shared > score:
            best, score = other, shared
    return best


def _swap(sentence, a, b):
    """The same sentence with term a replaced by term b (a false statement for the course)."""
    full = re.compile(re.escape(a["expansion"]) + r"\s*\(" + re.escape(a["term"]) + r"\)", re.I)
    if full.search(sentence):
        return full.sub(f"{b['expansion']} ({b['term']})", sentence, count=1)
    bare = re.compile(r"(?<![\w-])" + re.escape(a["term"]) + r"(?![\w-])")
    if bare.search(sentence):
        return bare.sub(b["term"], sentence, count=1)
    return ""


def _mentions(sentence, term):
    return re.search(r"(?<![\w-])" + re.escape(term["term"]) + r"(?![\w-])", sentence) is not None


def _statements(sentences, terms):
    """True course sentences and their false twins (one term swapped for another of the chapter)."""
    rows = []
    course = " ".join(fold(row["text"]) for row in sentences)
    for row in sentences:
        hits = [t for t in terms if _mentions(row["text"], t)]
        if len(hits) > 1 or len(row["text"]) > 200:
            continue
        # Audit 23 Dec: the number branch below was unreachable (sentences without a term
        # were skipped here), so short courses got single-choice quizzes only.
        other = _partner(hits[0], terms) if hits else None
        false = _swap(row["text"], hits[0], other) if other else ""
        if false and fold(false) != fold(row["text"]) and fold(false) not in course:
            # Agent 6: a « false » statement the course itself says somewhere is not used
            rows.append({"page": row["page"], "true": row["text"], "false": false, "term": hits[0]["term"]})
            continue
        number = re.search(r"(?<![\w.,-])(\d{1,4})(?![\w.,-]|\s*%)", row["text"])
        if not hits and number and int(number.group(1)) > 1 and not re.search(r"\b(?:19|20)\d\d\b", number.group(0)):
            changed = str(int(number.group(1)) * 2 if int(number.group(1)) < 10 else int(number.group(1)) + 10)
            false = row["text"][:number.start(1)] + changed + row["text"][number.end(1):]
            if fold(false) in course:
                continue
            rows.append({"page": row["page"], "true": row["text"], "false": false, "term": number.group(1)})
    return rows


def _steps(passages):
    from . import illustration_plan
    found = []
    for passage in passages or []:
        try:
            blocks = illustration_plan.board_blocks(passage.get("text") or "")
        except Exception:
            continue
        for block in blocks:
            steps = [s.strip() for s in block.get("steps") or [] if s.strip()]
            if block.get("kind") == "steps" and 3 <= len(steps) <= 6 and len({fold(s) for s in steps}) == len(steps):
                found.append({"page": int(passage.get("page") or 1), "steps": steps,
                              "sentence": block.get("sentence") or " ".join(steps)})
    lines = []
    for passage in passages or []:
        run = [line.strip() for line in str(passage.get("text") or "").splitlines() if _STEP_MARK.match(line)]
        if 3 <= len(run) <= 6:
            lines.append({"page": int(passage.get("page") or 1), "steps": run, "sentence": " ".join(run)})
    return found + lines


def _shuffled_away(items, rng):
    order = list(range(len(items)))
    for _ in range(8):
        rng.shuffle(order)
        if order != sorted(order):
            break
    return order


def _clip(text, size):
    text = str(text).strip()
    return text if len(text) <= size else text[:size].rsplit(" ", 1)[0] + "…"


def build(passages, language="fr", rng=None, labels=None):
    """Every question this chapter can honestly support, grouped by type."""
    rng = rng or random.SystemRandom()
    fr = (labels or language) != "en"  # the words of the quiz itself; course sentences stay as written
    sentences = _sentences(passages)
    terms = _acronyms(sentences)
    terms += _definitions(passages, {fold(t["term"]) for t in terms})
    statements = _statements(sentences, terms)
    out = {kind: [] for kind in QUESTION_TYPES}
    source_label = "Le cours dit :" if fr else "The course says:"

    for item in statements:
        truth = rng.random() < 0.5
        out["truefalse"].append({
            "type": "truefalse", "page": item["page"], "source": [item["true"]],
            "question": ("Vrai ou faux ? " if fr else "True or false? ") + (item["true"] if truth else item["false"]),
            "options": ["Vrai", "Faux"] if fr else ["True", "False"], "answer": 0 if truth else 1,
            "explanation": f"{source_label} « {item['true']} »"})

    if len(statements) >= 4:
        for start in range(0, len(statements) - 3, 4):
            group = statements[start:start + 4]
            picks = [(g["true"], True, g) for g in group[:2]] + [(g["false"], False, g) for g in group[2:]]
            rng.shuffle(picks)
            out["multi"].append({
                "type": "multi", "page": group[0]["page"], "source": [g["true"] for g in group],
                "question": ("Selon le cours, quelles affirmations sont vraies ? (plusieurs réponses)" if fr
                             else "According to the course, which statements are true? (several answers)"),
                "options": [text for text, _, _ in picks],
                "answer": [i for i, (_, ok, _) in enumerate(picks) if ok],
                "explanation": " ".join(f"« {g['true']} »" for g in group[2:])
                               + (" Les autres affirmations ont été modifiées." if fr else " The other statements were altered.")})

    names = [t["term"] for t in terms]
    for row in sentences:
        hits = [t for t in terms if _mentions(row["text"], t)]
        if len(hits) != 1 or len(names) < 3:
            continue
        term = hits[0]
        gap = re.sub(r"(?<![\w-])" + re.escape(term["term"]) + r"(?![\w-])", "____", row["text"], count=1)
        distractors = [n for n in names if n != term["term"]]
        rng.shuffle(distractors)
        options = [term["term"], *distractors[:3]]
        rng.shuffle(options)
        kind = "case" if _SCENARIO.search(row["text"]) else "cloze"
        question = (("Cas pratique : " if fr else "Practical case: ") + gap + "\n"
                    + ("Quelle notion du cours s’applique ici ?" if fr else "Which notion from the course applies here?")
                    if kind == "case" else
                    ("Quel terme du cours complète la phrase ?" if fr else "Which course term completes the sentence?")
                    + "\n" + gap)
        out[kind].append({"type": kind, "page": row["page"], "source": [row["text"]], "question": question,
                          "options": options, "answer": options.index(term["term"]),
                          "explanation": f"{source_label} « {row['text']} »"})

    for family in ([t for t in terms if t["acronym"]], [t for t in terms if not t["acronym"]]):
        for start in range(0, len(family) - 2, 4):
            group = family[start:start + 4]
            if len(group) < 3:
                break
            right = [g["expansion"] for g in group]
            order = _shuffled_away(right, rng)
            options = [right[i] for i in order]
            out["match"].append({
                "type": "match", "page": group[0]["page"], "source": [g["sentence"] for g in group],
                "question": (("Associe chaque sigle à ce qu’il désigne dans le cours." if fr
                              else "Match each acronym with what it means in the course.")
                             if all(g["acronym"] for g in group) else
                             ("Associe chaque notion à ce que le cours en dit." if fr
                              else "Match each notion with what the course says about it.")),
                "left": [g["term"] for g in group], "options": options,
                "answer": [options.index(g["expansion"]) for g in group],
                "explanation": " · ".join(f"{g['term']} = {g['expansion']}" for g in group)})

    for term in terms:
        keywords = sorted(_content(term["expansion"]), key=len, reverse=True)[:4 if not term["acronym"] else 6]
        if not keywords:
            continue
        # the words that tell this notion from the chapter's others (GAM: « applications », not « appareils »)
        others = set().union(*(_content(t["expansion"]) for t in terms if t is not term and t["acronym"] == term["acronym"]))
        must = [w for w in keywords if w not in others]
        out["short"].append({
            "type": "short", "page": term["page"], "source": [term["sentence"]],
            "question": ((f"Réponse courte : que désigne « {term['term']} » dans ce cours ?" if fr
                          else f"Short answer: what does “{term['term']}” stand for in this course?")
                         if term["acronym"] else
                         (f"Réponse courte : qu’est-ce que « {term['term']} » selon le cours ? Une phrase suffit." if fr
                          else f"Short answer: what is “{term['term']}” according to the course? One sentence is enough.")),
            "answer": term["expansion"], "keywords": keywords, "must": must, "need": 2 / 3 if term["acronym"] else 1 / 2,
            "explanation": f"{source_label} « {term['sentence']} »"})

    for item in _steps(passages):
        order = _shuffled_away(item["steps"], rng)
        items = [_clip(item["steps"][i], 160) for i in order]
        out["order"].append({
            "type": "order", "page": item["page"], "source": [item["sentence"]],
            "question": ("Remets ces étapes dans l’ordre du cours." if fr else "Put these steps in the course order."),
            "items": items, "answer": [order.index(i) for i in range(len(order))],
            "explanation": " → ".join(_clip(s, 80) for s in item["steps"])})
    return out


def course_language_of(passages):
    """'fr' or 'en' when the chapter text clearly is one of them, else ''."""
    from . import language_quality
    found = language_quality.detect_language(" ".join(str(p.get("text") or "") for p in passages or [])[:6000])
    return found if found in {"fr", "en"} else ""


def compose(model_rows, passages, count, language="fr", rng=None, skip=(), labels=None):
    """The professor's quiz: a varied mix in a recall → link → apply progression.

    Model-written single-choice rows stay (at most half, at least one when there are some);
    the other places go to course-built questions of different types, one type at a time.
    When the chapter supports no other type, the quiz is the model's rows, as before.
    """
    rng = rng or random.SystemRandom()
    # Agent 7: a quiz in another language than the course is built in the course language
    # (its sentences are quoted as written) and translated afterwards by translation_agent;
    # a short written answer is left out, since its key words are the course's own words.
    course_language = course_language_of(passages)
    if course_language and course_language != ("en" if language == "en" else "fr"):
        return compose(model_rows, passages, count, course_language, rng, skip=("short",), labels=language)
    pool = build(passages, language, rng, labels=labels)
    for kind in skip:
        pool[kind] = []
    for rows in pool.values():
        rng.shuffle(rows)
    singles = [dict(row, type=row.get("type") or "single") for row in model_rows]
    pool["single"] = singles + pool["single"]
    available = [kind for kind in _CHOICE_ORDER if pool[kind]]
    if available == ["single"] or not available:
        return singles
    cap_single = max(1 if singles else 0, count // 2)
    chosen, used_single = [], 0
    while len(chosen) < count and any(pool[k] for k in available):
        for kind in available:
            if len(chosen) >= count:
                break
            if not pool[kind] or (kind == "single" and used_single >= cap_single):
                continue
            chosen.append(pool[kind].pop(0))
            used_single += kind == "single"
        if all(not pool[k] or (k == "single" and used_single >= cap_single) for k in available):
            break
    rank = {kind: i for i, kind in enumerate(_PROGRESSION)}
    chosen.sort(key=lambda row: rank.get(row.get("type", "single"), 5))
    return chosen


def type_label(kind, language="fr"):
    return _LABELS["en" if language == "en" else "fr"].get(kind or "single", _LABELS["fr"]["single"])


def public(row):
    kind = row.get("type") or "single"
    if kind == "single":
        return {"question": row["question"], "options": row["options"]}
    out = {"question": row["question"], "type": kind}
    if kind == "order":
        out["items"] = row["items"]
    elif kind != "short":
        out["options"] = row["options"]
    if kind == "match":
        out["left"] = row["left"]
    return out


def valid_answer(row, answer):
    kind = row.get("type") or "single"
    if kind == "short":
        return isinstance(answer, str) and 0 < len(answer.strip()) <= 600
    if kind == "multi":
        return (isinstance(answer, list) and answer and len(set(answer)) == len(answer)
                and all(isinstance(a, int) and 0 <= a < len(row["options"]) for a in answer))
    if kind == "order":
        return isinstance(answer, list) and sorted(answer) == list(range(len(row["items"])))
    if kind == "match":
        return (isinstance(answer, list) and len(answer) == len(row["left"])
                and all(isinstance(a, int) and 0 <= a < len(row["options"]) for a in answer))
    return isinstance(answer, int) and not isinstance(answer, bool) and 0 <= answer < len(row["options"])


def grade(row, answer, language="fr"):
    """(correct, what the learner gave, the key), both as readable text."""
    kind = row.get("type") or "single"
    none = "Aucune réponse" if language != "en" else "No answer"
    if kind == "short":
        given = fold(answer)
        keys = row.get("keywords") or fold(row["answer"]).split()
        has = lambda word: word[:max(4, len(word) - 2)] in given  # « mobile » counts for « mobiles »
        hit = sum(1 for k in keys if has(k))
        need = max(1, round(len(keys) * float(row.get("need") or 2 / 3) + 0.49))
        ok = bool(keys) and hit >= need and all(has(w) for w in row.get("must") or [])
        return ok, str(answer or none), row["answer"]
    if kind == "multi":
        chosen = sorted(answer or [])
        return (chosen == sorted(row["answer"]), " · ".join(row["options"][i] for i in chosen) or none,
                " · ".join(row["options"][i] for i in sorted(row["answer"])))
    if kind == "order":
        given = list(answer or [])
        return (given == list(row["answer"]), " → ".join(_clip(row["items"][i], 60) for i in given) or none,
                " → ".join(_clip(row["items"][i], 60) for i in row["answer"]))
    if kind == "match":
        given = list(answer or [])
        pairs = lambda idx: " · ".join(f"{left} = {row['options'][i]}" for left, i in zip(row["left"], idx))
        return given == list(row["answer"]), pairs(given) or none, pairs(row["answer"])
    ok = answer == row["answer"]
    chosen = row["options"][answer] if isinstance(answer, int) and 0 <= answer < len(row["options"]) else none
    return ok, chosen, row["options"][row["answer"]]
