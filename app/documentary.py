"""Versioned documentary evidence, independent from inference providers."""
import hashlib
import json
import re
from collections import Counter

SCHEMA_VERSION = 1
CATEGORIES = {"documented_fact", "interpretation", "inference", "additional_knowledge"}
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
ACRONYM = re.compile(r"(?P<label>[\wÀ-ÿ’' -]{4,80})\s*\((?P<code>[A-Z][A-Z0-9-]{1,8})\)")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def semantic_blocks(text, limit=1500):
    """Keep paragraphs, headings and sentence boundaries where available."""
    for paragraph in re.split(r"\n\s*\n|(?m:\n(?=#{1,6}\s))", text):
        paragraph = paragraph.strip()
        if len(paragraph) <= limit:
            if paragraph:
                yield paragraph
            continue
        current = ""
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            if current and len(current) + len(sentence) + 1 > limit:
                yield current
                current = ""
            current = f"{current} {sentence}".strip()
        if current:
            yield current


def evidence_record(document_id, revision, page, text, *, kind="text", locator=None, method="legacy_text", language=None):
    location = {"page": page, **(locator or {})}
    digest = fingerprint([kind, text, language])
    return {"id": fingerprint([document_id, kind, location, digest]), "document_id": document_id,
            "revision": revision, "kind": kind, "locator": location, "text": text,
            "fingerprint": digest, "method": method, "language": language, "translations": {}}


_RELATION = re.compile(
    r"^(?P<subject>[\wÀ-ÿ’' ()-]{3,100}?)\s+"
    r"(?P<verb>applique|protège|gère|transmet|reçoit|requires|protects|manages|sends)\s+"
    r"(?P<object>[^.!?]{3,140})[.!?]$", re.IGNORECASE,
)


def documented_statements(evidence):
    claims, relations = {}, []
    for item in evidence:
        if item["kind"] != "text" or item["method"] == "ocr_page":
            continue
        for sentence in re.findall(r"(?:^|(?<=[.!?]\s))[^.!?\n]{30,260}[.!?](?=\s|$)", item["text"]):
            sentence = sentence.strip()
            key = fingerprint(sentence)
            if key in claims:
                claims[key]["evidence_ids"].append(item["id"])
                continue
            claims[key] = {"id": key, "category": "documented_fact", "text": sentence,
                           "source_quote": sentence, "evidence_ids": [item["id"]],
                           "confidence": {"level": "quoted", "reason": "verbatim_source_not_independently_verified"}}
            match = _RELATION.fullmatch(sentence)
            if match and not re.search(r"\b(?:ne|not|peut|pourrait|may|might|ou|or)\b", sentence, re.I):
                relations.append({"from": match["subject"], "verb": match["verb"],
                                  "to": match["object"].strip(), "claim_id": key,
                                  "evidence_ids": [item["id"]], "direction": "from_to",
                                  "confidence": {"level": "candidate", "reason": "explicit_subject_verb_object"}})
    return list(claims.values()), relations


def compile_dossier(document_id, revision, chapter, pages, *, tables=(), figures=()):
    start, end = chapter["start"], chapter["end"]
    evidence, missing, definitions, inventory = [], [], [], []
    objectives, prerequisites, examples, sections = [], [], [], []
    for number in range(start, end + 1):
        page = pages.get(number) or {}
        blocks = list(semantic_blocks(page.get("text", "")))
        inventory.append({"page": number, "status": "text" if blocks else "unreadable",
                          "method": page.get("method", "unavailable")})
        if not blocks:
            missing.append({"page": number, "reason": "no_readable_text"})
        for index, block in enumerate(blocks):
            loc = {"block": index, **({"url": page["url"]} if page.get("url") else {})}
            item = evidence_record(document_id, revision, number, block, locator=loc,
                                   method=page.get("method", "legacy_text"), language=page.get("language"))
            evidence.append(item)
            for raw_line in block.splitlines():
                line = raw_line.strip()
                target = None
                if re.match(r"^(objectif|objectives?|à la fin|by the end)", line, re.I):
                    target = objectives
                elif re.match(r"^(prérequis|prerequisites?)", line, re.I):
                    target = prerequisites
                elif re.match(r"^(par exemple|for example)", line, re.I):
                    target = examples
                elif line.startswith("#"):
                    target, line = sections, line.lstrip("# ").strip()
                if target is not None:
                    target.append({"text": line, "evidence_ids": [item["id"]]})
            for match in ACRONYM.finditer(block):
                definitions.append({"label": match["label"].strip(), "acronym": match["code"],
                                    "evidence_ids": [item["id"]]})
        for index, block in enumerate(semantic_blocks(page.get("ocr_text", ""))):
            if " ".join(block.split()).casefold() in " ".join(page.get("text", "").split()).casefold():
                continue
            item = evidence_record(document_id, revision, number, block, locator={"ocr_block": index},
                                   method="ocr_page", language=page.get("language"))
            item["confidence"] = {"level": "limited", "reason": "ocr_text_unverified_against_image"}
            evidence.append(item)
    chapter_tables = [t for t in tables if start <= t["page"] <= end]
    for index, table in enumerate(chapter_tables):
        for row_index, row in enumerate(table["rows"]):
            for column_index, cell in enumerate(row):
                evidence.append(evidence_record(document_id, revision, table["page"], cell, kind="table_cell",
                                                method="pdf_text_layout",
                                                locator={"table": index, "row": row_index, "column": column_index}))
    chapter_figures = [f for f in figures if start <= f["page"] <= end]
    for figure in chapter_figures:
        item = evidence_record(document_id, revision, figure["page"], figure.get("caption", ""), kind="figure",
                               locator={"figure": figure["index"]}, method="figure_inventory")
        item["confidence"] = {"level": "limited", "reason": "caption_only_visual_meaning_unverified"}
        evidence.append(item)
    claims, relations = documented_statements(evidence)
    return {"schema_version": SCHEMA_VERSION, "document_id": document_id, "revision": revision,
            "chapter": chapter, "page_inventory": inventory, "evidence": evidence, "missing": missing,
            "definitions": definitions, "concepts": definitions, "objectives": objectives,
            "prerequisites": prerequisites, "sections": sections, "examples": examples,
            "mechanisms": [], "relations": relations, "contradictions": [], "claims": claims,
            "tables": chapter_tables, "figures": chapter_figures, "charts": [], "diagrams": [],
            "limitations": ["semantic_claims_and_visual_relationships_require_validation"]}


def validate_claim(claim, evidence, revision):
    if claim.get("category") not in CATEGORIES:
        return False, "invalid_category"
    if claim["category"] == "additional_knowledge":
        return bool(claim.get("label")), "additional_knowledge_requires_label"
    ids = claim.get("evidence_ids") or []
    index = {item["id"]: item for item in evidence if item["revision"] == revision}
    if not ids or not all(identifier in index for identifier in ids):
        return False, "invalid_or_stale_evidence"
    if claim["category"] == "documented_fact":
        quote = " ".join(str(claim.get("source_quote", "")).casefold().split())
        assertion = " ".join(str(claim.get("text", "")).casefold().split())
        if not quote or quote != assertion:
            return False, "unverified_paraphrase"
        if not any(quote in " ".join(index[i]["text"].casefold().split()) for i in ids):
            return False, "quote_not_supported"
    if claim["category"] == "inference" and not claim.get("reason"):
        return False, "inference_requires_reason"
    return True, "evidence_resolved"


def retrieve(evidence, query, *, semantic_scores=None, limit=8):
    terms = Counter(WORDS.findall(query.casefold()))
    if not terms:
        return []
    lexical = []
    for item in evidence:
        words = Counter(WORDS.findall(item["text"].casefold()))
        score = sum(min(words[term], 3) * count for term, count in terms.items())
        if score:
            lexical.append((score, item["id"]))
    lexical.sort(key=lambda pair: (-pair[0], pair[1]))
    ids = {item["id"] for item in evidence}
    semantic = sorted(((score, identifier) for identifier, score in (semantic_scores or {}).items()
                       if identifier in ids and score > 0), key=lambda pair: (-pair[0], pair[1]))
    fused = Counter()
    for ranking in (lexical, semantic):
        for rank, (_, identifier) in enumerate(ranking, 1):
            fused[identifier] += 1 / (40 + rank)
    by_id = {item["id"]: item for item in evidence}
    return [by_id[identifier] for identifier, _ in fused.most_common(limit)]


def retrieve_hybrid(evidence, query, *, embeddings=None, embed_query=None, limit=8):
    """Fuse lexical search with a revision-scoped embedding index supplied by the caller."""
    import math

    scores = {}
    if embeddings and embed_query:
        vector = embed_query(query)
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            for item in evidence:
                indexed = embeddings.get(item["id"])
                if not indexed or indexed["fingerprint"] != item["fingerprint"]:
                    continue
                target = indexed["vector"]
                length = math.sqrt(sum(value * value for value in target))
                if len(vector) == len(target) and length:
                    scores[item["id"]] = sum(a * b for a, b in zip(vector, target)) / (norm * length)
    return retrieve(evidence, query, semantic_scores=scores, limit=limit)
