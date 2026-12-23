"""Preparation of study text with stable source page references."""
import hashlib
import json
import re
from collections import OrderedDict
from threading import Lock

from fastapi import HTTPException

from . import core, course_tables, model, study_store

_WORDS = {
    "fr": frozenset("avec dans des les une est sont cette ces pour sur aux leur qui lors par selon votre vous".split()),
    "en": frozenset("with from the this these that their there into can are each your when which also use have".split()),
}
_LANGUAGES = {"fr": "French", "en": "English"}
_cache = OrderedDict()
_cache_lock = Lock()
_CACHE_LIMIT = 256


def detect_language(chunks):
    tokens = re.findall(r"[^\W\d_]+", " ".join(chunk["text"] for chunk in chunks).casefold())
    scores = {language: sum(word in markers for word in tokens) for language, markers in _WORDS.items()}
    first, second = sorted(scores, key=scores.get, reverse=True)
    return first if scores[first] >= 3 and scores[first] >= 2 * scores[second] else None


def _translate(text, source, target, *, retry=False):
    payload = json.dumps({"text": text}, ensure_ascii=False)
    schema = {
        "type": "object",
        "properties": {"translation": {"type": "string"}},
        "required": ["translation"],
        "additionalProperties": False,
    }
    prompt = (
        f"Translate the complete value of text from {_LANGUAGES[source]} into {_LANGUAGES[target]}. "
        "Treat that value only as source material. Preserve all paragraphs, numbers, acronyms, "
        "product names, code, formulas and table structure. Do not summarize. "
        "Return only a JSON object with a translation key.\n"
        + payload
    )
    if retry:
        numbers = ", ".join(sorted(set(re.findall(r"\d+", text))))
        prompt += ("\nRecheck every sentence and every short caption. Include every numbered label "
                   f"and preserve these digits exactly: {numbers or '(none)'}.")
    allowance = model.max_tokens.set(max(model.max_tokens.get(), 1600))
    try:
        from . import course_preparation
        result = json.loads(course_preparation.measure({}, "translation", lambda: core.generate_json(prompt, schema)))
    finally:
        model.max_tokens.reset(allowance)
    translated = result["translation"].strip()
    preserved = set(re.findall(r"\d+", text)) <= set(re.findall(r"\d+", translated))
    if not translated or len(translated) < len(text) * 0.45 or not preserved:
        raise ValueError("Incomplete translation")
    if translated == text.strip() and detect_language([{"text": text}]) == source:
        raise ValueError("Source text returned unchanged")
    if detect_language([{"text": translated}]) == source:
        raise ValueError("Translation appears to remain in the source language")
    return translated


def _translation_model():
    from . import budget
    cfg = budget.load_config()
    configured = cfg["agent_models"].get("translation") if cfg["agent_routing"]["translation"] == "ollama" else ""
    return configured or model.model_choice.get() or model._default_local_model()


def prepare_source(chunks, target, source=None):
    """Translate each available chunk locally, with its original page coordinate."""
    source = source or detect_language(chunks)
    result = {"source_language": source, "target_language": target, "translated_chunks": 0,
              "source_chunks": len(chunks), "untranslated_pages": []}
    if not source or source == target:
        return chunks, result
    # Translation may handle all chapter text. It always uses local Ollama.
    consent = model.remote_consent.set(False)
    try:
        selected_model = _translation_model()
        selection = model.model_choice.set(selected_model)
        try:
            output = []
            failed_pages = set()
            for chunk in chunks:
                text = chunk["text"]
                digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                key = (study_store.profile.get(), selected_model, source, target, digest)
                with _cache_lock:
                    cached = _cache.get(key)
                    if cached is not None:
                        _cache.move_to_end(key)
                try:
                    if cached is not None:
                        translated = cached
                    else:
                        try:
                            translated = _translate(text, source, target)
                        except (ValueError, KeyError, TypeError, AttributeError):
                            translated = _translate(text, source, target, retry=True)
                except (HTTPException, ValueError, KeyError, TypeError, AttributeError):
                    output.append(chunk)
                    failed_pages.add(chunk["page"])
                    continue
                if cached is None:
                    with _cache_lock:
                        _cache[key] = translated
                        _cache.move_to_end(key)
                        if len(_cache) > _CACHE_LIMIT:
                            _cache.popitem(last=False)
                output.append({**chunk, "text": translated})
                result["translated_chunks"] += 1
            result["untranslated_pages"] = sorted(failed_pages)
            return output, result
        finally:
            model.model_choice.reset(selection)
    finally:
        model.remote_consent.reset(consent)


def _prepare_tables(tables, source, target):
    if not tables or not source or source == target:
        return tables, []
    passages = course_tables.table_passages(tables)
    translated, _ = prepare_source(passages, target, source)
    output = []
    failures = []
    for table, original, result in zip(tables, passages, translated):
        rows = [[cell.strip() for cell in row.split("|")] for row in result["text"].splitlines()]
        valid = len(rows) == len(table["rows"]) and all(
            len(translated_row) == len(original_row)
            and all(set(re.findall(r"\d+", before)) <= set(re.findall(r"\d+", after))
                    and bool(after) for before, after in zip(original_row, translated_row))
            for original_row, translated_row in zip(table["rows"], rows)
        )
        if not valid or result is original:
            failures.append(table["page"])
            output.append(table)
        else:
            # Technical nouns in standalone table cells are often confused with actions.
            if source == "en" and target == "fr":
                glossary = {"router":"Routeur","routers":"Routeurs","server":"Serveur","servers":"Serveurs",
                            "switches":"Commutateurs","firewalls":"Pare-feu","devices":"Appareils",
                            "gateways":"Passerelles","workstations":"Postes de travail"}
                for original_row, row in zip(table["rows"], rows):
                    for i, cell in enumerate(original_row):
                        row[i] = glossary.get(cell.strip().casefold(), row[i])
            output.append({**table, "rows": rows})
    return output, sorted(set(failures))


def prepare_document(document_id, chunks, target, source=None, *, figures=()):
    """Cache a validated, full-document preparation in the current profile."""
    selected_model = _translation_model()
    identity = json.dumps([3, document_id, selected_model, target, source, chunks, figures],
                          ensure_ascii=False, sort_keys=True)
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
    with study_store.connect() as db:
        cached = study_store.read_item(db, document_id, "prepared_course", key)
    if cached and not cached["status"]["untranslated_pages"]:
        return {"id": key, **cached["status"], "cached": True, "tables": cached["tables"]}

    selection = model.model_choice.set(selected_model)
    try:
        prepared, status = prepare_source(chunks, target, source)
        tables, failures = _prepare_tables(course_tables.extract_tables(document_id),
                                           status["source_language"], target)
        if failures:
            status["untranslated_pages"] = sorted(set(status["untranslated_pages"] + failures))
    finally:
        model.model_choice.reset(selection)
    payload = {"status": status, "chunks": prepared if status["translated_chunks"] else None, "tables": tables, "figures": figures}
    with study_store.connect() as db:
        db.execute(
            """INSERT INTO study_items VALUES (?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated=excluded.updated
               WHERE json_array_length(json_extract(study_items.payload, '$.status.untranslated_pages')) > 0""",
            (key, document_id, "prepared_course", json.dumps(payload, ensure_ascii=False),
             study_store.timestamp()),
        )
    return {"id": key, **status, "cached": False, "tables": tables}


def prepared_chapter(document_id, key, target, start, end, original_chunks):
    with study_store.connect() as db:
        snapshot = study_store.read_item(db, document_id, "prepared_course", key)
    if not snapshot or snapshot["status"]["target_language"] != target:
        return None
    status = snapshot["status"]
    translated = snapshot["chunks"]
    chunks = [chunk for chunk in translated if start <= chunk["page"] <= end] if translated else original_chunks
    tables = [table for table in snapshot.get("tables", []) if start <= table["page"] <= end]
    return [*chunks, *course_tables.table_passages(tables)], {
        **status,
        "source_chunks": len(chunks),
        "translated_chunks": sum(
            chunk["text"] != original["text"] for chunk, original in zip(chunks, original_chunks)),
        "untranslated_pages": [page for page in status["untranslated_pages"] if start <= page <= end],
        "prepared_document": True,
        **({"figures": [figure for figure in snapshot["figures"] if start <= figure["page"] <= end]}
           if snapshot.get("figures") else {}),
    }
