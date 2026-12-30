"""Agent 3 (Illustration), VPB v1 step M1: deterministic structure extractors.

Owner requirements (2026-12-22): diagrams follow the course being explained, nothing outside
the course, nothing invented, complete readable sentences on the board, a board as rich as a
documented slide. These extractors therefore read only course sentences and return
structures whose every label is a verbatim span of the sentence it comes from (with its
offsets). No extractor creates a directed arrow, except E5 between steps whose ordinal
marker ("d'abord", "puis", "then"…) is itself in the cited text. The
sentence storyboard also maps explicit affirmative source-action-target clauses.

E1 definition, E2 enumeration, E3 state set, E4 contrast, E5 sequence, E6 role -> scope,
E7 condition / qualifier. FR and EN. Pure functions, no model call, no I/O.
"""
from __future__ import annotations

import re

EXTRACTOR_VERSION = "vpb-m1-1"

_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)", re.M)
_ART = r"(?:(?:le|la|les|l['’]|un|une|des|the|a|an)\s+)"
_TERM = r"[A-ZÀ-Ý][\w’'À-ÿ-]*(?:\s+(?:de\s+|d['’]|des\s+|du\s+|of\s+)?[\w’'À-ÿ-]+){0,5}?"

_DEF_VERB = re.compile(
    rf"^\s*{_ART}?(?P<term>{_TERM})(?:\s*\((?P<acr>[A-Z]{{2,8}})\))?\s*,?\s+"
    r"(?P<verb>est|sont|désigne|signifie|représente|correspond à|is|are|means|refers to)\s+"
    r"(?P<def>(?:un|une|le|la|l['’]|des|a|an|the)\s.+)$", re.I)
_DEF_COLON = re.compile(r"^\s*(?P<term>[A-ZÀ-Ý][^:;,.!?]{1,60}?)\s*:\s+(?P<def>[a-zà-ÿ\"«(].+)$")
_CONTRAST = re.compile(
    r"\s*,?\s*\b(?P<marker>alors que|tandis que|contrairement à|contrairement aux?|au lieu de|"
    r"par opposition à|en revanche|plutôt que|whereas|unlike|instead of|rather than|while)\b\s*", re.I)
_CONDITION = re.compile(
    r"\b(?P<marker>si|s['’]il|s['’]ils|uniquement|seulement|tant que|sans|sauf|lorsque|dès que|"
    r"only when|only if|unless|if|as long as|without|except|when)\b", re.I)
_ORDINAL = re.compile(
    r"^\s*(?P<marker>d['’]abord|tout d['’]abord|premièrement|en premier|ensuite|puis|après cela|"
    r"ensuite,|enfin|finalement|deuxièmement|troisièmement|first|firstly|then|next|after that|"
    r"finally|second|third|lastly|\d+[.)])\b", re.I)
_ROLE = re.compile(
    r"^\s*(?P<role>(?:[A-ZÀ-Ý][\w’'-]*\s+){0,3}(?:administrateur|administratrice|opérateur|lecteur|"
    r"gestionnaire|rôle|role|administrator|operator|reader|manager)(?:\s+[\w’'-]+){0,4})\s*:\s*"
    r"(?P<scope>.+)$", re.I)
_LIST_SPLIT = re.compile(r"\s*(?:,|;|\bet\b|\bou\b|\band\b|\bor\b)\s*", re.I)
_STATE_WORDS = re.compile(
    r"\b(?:conforme|non conforme|évalué|non évalué|actif|inactif|activé|désactivé|en attente|"
    r"réussi|échoué|bloqué|autorisé|refusé|compliant|non-compliant|not evaluated|enabled|disabled|"
    r"pending|succeeded|failed|blocked|allowed|denied|ouvert|fermé|vrai|faux)\b", re.I)


def sentences(text):
    """(start, end, sentence) of each sentence or list line, offsets in text."""
    out = []
    for match in _SENTENCE.finditer(text or ""):
        raw = match.group(0)
        lead = len(raw) - len(raw.lstrip())
        sentence = raw.strip()
        if len(sentence) >= 3:
            start = match.start() + lead
            out.append((start, start + len(sentence), sentence))
    return out


def _span(sentence, part, base):
    index = sentence.find(part)
    if index < 0 or not part:
        return None
    return {"text": part, "start": base + index, "end": base + index + len(part)}


def _items(fragment):
    parts = [p.strip(" .:;«»\"()") for p in _LIST_SPLIT.split(fragment)]
    parts = [re.sub(r"^(?:les|la|le|l['’]|des|the|a|an)\s+", "", p, flags=re.I) for p in parts if p]
    return [p for p in parts if p and len(p.split()) <= 6]


def _definition(sentence, base):
    if sentence.endswith("?"):
        return None
    match = _DEF_VERB.match(sentence) or _DEF_COLON.match(sentence)
    if not match:
        return None
    term = match.group("term").strip()
    if len(term.split()) > 6 or term.casefold() in {"ce", "cela", "il", "elle", "ceci", "this", "it", "cette approche"}:
        return None
    if re.match(r"(?i)^(?:ce|cette|ces|il|elle|ils|elles|on|vous|nous|cela|this|that|it|they|we|you|"
                r"par exemple|for example|en effet|note|notez|remarque|considérez|imaginez|voici|"
                r"prenons|supposons|exemple|consider|imagine|here|suppose|example)\b", term):
        return None
    term_span = _span(sentence, term, base)
    if not term_span:
        return None
    acr = match.groupdict().get("acr")
    return {"type": "definition", "extractor": "E1", "term": term_span,
            **({"acronym": _span(sentence, acr, base)} if acr else {}),
            "sentence": {"text": sentence, "start": base, "end": base + len(sentence)}}


def _enumeration(sentence, base):
    lead, sep, tail = sentence.partition(":")
    candidates = []
    if sep and len(lead.split()) <= 14:
        candidates.append((lead.strip(), tail))
    lead_in = re.match(r"(?i)^\s*(?:par exemple|notamment|ainsi|for example|for instance|e\.g\.)\s*,?\s*", sentence)
    skip = lead_in.end() if lead_in else 0
    coordinated = re.compile(r"(?P<list>(?:[\w’'À-ÿ-]+\s+){0,4}[\w’'À-ÿ-]+(?:\s*,\s*(?:[\w’'À-ÿ-]+\s+){0,4}"
                            r"[\w’'À-ÿ-]+){1,}\s*,?\s+(?:et|ou|and|or)\s+(?:[\w’'À-ÿ-]+\s*){1,5})").search(sentence, skip)
    if coordinated:
        candidates.append((sentence[skip:coordinated.start()].strip(" ,"), coordinated.group("list")))
    for title, fragment in candidates:
        if re.match(r"(?i)^(?:si|s['’]il|lorsque|lorsqu['’]|quand|dès que|if|when|once)\b", title or fragment):
            continue  # a conditional clause chain is a condition (E7), not a list
        items = _items(fragment.rstrip("."))
        if title is candidates[-1][0] and fragment is candidates[-1][1] and not sep:
            if any(len(item.split()) > 4 for item in items):
                continue  # never show a shortened list: a missing item would change the course
        spans = [_span(sentence, item, base) for item in items]
        spans = [s for s in spans if s]
        if len(spans) >= 3 and len(spans) == len(items):
            states = sum(bool(_STATE_WORDS.search(s["text"])) and len(s["text"].split()) <= 3 for s in spans)
            kind = "state_set" if states >= 2 and states == len(spans) else "enumeration"
            return {"type": kind, "extractor": "E3" if kind == "state_set" else "E2",
                    **({"title": _span(sentence, title, base)} if title and _span(sentence, title, base) else {}),
                    "items": spans,
                    "sentence": {"text": sentence, "start": base, "end": base + len(sentence)}}
    return None


def _contrast(sentence, base):
    match = _CONTRAST.search(sentence)
    if not match or match.start() < 8:
        return None
    left = sentence[:match.start()].strip(" ,")
    right = sentence[match.end():].strip(" ,.")
    if len(left.split()) < 3 or len(right.split()) < 2:
        return None
    return {"type": "contrast", "extractor": "E4", "marker": _span(sentence, match.group("marker"), base),
            "sides": [_span(sentence, left, base), _span(sentence, right, base)],
            "sentence": {"text": sentence, "start": base, "end": base + len(sentence)}}


def _role(sentence, base):
    match = _ROLE.match(sentence)
    if not match and ":" in sentence:
        # "Les rôles courants sont les suivants : Intune administrateur : gère …"
        cut = sentence.index(":") + 1
        inner = _role(sentence[cut:], base + cut)
        if inner:
            inner["sentence"] = {"text": sentence, "start": base, "end": base + len(sentence)}
        return inner
    if not match:
        return None
    scope = match.group("scope").rstrip(".")
    if not re.match(r"(?i)(?:gère|peut|ne peut|a accès|a un accès|accès|dispose|se concentre|fournit|"
                    r"supervise|configure|attribue|est le seul|manages|can|has|provides|focuses|assigns)\b", scope):
        return None  # "Opérateur : égal à" is a filter operator, not a role and its scope
    parts = re.split(r"\s*,?\s*\b(?:mais|but)\b\s*", scope, maxsplit=1)
    allowed, excluded = (parts[0], parts[1]) if len(parts) == 2 else (scope, "")
    out = {"type": "role_scope", "extractor": "E6", "role": _span(sentence, match.group("role").strip(), base),
           "scope": _span(sentence, allowed.strip(), base),
           "sentence": {"text": sentence, "start": base, "end": base + len(sentence)}}
    if excluded:
        out["exclusion"] = _span(sentence, excluded.strip(), base)
    return out if out["role"] and out["scope"] else None


def _condition(sentence, base):
    match = _CONDITION.search(sentence)
    if not match:
        return None
    clause = re.split(r"[,;]", sentence[match.start():], maxsplit=1)[0].strip(" .")
    if len(clause.split()) < 3:
        return None
    return {"type": "condition", "extractor": "E7", "marker": _span(sentence, match.group("marker"), base),
            "qualifier": _span(sentence, clause, base),
            "sentence": {"text": sentence, "start": base, "end": base + len(sentence)}}


def _sequences(units):
    """E5: runs of consecutive sentences that each start with a cited ordinal marker."""
    found, run = [], []
    for start, end, sentence in units + [(None, None, "")]:
        match = _ORDINAL.match(sentence) if sentence else None
        if match:
            run.append({"text": sentence, "start": start, "end": end,
                        "marker": {"text": match.group("marker"), "start": start + match.start("marker"),
                                   "end": start + match.end("marker")}})
            continue
        if len(run) >= 2:
            # Arrows only between steps whose own sentence carries the ordinal marker.
            found.append({"type": "sequence", "extractor": "E5", "steps": run,
                          "arrows": [{"from": i, "to": i + 1, "evidence": run[i + 1]["marker"]}
                                     for i in range(len(run) - 1)]})
        run = []
    return found


def extract(text):
    """All structures of a passage. Every label is a verbatim span of text (offsets in text)."""
    units = sentences(text)
    structures = []
    for start, _end, sentence in units:
        if sentence.rstrip().endswith("?"):
            continue  # a question is asked, not drawn
        for extractor in (_definition, _enumeration, _contrast, _role, _condition):
            found = extractor(sentence, start)
            if found:
                structures.append(found)
    structures.extend(_sequences(units))
    return structures


def labels(structure):
    """Every span shown on the board for a structure (used to prove nothing is invented)."""
    out = []

    def walk(value):
        if isinstance(value, dict):
            if {"text", "start", "end"} <= value.keys() and isinstance(value["text"], str):
                out.append(value)
            for key, item in value.items():
                if key not in {"text", "start", "end"}:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(structure)
    return out


def yield_report(passages):
    """M1 yield: share of passages with a structure, by extractor, and with a cited arrow."""
    total = with_structure = with_rich = with_arrow = 0
    by_extractor = {}
    for passage in passages:
        text = str(passage.get("text") or "")
        if not text.strip():
            continue
        total += 1
        found = extract(text)
        kinds = {item["extractor"] for item in found}
        for kind in kinds:
            by_extractor[kind] = by_extractor.get(kind, 0) + 1
        with_structure += bool(found)
        with_rich += bool(kinds - {"E7"})  # more than a qualifier pill
        with_arrow += any(item.get("arrows") for item in found)
    share = (lambda n: round(n / total, 3) if total else 0.0)
    return {"version": EXTRACTOR_VERSION, "passages": total,
            "with_structure": with_structure, "share_with_structure": share(with_structure),
            "with_structure_beyond_qualifier": with_rich, "share_beyond_qualifier": share(with_rich),
            "with_cited_arrow": with_arrow, "share_with_cited_arrow": share(with_arrow),
            "passages_by_extractor": dict(sorted(by_extractor.items()))}


# --- M3: one board slide per spoken segment (owner 2026-12-22: "comme un PowerPoint") ---------
_SLIDE_PRIORITY = ("E6", "E3", "E5", "E4", "E2", "E1", "E7")


_CITATION = re.compile(r"\s*\[(?:Page|p\.|Source)\s*[^\]]{0,20}\]", re.I)


def _clean(text, limit=220):
    text = _CITATION.sub("", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip(" ,;:")
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:") + "…"


def _key_sentence(text):
    units = [s for _a, _b, s in sentences(text) if not s.rstrip().endswith("?")]
    return units[0] if units else str(text or "").strip()


def board_slide(text, language="fr"):
    """The board content for one spoken segment, built only from that segment's own words.

    kind: role | definition | states | list | contrast | steps | key. Every label and
    sentence is copied from the segment (no model, nothing invented). Arrows exist only in
    "steps", between steps whose ordinal marker is in the text. Sentences are complete;
    only a sentence longer than 220 characters is shortened at a word boundary with "…".
    """
    text = str(text or "")
    found = extract(text)
    roles = [s for s in found if s["extractor"] == "E6"]
    if roles:
        return {"kind": "role", "cards": [
            {"label": _clean(r["role"]["text"], 80), "detail": _clean(r["scope"]["text"]),
             **({"exclusion": _clean(r["exclusion"]["text"])} if r.get("exclusion") else {})}
            for r in roles[:4]], "source": text}
    best = None
    for kind in _SLIDE_PRIORITY[1:]:
        best = next((s for s in found if s["extractor"] == kind), None)
        if best:
            break
    if best is None:
        return {"kind": "key", "sentence": _clean(_key_sentence(text)), "source": text}
    sentence = _clean(best.get("sentence", {}).get("text") or _key_sentence(text))
    if best["extractor"] == "E2":
        sizes = [len(i["text"].split()) for i in best["items"]]
        if max(sizes) > 4 and min(sizes) <= 2:
            # a chain of clauses ("Intune vérifie …, signale s'il est conforme, non conforme …"),
            # not parallel items: the whole sentence reads better than a split list
            return {"kind": "key", "sentence": sentence, "source": text}
    if best["extractor"] in {"E2", "E3"}:
        return {"kind": "states" if best["extractor"] == "E3" else "list",
                "title": _clean((best.get("title") or {}).get("text") or "", 140),
                "items": [_clean(i["text"], 80) for i in best["items"][:6]],
                "sentence": sentence, "source": text}
    if best["extractor"] == "E4":
        return {"kind": "contrast", "marker": best["marker"]["text"],
                "sides": [_clean(side["text"], 160) for side in best["sides"] if side],
                "sentence": sentence, "source": text}
    if best["extractor"] == "E5":
        return {"kind": "steps", "steps": [_clean(step["text"], 120) for step in best["steps"][:5]],
                "arrows": len(best["arrows"]), "source": text}
    if best["extractor"] == "E1":
        return {"kind": "definition", "term": _clean(best["term"]["text"], 80),
                **({"acronym": best["acronym"]["text"]} if best.get("acronym") else {}),
                "sentence": sentence, "source": text}
    return {"kind": "key", "sentence": _clean(_key_sentence(text)),
            "qualifier": _clean(best["qualifier"]["text"], 160), "source": text}


# --- M3b (video 9, 2026-12-22): every spoken sentence gets its block ---------------------
_EXAMPLE = re.compile(r"(?i)^\s*(?:par exemple|exemple\s*:|imaginons|prenons|for example|for instance|e\.g\.)")
_PROS = re.compile(r"(?i)^\s*(?:(?:extrait essentiel du support|essential excerpt from the material)\s*:\s*)?(?P<label>avantages?|points? forts?|bénéfices?|pros|advantages?|benefits?)\s*:\s*(?P<rest>.+)$")
_CONS = re.compile(r"(?i)^\s*(?:(?:extrait essentiel du support|essential excerpt from the material)\s*:\s*)?(?P<label>inconvénients?|limites?|points? faibles?|cons|drawbacks?|limitations?)\s*:\s*(?P<rest>.+)$")
_SUPPORT = re.compile(r"(?i)^\s*(?:extrait essentiel du support|essential excerpt from the material)\s*:\s*")


def _top_level_items(fragment):
    """Split "a, b et c" at top level only (never inside parentheses); None when a piece is lost."""
    items, depth, current = [], 0, ""
    tokens = re.split(r"(\(|\)|,|;|\s+(?:et|ou|and|or)\s+)", fragment)
    for token in tokens:
        if token is None:
            continue
        if token == "(":
            depth += 1
        elif token == ")":
            depth = max(0, depth - 1)
        if depth == 0 and (token in {",", ";"} or re.fullmatch(r"\s+(?:et|ou|and|or)\s+", token)):
            items.append(current.strip())
            current = ""
        else:
            current += token
    items.append(current.strip())
    items = [i for i in items if i]
    kept = re.sub(r"\W+", "", "".join(items))
    whole = re.sub(r"\W+", "", re.sub(r"\s+(?:et|ou|and|or)\s+", " ", fragment))
    return items if kept == whole else None


# A notion the course names and abbreviates: "Un exemple de notion, en abrégé EDN (en
# anglais MDM), applique…" or "Mobile device management (MDM) applies…". The board draws it.
_ACRONYM = r"[A-Z][A-Z0-9]{1,6}"
_CONCEPT = re.compile(
    rf"^(?:(?i:la|le|les|the)\s+|(?i:l)['’])?(?P<term>[^,;:()]{{6,80}}?)"
    rf"(?:,\s*(?i:en abrégé|abbreviated(?: as)?|or)\s+(?P<short>{_ACRONYM})"
    rf"(?:\s*\((?i:en anglais|in english),?\s+(?P<other>{_ACRONYM})\))?\s*,?"
    rf"|\s*\((?P<short2>{_ACRONYM})\))\s+(?P<body>[a-zà-ÿ].{{12,}})$")
_CONCEPT_NOT = re.compile(
    r"\b(?:utilise(?:nt)?|est|sont|ont|permet(?:tent)?|gère(?:nt)?|avec|pour|selon|comme|dans|"
    r"uses?|is|are|has|have|with|for|when|if|as)\b", re.I)


def _concept_block(clean):
    match = _CONCEPT.match(clean)
    if not match or len(match["term"].split()) < 2 or _CONCEPT_NOT.search(match["term"]):
        return None
    if re.match(r"(?:et|ou|and|or|by|par|pour|dans|à|sur|lors|in|on|at|for)\b", match["body"]):
        return None  # a title or a list, nothing is said of the notion yet
    article = match.start("term") > 0
    if not article and not re.match(r"(?:is|are|can|lets?|[a-z]+[^s\W]s)\b", match["body"]):
        return None  # "Intune installe un certificat … (MDM) sur …": the notion is not the subject
    term = match["term"].strip()
    # What is managed decides the drawing: the applications inside a device, or the whole device.
    drawing = ("apps" if re.search(r"\b(?:applications?|apps?)\b", term, re.I)
               else "device" if re.search(r"\b(?:appareils?|périphériques?|devices?)\b", term, re.I) else "")
    return {"kind": "concept", "short": match["short"] or match["short2"], "other": match["other"] or "",
            "term": term[:1].upper() + term[1:], "body": match["body"], "drawing": drawing, "sentence": clean}


def _sentence_block(sentence):
    """One block for one sentence; every visible word comes from the sentence."""
    clean = _clean(sentence, 10_000)
    if not clean:
        return None
    for kind, pattern in (("pros", _PROS), ("cons", _CONS)):
        match = pattern.match(clean)
        if match:
            items = _top_level_items(match.group("rest").rstrip("."))
            if items and len(items) <= 6:
                return {"kind": kind, "label": match.group("label").capitalize(),
                        "items": [_clean(i, 10_000) for i in items], "sentence": clean}
            return {"kind": kind, "label": match.group("label").capitalize(), "items": [], "sentence": clean}
    if _EXAMPLE.match(clean):
        return {"kind": "example", "sentence": clean}
    support = bool(_SUPPORT.match(clean))
    if support:
        # Audit 23 Dec: the board showed « Essential excerpt from the material: … » as card
        # text; the card keeps its "from the course" mark (support) without the spoken prefix.
        sentence = clean = _SUPPORT.sub("", clean, count=1)
        clean = clean[:1].upper() + clean[1:]
    concept = _concept_block(clean)
    if concept:
        return {**concept, "support": True} if support else concept
    found = [s for s in extract(sentence) if s["extractor"] != "E5"]
    priority = {"E6": 0, "E3": 1, "E4": 2, "E2": 3, "E1": 4}
    found = sorted((s for s in found if s["extractor"] in priority), key=lambda s: priority[s["extractor"]])
    best = found[0] if found else None
    block = {"kind": "sentence", "sentence": clean}
    if best and best["extractor"] == "E6":
        block = {"kind": "role", "label": _clean(best["role"]["text"], 80), "detail": _clean(best["scope"]["text"], 400),
                 **({"exclusion": _clean(best["exclusion"]["text"], 400)} if best.get("exclusion") else {}), "sentence": clean}
    elif best and best["extractor"] in {"E2", "E3"}:
        sizes = [len(i["text"].split()) for i in best["items"]]
        if not (best["extractor"] == "E2" and max(sizes) > 4 and min(sizes) <= 2):
            block = {"kind": "states" if best["extractor"] == "E3" else "list",
                     "title": _clean((best.get("title") or {}).get("text") or "", 200),
                     "items": [_clean(i["text"], 120) for i in best["items"][:6]], "sentence": clean}
    elif best and best["extractor"] == "E4":
        block = {"kind": "contrast", "marker": best["marker"]["text"],
                 "sides": [_clean(side["text"], 300) for side in best["sides"] if side], "sentence": clean}
        heads = [_side_subject(side) for side in block["sides"][:2]]
        if len(heads) == 2 and all(heads) and heads[0].casefold() != heads[1].casefold():
            block["heads"] = heads  # Agent 4: name what is compared, in the course's words
    elif best and best["extractor"] == "E1":
        block = {"kind": "definition", "term": _clean(best["term"]["text"], 80), "sentence": clean}
    if support:
        block["support"] = True
    return block


_SUBJECT = re.compile(
    r"^(?:les|la|le|l['’]|un|une|des|ces|ses|leurs?|the|a|an)\s*(?P<np>[^,;:()]{3,70}?)\s+"
    r"(?:peu(?:t|vent)|reçoi(?:t|vent)|est|sont|a|ont|utilise(?:nt)?|applique(?:nt)?|gère(?:nt)?|permet(?:tent)?|"
    r"fonctionne(?:nt)?|se|s['’]|doi(?:t|vent)|offre(?:nt)?|stocke(?:nt)?|reste(?:nt)?|devien(?:t|nent)|"
    r"contrôle(?:nt)?|protège(?:nt)?|exige(?:nt)?|nécessite(?:nt)?|ne|n['’]|can|is|are|has|have|uses?|gets?|receives?)\b",
    re.I)


def _side_subject(side):
    """What one side of a comparison is about, copied from it ("Téléphones appartenant à l’entreprise")."""
    clause = re.split(r"\s*;\s*|(?i:par exemple|for example)\s*,\s*", str(side or ""))[-1].strip()
    match = _SUBJECT.match(clause)
    if not match:
        return ""
    phrase = match.group("np").strip()
    return phrase[:1].upper() + phrase[1:]


# a sentence that carries on the same example (Contoso … Elle veut … Pendant six mois …)
_CONTINUES = re.compile(r"(?i)^\s*(?:elle|il|ils|elles|son|sa|ses|leur|leurs|cette|ce|ces|pendant|puis|"
                        r"après|au bout|dès|alors|she|he|they|its|their|this|during|after|then)\b")


def board_blocks(text):
    """Blocks for a spoken segment, in speaking order: one per sentence, never cut.

    Consecutive sentences that start with a cited ordinal marker (d'abord, ensuite, enfin…)
    form one "steps" block; an example and the sentences that continue it form one
    "example" block (a scenario). Questions are skipped.
    """
    blocks = []
    units = sentences(str(text or ""))
    if units and re.match(r"(?i)\s*(?:unité|unit|leçon|lesson|module|chapitre|chapter)\s+\d+\s*[—–:-]", units[0][2]):
        return []  # the lesson heading read aloud ("Unité 2 — Qu'est-ce que…?"), not a question to the learner
    if units and all(s.rstrip().endswith("?") for _a, _b, s in units):
        # the check question itself: shown as a question to the learner, not as course content
        return [{"kind": "question", "sentence": " ".join(_clean(s, 10_000) for _a, _b, s in units)}]
    for _start, _end, sentence in units:
        if sentence.rstrip().endswith("?"):
            continue
        clean = _clean(sentence, 10_000)
        ordinal = _ORDINAL.match(sentence)
        if ordinal:
            if blocks and blocks[-1]["kind"] == "steps":
                blocks[-1]["steps"].append(clean)
            else:
                blocks.append({"kind": "steps", "steps": [clean]})
            continue
        block = _sentence_block(sentence)
        if not block:
            continue
        previous = blocks[-1] if blocks else None
        if (previous and previous["kind"] == "example" and block["kind"] == "sentence"
                and _CONTINUES.match(clean)
                and not block.get("support") and len(previous.setdefault("scenario", [previous["sentence"]])) < 5):
            previous["scenario"].append(clean)
            continue
        blocks.append(block)
    for index, block in enumerate(blocks):
        if block["kind"] == "example" and len(block.get("scenario") or []) < 2:
            block.pop("scenario", None)
        if block["kind"] == "steps" and len(block["steps"]) < 2:
            blocks[index] = {"kind": "sentence", "sentence": block["steps"][0]}  # one step is not a sequence
    return blocks



_SENTENCE_BOUNDARY = re.compile(r"""[.!?]+[»”"')\]]*(?=\s|$)|\n+""")
_VISUAL_SUBJECTS = tuple((kind, re.compile(pattern, re.I)) for kind, pattern in (
    ("cloud", r"\b(?:cloud|nuage|infonuagique)\b"),
    ("smartphone", r"\b(?:points de terminaison|endpoints?|smartphones?|phones?|téléphones?|tablettes?|tablets?|appareils mobiles|mobile devices)\b"),
    ("shield", r"\b(?:protection|protects?|sécurité|security|conformité|compliance)\b"),
    ("database", r"\b(?:données|data|inventaire|inventory)\b"),
    ("server", r"\b(?:servers?|serveurs?)\b"),
    ("person", r"\b(?:administrators?|administrateurs?|identité|identity)\b"),
    ("building", r"\b(?:entreprises?|compan(?:y|ies)|organizations?|organisations?)\b"),
    ("network", r"\b(?:Internet|réseaux?|networks?)\b"),
))

# Only when none of the subjects above is named, so that every such sentence keeps a small drawing.
_WIDER_SUBJECTS = tuple((kind, re.compile(pattern, re.I)) for kind, pattern in (
    ("globe", r"\b(?:planètes?|planets?|terre|earth|mondes?|world)\b"),
    ("sun", r"\b(?:soleil|sun|étoiles?|stars?|solaire|solar)\b"),
    ("database", r"\b(?:databases?|SQL|requêtes?|quer(?:y|ies))\b"),
    ("table", r"\b(?:tables?|tableaux?|colonnes?|lignes?|columns?|rows?)\b"),
    ("chip", r"\b(?:processeurs?|CPU|mémoire|memory|RAM|cartes? mères?|motherboards?|disques?|disks?|SSD|matériel|hardware)\b"),
    ("key", r"\b(?:mots? de passe|passwords?|clés?|keys?|certificats?|certificates?)\b"),
    ("document", r"\b(?:documents?|fichiers?|files?|rapports?|reports?|journa(?:l|ux)|logs?)\b"),
    ("terminal", r"\b(?:applications?|apps?|console|portail|portal|centre d['’]administration|admin center)\b"),
    ("smartphone", r"\b(?:appareils?|devices?)\b"),
    ("shield", r"\b(?:stratégies?|polic(?:y|ies)|règles?|rules?|autorisations?|permissions?|conformes?|compliant)\b"),
    ("settings", r"\b(?:paramètres?|settings?|configur\w*|options?)\b"),
    ("clock", r"\b(?:heures?|minutes?|secondes?|jours?|durée|hours?|days?|seconds?)\b"),
    ("chart", r"\b(?:statistiques?|statistics|moyennes?|average|pourcentages?|percentage|scores?)\b"),
    ("person", r"\b(?:utilisateurs?|users?|employés?|employees?|personnel|collaborateurs?)\b"),
))

_WORD = r"[\w’'-]+"
_ACTOR = rf"(?P<source>{_WORD}(?:\s+{_WORD}){{0,6}}?)"
_RELATION_CLAUSES = (
    re.compile(
        rf"{_ACTOR}\s+(?P<action>est un service|is a service|is a)\s+"
        r"(?P<target>cloud(?: service)?|infonuagique)", re.I),
    re.compile(
        rf"{_ACTOR}\s+(?P<action>(?:stocke(?:nt)?|stores?)\s+(?:{_WORD}\s+){{1,16}}?"
        r"(?:dans|in))\s+(?P<target>(?:le |the )?(?:cloud|nuage|infonuagique))", re.I),
    re.compile(
        rf"{_ACTOR}\s+(?P<action>(?:communique(?:nt)?|communicates?)\s+(?:sur|par|via|over|through))\s+"
        r"(?P<target>(?:(?:le|the) )?(?:Internet|(?:réseau|network)(?: local)?))", re.I),
)
_CLAUSE_BREAK = re.compile(r"[,;]\s*(?:(?:et|and)\s+)?", re.I)
_RELATION_QUALIFIER = re.compile(
    r"\b(?:ne|pas|jamais|aucun(?:e)?|not|never|no|may|might|peut|pourrait|ni|sans|without)\b|"
    r"\b[nN]['’]", re.I)
_VAGUE_ACTOR = re.compile(
    r"^(?:il|elle|ils|elles|on|ce|cela|je|tu|nous|vous|it|they|he|she|we|you|this|that)(?:\s|$)", re.I)
_RELATION_CITATION = re.compile(r"\[\s*(?:(?:page|p\.)\s*\d+(?:\s*[-–,]\s*\d+)*|web\s*:[^\]]+)\s*\]", re.I)


def _subject_icon(label):
    return next((kind for kind, pattern in _VISUAL_SUBJECTS if pattern.search(label)), "")


def _sentence_relations(sentence):
    """Only diagram explicit clauses and preserve the exact words at both ends."""
    sentence = _RELATION_CITATION.sub("", sentence)
    sentence = re.sub(r"\*{1,3}([^*\n]+?)\*{1,3}", r"\1", sentence).replace("`", "").strip()
    relations = []
    if _CONDITION.search(sentence):
        return relations
    start = 0
    for boundary in [*_CLAUSE_BREAK.finditer(sentence), None]:
        end = boundary.start() if boundary else len(sentence)
        raw = sentence[start:end]
        clause = raw.strip().rstrip(".!?").rstrip()
        offset = start + len(raw) - len(raw.lstrip())
        start = boundary.end() if boundary else end
        for pattern in _RELATION_CLAUSES:
            match = pattern.fullmatch(clause)
            if not match:
                continue
            source = match["source"]
            if _VAGUE_ACTOR.search(source) or _RELATION_QUALIFIER.search(clause):
                break
            target = match["target"]
            relations.append({
                "source": source, "source_icon": _subject_icon(source),
                "action": match["action"],
                "target": target, "target_icon": _subject_icon(target),
                "word": len(sentence[:offset + match.start("target")].split()),
            })
            break
        if len(relations) == 3:
            break
    return relations


def sentence_visuals(text):
    """Map each spoken sentence to a local visual with literal subject evidence."""
    text = str(text or "")
    ends = [match.end() for match in _SENTENCE_BOUNDARY.finditer(text)]
    if not ends or ends[-1] != len(text):
        ends.append(len(text))
    rows = []
    start = word = 0
    for end in ends:
        raw = text[start:end]
        sentence = raw.strip()
        start = end
        if not sentence:
            continue
        count = len(sentence.split())
        subjects = next((named for group in (_VISUAL_SUBJECTS, _WIDER_SUBJECTS) if (named := [
            (match.start(), kind, match.group()) for kind, pattern in group
            if (match := pattern.search(sentence))])), [])
        subject = min(subjects) if subjects else None
        rows.append({
            "text": sentence,
            "first_word": word,
            "word_count": count,
            "block": _sentence_block(sentence),
            "subject": {"icon": subject[1], "label": subject[2]} if subject else None,
            "relations": _sentence_relations(sentence),
        })
        word += count
    return rows

# --- M2-lite: chapter concept map; a link only where one course sentence names both ---------
_NAME = re.compile(r"\b(?:Microsoft\s+)?(?P<name>(?:[A-Z][\w-]*|[A-Z]{2,})(?:\s+(?:[A-Z][\w-]*|ID|AD|DS))*)")
_NOT_NAMES = {"Le", "La", "Les", "Un", "Une", "Des", "Ce", "Cette", "Ces", "Il", "Elle", "Ils", "Elles", "On",
              "Par", "Pour", "Sans", "Avec", "Dans", "Si", "Quand", "Lorsque", "Ensuite", "Enfin", "Puis",
              "Tout", "Toutes", "Tous", "Chaque", "Que", "Qui", "Mais", "Et", "Ou", "En", "Au", "Aux", "Du",
              "De", "Seuls", "Seul", "Certains", "Surtout", "Cela", "Voici", "Extrait", "Inconvénients",
              "Avantages", "Exemple", "Page", "Source", "The", "This", "For", "With", "If", "When", "Then",
              "Peux-tu", "As-tu", "Revenons", "Reprenons", "Non", "Oui", "Windows"}


def _names(sentence):
    found = []
    for match in _NAME.finditer(sentence):
        words = match.group("name").split()
        while words and words[0] in _NOT_NAMES:
            words.pop(0)  # "Sans Entra ID" -> "Entra ID"
        if words and words[0] == "Microsoft":
            words.pop(0)
        name = " ".join(words)
        if len(name) < 3:
            continue
        found.append(name)
    return found


def concept_map(text, max_nodes=6, max_links=6):
    """Named notions of the spoken chapter and the course sentences that link two of them.

    A node is a capitalised name said at least twice (products, services: Intune, Entra ID…).
    A link exists only when one sentence names both; that sentence, whole, is its proof.
    """
    units = [s for _a, _b, s in sentences(str(text or "")) if not s.rstrip().endswith("?")]
    counts, inside = {}, set()
    for sentence in units:
        for name in set(_names(sentence)):
            counts[name] = counts.get(name, 0) + 1
            if not sentence.lstrip().startswith(name) or len(name.split()) > 1 or name.isupper():
                inside.add(name)  # capitalised away from the sentence start: a real name, not "Vous"
    nodes = [n for n, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if c >= 2 and n in inside][:max_nodes]
    links, seen = [], set()
    for sentence in units:
        present = [n for n in nodes if n in _names(sentence)]
        for i, a in enumerate(present):
            for b in present[i + 1:]:
                pair = tuple(sorted((a, b)))
                if a != b and pair not in seen and len(links) < max_links:
                    seen.add(pair)
                    links.append({"a": a, "b": b, "sentence": _clean(sentence, 10_000)})
    linked = {n for link in links for n in (link["a"], link["b"])}
    return {"nodes": [n for n in nodes if n in linked], "links": links}


_META_SENTENCE = re.compile(r"(?i)^\s*(?:le|la|l['’]|les)\s*(?:diagramme|schéma|illustration|figure|tableau|image)\s+(?:suivante?s?|ci-dessous)"
                            r"|^\s*the\s+following\s+(?:diagram|figure|illustration|table)")


def mind_map(passages, max_branches=6):
    """Mind map built from the course itself (owner 2026-12-22: "des cartes un peu bizarres").

    Centre: the notion the course defines (else its section title). Branches, in this order:
    the questions the course uses as headings, each with the sentence that answers it; the
    names the course repeats, each with the sentence where the name is the subject; the other
    terms it defines; the roles it lists, as one branch. Every label and detail is course
    text, never generated. Returns None when the course gives fewer than three branches.
    """
    rows = [(int(str(p.get("page") or 1)), str(p.get("text") or "")) for p in passages or [] if p.get("text")]
    if not rows:
        return None
    text = " ".join(t for _p, t in rows)
    every = [(page, _clean(s, 10_000)) for page, t in rows for _a, _b, s in sentences(t)]
    found = [(page, s) for page, s in every
             if not s.endswith("?") and len(s.split()) >= 4 and not _META_SENTENCE.match(s)]
    blocks = [b for _page, t in rows for b in board_blocks(t)]
    definitions = [b for b in blocks if b["kind"] == "definition"]
    section = next((str(p.get("section") or "") for p in passages if p.get("section")), "")
    heading = re.sub(r"(?i)^\s*#*\s*(?:unité|unit|leçon|lesson|module|chapitre)\s+\d+\s*[—–:-]\s*", "", section).strip(" ?")
    centre = definitions[0]["term"] if definitions else heading
    if not centre:
        return None
    page_of = lambda sentence: next((page for page, s in every if s == sentence), rows[0][0])
    items, used, labels = [], set(d["sentence"] for d in definitions[:1]), {centre.casefold()}

    def add(label, detail):
        key = label.casefold()
        if not detail or key in labels or any(key in l or l in key for l in labels) or len(items) >= max_branches:
            return
        labels.add(key)
        used.add(detail)
        items.append({"label": label, "detail": detail, "page": page_of(detail)})

    seen = set()
    for index, (_page, sentence) in enumerate(every):
        if not sentence.endswith("?") or sentence in seen or len(sentence.split()) < 3:
            continue
        seen.add(sentence)
        label = re.sub(r"(?i)^\s*#*\s*(?:unité|unit)\s+\d+\s*[—–:-]\s*", "", sentence).rstrip(" ?")
        if label.casefold() == heading.casefold():
            continue
        answer = next((s for _p, s in found[0:] if s not in used and every.index((_p, s)) > index), "")
        add(label, answer)
    for name in concept_map(text, max_nodes=max_branches + 2)["nodes"]:
        naming = []
        for _p, s in found:
            match = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", s)
            if match and s not in used:
                defines = re.search(rf"\(\s*{re.escape(name)}\s*\)", s)  # "… mobiles (GAM) …"
                naming.append((-1 if defines else len(s[:match.start()].split()), s))
        if naming:
            add(name, min(naming, key=lambda pair: pair[0])[1])
    for block in definitions[1:]:
        add(block["term"], block["sentence"])
    roles = [b for b in blocks if b["kind"] == "role"]
    if len(roles) >= 2:
        add("Rôles", " · ".join(b["label"] for b in roles[:5]))
    if len(items) < 3:
        return None
    return {"kind": "diagram", "title": centre, "page": items[0]["page"], "items": items,
            "source": "course"}


# ---------------------------------------------------------------------------------------------
# Study map (owner, 23 Dec 04:24 UTC): « une vraie carte mentale qu'une personne peut prendre
# pour savoir ce qu'elle doit étudier étape par étape, avec des bons croquis, comme une
# cervelle ». The map is a study path: numbered steps in course order, each with its key
# idea, the notions to know (with the course sentence), an example when the course gives
# one, and the connections between notions across steps. Every text is course text.
# ---------------------------------------------------------------------------------------------
_HEADING_LINE = re.compile(r"^\s*#{1,6}\s*(?P<title>.+?)\s*$", re.M)
_UNIT_PREFIX = re.compile(r"(?i)^\s*#*\s*(?:unité|unit|leçon|lesson|module|chapitre|chapter)\s+\d+\s*[—–:.-]\s*")
_GENERIC_PART = re.compile(r"(?i)^(?:résumé|summary|introduction|conclusion|récapitulatif|vérification des connaissances|knowledge check)$")
_NOT_KEYWORDS = {"Vous", "You", "Appareils", "Entreprise", "Assistance", "Résumé", "Introduction", "Comprendre",
                 "Gestion", "Management", "Utilisez", "Use"}


def _keywords(names):
    kept = [n for n in names if n not in _NOT_KEYWORDS and n not in _NOT_NAMES
            and not (" " not in n and n.endswith("ez") and not n.isupper())]  # "Vérifiez", an instruction
    return [n for n in kept if not any(n != other and n in other for other in kept)]


def _short(sentence, limit=170):
    """A course sentence cut at a clause boundary, never mid-word."""
    text = _clean(sentence, 10_000)
    if len(text) <= limit:
        return text
    cut = max(text.rfind(mark, 0, limit) for mark in (", ", " ; ", " : ", " – "))
    if cut < limit * 0.5:
        cut = text.rfind(" ", 0, limit)
    return text[:cut].rstrip(" ,;:–") + "…"


def _group_title(title, text):
    title = _UNIT_PREFIX.sub("", str(title or "")).strip(" ?#")
    if title:
        return title
    heading = _HEADING_LINE.search(text)
    if heading:
        return _UNIT_PREFIX.sub("", heading.group("title")).strip(" ?#")
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    question = re.match(r"\s*([A-ZÀ-Ý][^.!?]{6,90}\?)", first)
    if question:
        return question.group(1).rstrip(" ?")  # "Que gère Intune ? Intune utilise…" -> "Que gère Intune"
    return (first if len(first) <= 90 else "")[:80].rstrip(" .:")


def _step_content(text, avoid):
    """Key idea, notions (label + course sentence), example and keywords of one step."""
    units = [_clean(s, 10_000) for _a, _b, s in sentences(text)]
    facts = [s for s in units if s.endswith((".", "!", "…")) and len(s.split()) >= 5 and not _META_SENTENCE.match(s)
             and not _UNIT_PREFIX.match(s) and not s.lstrip().startswith("#")]
    example = next((s for s in facts if _EXAMPLE.match(s)), "")
    plain = [s for s in facts if s != example]
    notions, labels, used_raw = [], set(avoid), set()

    def add(label, sentence):
        label = _UNIT_PREFIX.sub("", str(label or "")).strip(" ?:.#")
        key = label.casefold()
        if not label or not sentence or key in labels or len(label) > 70 or len(notions) >= 4:
            return
        if sentence not in facts or label in _NOT_NAMES or label.split()[0] in {"Comprendre", "Si", "Understand"}:
            return
        original = sentence
        # "Microsoft Entra inscrits : Microsoft Entra inscrits : pour …" -> the definition only
        sentence = re.sub(rf"^\s*{re.escape(label)}\s*:\s*", "", sentence).strip() or sentence
        if any(n["detail"] == _short(sentence) for n in notions):
            return
        labels.add(key)
        used_raw.add(original)
        notions.append({"label": label, "detail": _short(sentence)})

    for block in board_blocks(text):
        if block["kind"] == "definition":
            add(block["term"], block["sentence"])
    for index, sentence in enumerate(units):  # the course's own questions used as headings
        if sentence.endswith("?") and len(sentence.split()) >= 3:
            answer = next((s for s in units[index + 1:] if s in plain), "")
            add(sentence.rstrip(" ?"), answer)
    keywords = _keywords(concept_map(text, max_nodes=8)["nodes"] or [])
    for name in keywords:
        naming = [s for s in plain if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", s)]
        if naming:
            add(name, min(naming, key=lambda s: s.find(name)))
    for sentence in plain:  # a short course step still gets its main facts, named by their notion
        if len(notions) >= 2:
            break
        first = sentence.split()[0] if sentence.split() else ""
        named = [n for n in _names(sentence) if n.casefold() not in labels and n not in _NOT_NAMES
                 and (n != first or n.isupper() or " " in n)]
        if named:
            add(named[0], sentence)
    key = next((s for s in plain if s not in used_raw), plain[0] if plain else "")
    return {"key": _short(key, 200), "notions": notions, "example": _short(example, 200) if example else "",
            "keywords": keywords[:4]}


def _without_overlap(rows):
    """Indexed chunks repeat the end of the previous chunk; each sentence is kept once."""
    seen, kept = set(), []
    for page, text in rows:
        pieces = re.split(r"((?<=[.!?])\s+(?=[A-ZÀ-Ý«\"#(]))", text)
        out = []
        for index in range(0, len(pieces), 2):
            piece, gap = pieces[index], pieces[index + 1] if index + 1 < len(pieces) else ""
            key = " ".join(piece.split()).casefold()
            if len(key) > 25 and key in seen:
                continue
            seen.add(key)
            out.append(piece + gap)
        kept.append((page, "".join(out)))
    return [(page, text) for page, text in kept if text.strip()]


def _has_facts(text):
    return any(_clean(x, 10_000).endswith((".", "!")) and len(x.split()) >= 5 for _a, _b, x in sentences(text))


def study_map(passages, chapters=None, title="", max_steps=8):
    """A study path through the selected course text (see the block comment above)."""
    rows = _without_overlap(sorted(((int(str(p.get("page") or 1)), str(p.get("text") or "")) for p in passages or []
                                    if p.get("text")), key=lambda row: row[0]))
    if not rows:
        return None
    groups = []
    spans = [c for c in (chapters or []) if c.get("start")]
    for chapter in spans:
        text = "\n".join(t for page, t in rows if int(chapter["start"]) <= page <= int(chapter.get("end") or chapter["start"]))
        if text.strip():
            groups.append({"title": chapter.get("title") or "", "page": int(chapter["start"]), "text": text})
    if not groups:
        for page, text in rows:
            if groups and groups[-1]["page"] == page:
                groups[-1]["text"] += "\n" + text
            else:
                groups.append({"title": "", "page": page, "text": text})
    if not spans and 1 < len(groups) <= 3:
        # A short unit over two or three pages is one lesson: its own sections are the steps.
        groups = [{"title": "", "page": groups[0]["page"], "text": "\n".join(g["text"] for g in groups)}]

    def page_of(part, default):
        probe = " ".join(part.split())[:60]
        return next((page for page, text in rows if probe and probe in " ".join(text.split())), default)

    if len(groups) == 1:
        # One chapter: its own headings, else its paragraphs, are the steps.
        text, page = groups[0]["text"], groups[0]["page"]
        parts = [part for part in re.split(r"\n\s*\n|^(?=#{1,6}\s)", text, flags=re.M)
                 if len(part.split()) >= 12 and _has_facts(part)]
        if len(parts) < 4:
            # The course's own questions ("Que gère Intune ?") open its sections.
            cuts = [m.start() for m in re.finditer(r"(?:(?<=[.!?\n])|^)\s*[A-ZÀ-Ý][^.!?\n]{8,90}\?", text)]
            if len(cuts) >= 2:
                pieces = [text[a:b] for a, b in zip([0] + cuts, cuts + [len(text)])]
                questioned = [piece for piece in pieces if len(piece.split()) >= 12 and _has_facts(piece)]
                if len(questioned) > len(parts):
                    parts = questioned
        if len(parts) >= 2:
            groups = [{"title": "", "page": page_of(part, page), "text": part} for part in parts]
        else:
            # A single page of prose: its sentences, three by three, are the steps.
            said = [_clean(x, 10_000) for _a, _b, x in sentences(text)]
            said = [x for x in said if x.endswith((".", "!")) and len(x.split()) >= 5]
            if len(said) >= 4:
                size = max(2, -(-len(said) // 4))
                groups = [{"title": "", "page": page_of(said[i], page), "text": " ".join(said[i:i + size])}
                          for i in range(0, len(said), size)]
    if len(groups) > max_steps:
        size = -(-len(groups) // max_steps)
        merged = []
        for start in range(0, len(groups), size):
            chunk = groups[start:start + size]
            first = next((g for g in chunk if not _GENERIC_PART.match(_group_title(g["title"], g["text"]))), chunk[0])
            merged.append({"title": first["title"], "page": chunk[0]["page"],
                           "text": "\n".join(g["text"] for g in chunk),
                           "parts": [_group_title(g["title"], g["text"]) for g in chunk]})
        groups = merged
    heading = next((h for h in (_HEADING_LINE.search(t) for _p, t in rows[:3]) if h), None)
    filename_like = bool(re.fullmatch(r"[\w.-]+", str(title or "").strip()))
    if heading and (len(groups) <= 3 or filename_like):
        centre = _UNIT_PREFIX.sub("", heading.group("title")).strip(" ?#")
    else:
        centre = re.sub(r"\.(?:md|pdf|docx?|txt)$", "", _UNIT_PREFIX.sub("", str(title or "")), flags=re.I).strip(" ?")
    if not heading and filename_like:
        # "English-Solar-Earth-Page1-EN.pdf": the course's first title line names it better.
        opening = re.split(r"(?<=[.!?])\s", rows[0][1].strip(), maxsplit=1)[0]
        lead = re.match(r"\s*(.{8,80}?)\s*(?:\(Page[^)]*\)|$)", opening.split(" Le ")[0].split(" The ")[0])
        if lead and not lead.group(1).rstrip().endswith((".", "!")):
            centre = lead.group(1).strip(" —-:")
    centre = centre or _group_title("", rows[0][1])
    steps, avoid = [], {centre.casefold()}
    for number, group in enumerate(groups, 1):
        label = _group_title(group["title"], group["text"])
        if label.casefold().strip(" ?") == centre.casefold().strip(" ?"):
            label = ""  # the step is not named like the whole map
        content = _step_content(group["text"], avoid | {label.casefold()})
        if not label:
            named = [n["label"] for n in content["notions"] if n["label"] in content["keywords"]
                     or n["label"].isupper() or " " in n["label"]]
            words = content["key"].split()
            label = named[0] if named else " ".join(words[:6]).rstrip(",;:") + ("…" if len(words) > 6 else "")
        if not content["key"] and not content["notions"]:
            continue
        if any(label.casefold() == step["label"].casefold() for step in steps):
            label = f"{label} ({number})"
        avoid |= {n["label"].casefold() for n in content["notions"]}
        children = content["notions"]
        if group.get("parts") and len(group["parts"]) > 1:
            children = [{"label": part, "detail": ""} for part in group["parts"][1:]
                        if part and not _GENERIC_PART.match(part)][:5] + children[:2]
        unique = {}
        for child in children:
            key = child["label"].casefold()
            if key != label.casefold() and (key not in unique or (child["detail"] and not unique[key]["detail"])):
                unique[key] = child
        children = list(unique.values())
        steps.append({"step": len(steps) + 1, "label": label, "detail": content["key"], "page": group["page"],
                      "children": children, "example": content["example"], "keywords": content["keywords"]})
    if len(steps) < 2:
        return None
    whole = concept_map(" ".join(t for _p, t in rows), max_nodes=12, max_links=12)
    named = set(_keywords(whole["nodes"]))
    links = [{"a": link["a"], "b": link["b"], "detail": _short(link["sentence"], 160)}
             for link in whole["links"] if link["a"] in named and link["b"] in named][:6]
    return {"kind": "diagram", "layout": "study_map", "title": centre or steps[0]["label"],
            "page": steps[0]["page"], "items": steps, "connections": links, "source": "course"}
