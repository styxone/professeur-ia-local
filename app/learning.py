"""Interactive learning routes. Answer keys remain in SQLite until submission."""
import contextvars
import hashlib
import json
import os
import queue as queue_module
import random
import traceback
from pathlib import Path
import threading
import uuid
from time import perf_counter
import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

from . import pedagogy_kb, resource_manager
from . import agents, course_preparation, course_source, credentials, core, diagnostics, gemini_live, image_gen, learn_import, media, model, pedagogy, progressive_delivery, storage, study_store as store, web_study
from . import learner_dialogue as ldialogue, learner_state as lstate, learner_transitions as ltransitions

router = APIRouter(prefix="/study")

# Round 6 AUD-FINAL-01/02: request identity, supersession and cancellation.
# A newer learner-facing request for the same profile/document/session/unit
# supersedes older in-flight work so obsolete content can never be displayed,
# spoken, persisted or applied to the whiteboard.
_REQUEST_LOCK = threading.Lock()
_ACTIVE_REQUESTS: dict[tuple, tuple[int, str]] = {}
_CANCELLED_REQUESTS: set[str] = set()
_REQUEST_SEQ = 0
_MAX_CANCELLED_IDS = 512
_PENDING_PLAYBACK: dict[tuple, list[dict]] = {}

# Round 8 Loop 1: a conversational question that is streamed to the learner emits
# each sentence as soon as that *prefix* has passed the deterministic adaptive
# guard, so the first usable sentence can be spoken before the whole answer ends.
_EARLY_SENTENCE_EMITTER: contextvars.ContextVar = contextvars.ContextVar(
    "learner_early_sentence_emitter", default=None)


def _start_voice_prewarm(language):
    """Open the authorized online voice path while the answer is generated.

    The warm-up audio is discarded and never played or counted as an answer; the
    Edge voice consent is checked first so no unauthorised outbound call happens.
    """
    def prewarm():
        try:
            if os.getenv("PROFESSEUR_VOICE_PREWARM", "1") != "1":
                return
            from . import remote_tts, voice_consent
            if not voice_consent.is_authorized("edge"):
                if os.getenv("PROFESSEUR_DEBUG_STREAM") == "1":
                    print("PREWARM_SKIPPED_NO_CONSENT", language, flush=True)
                return
            started = __import__("time").perf_counter()
            remote_tts.warm_edge_voice(language)
            if os.getenv("PROFESSEUR_DEBUG_STREAM") == "1":
                print("PREWARM_DONE", language, round((__import__("time").perf_counter() - started) * 1000, 1),
                      flush=True)
        except Exception as exc:  # noqa: BLE001
            if os.getenv("PROFESSEUR_DEBUG_STREAM") == "1":
                print("PREWARM_ERROR", language, type(exc).__name__, str(exc)[:120], flush=True)

    context = contextvars.copy_context()
    threading.Thread(target=context.run, args=(prewarm,), name="voice-prewarm", daemon=True).start()


def _apply_playback_event(target: dict, event: str, elapsed_ms: int | None = None) -> dict:
    delivery = target.setdefault("delivery", _delivery_state("transmitted", target.get("request_id", "")))
    lifecycle = delivery.setdefault("lifecycle", {})
    defaults = _delivery_state(delivery.get("status", "transmitted"), target.get("request_id", ""))["lifecycle"]
    for key, value in defaults.items():
        lifecycle.setdefault(key, value)
    lifecycle[event] = True
    lifecycle["playback_source"] = "client"
    if event in {"playback_started", "playback_completed"}:
        delivery["audio_heard"] = True
        lifecycle["audio_heard"] = True
    if event == "playback_started":
        delivery["playback_status"] = "playing"
    elif event == "playback_completed":
        delivery["playback_status"] = "completed"
    elif event == "playback_interrupted":
        delivery["playback_status"] = "interrupted"
    elif event == "playback_cancelled":
        delivery["playback_status"] = "cancelled"
    elif event == "queued":
        delivery["playback_status"] = "queued"
    performance = target.setdefault("performance", {})
    if event in {"playback_started", "playback_completed"}:
        performance["audio_heard"] = True
        if elapsed_ms is not None and performance.get("first_audio_ms") is None:
            performance["first_audio_ms"] = elapsed_ms
    return delivery


def _flush_pending_playback(target: dict, document_id: str, session: str | None, request_id: str) -> None:
    if not session:
        return
    with _REQUEST_LOCK:
        events = _PENDING_PLAYBACK.pop((document_id, session, request_id), [])
    for item in events:
        _apply_playback_event(target, item.get("event", ""), item.get("elapsed_ms"))


def _request_scope(q, session_key: str, learner_unit: str, profile_key: str | None) -> tuple:
    return (profile_key or "", q.document_id, session_key or "", learner_unit)


def _claim_request(scope: tuple, request_id: str) -> int:
    global _REQUEST_SEQ
    with _REQUEST_LOCK:
        _REQUEST_SEQ += 1
        token = _REQUEST_SEQ
        _ACTIVE_REQUESTS[scope] = (token, request_id)
        _CANCELLED_REQUESTS.discard(request_id)
    try:
        model.reset_request_cancel(request_id)
    except Exception:
        pass
    return token


def _release_request(scope: tuple | None, token: int | None, request_id: str) -> None:
    if scope is None or token is None:
        return
    with _REQUEST_LOCK:
        current = _ACTIVE_REQUESTS.get(scope)
        if current and current[0] == token and current[1] == request_id:
            _ACTIVE_REQUESTS.pop(scope, None)


def _request_is_current(scope: tuple | None, token: int | None, request_id: str) -> bool:
    if scope is None or token is None:
        return True
    with _REQUEST_LOCK:
        if request_id in _CANCELLED_REQUESTS:
            return False
        current = _ACTIVE_REQUESTS.get(scope)
    return bool(current and current[0] == token and current[1] == request_id)


# CL-R8-15: on the live progressive path the end-of-chapter quiz is prepared AFTER the
# `complete` event (as a follow-up job), so it never delays the end of the lesson.
_DEFERRED_QUIZ: "contextvars.ContextVar[dict | None]" = contextvars.ContextVar("deferred_quiz", default=None)


def _mark_request_cancelled(request_id: str) -> int:
    if not request_id:
        return 0
    with _REQUEST_LOCK:
        _CANCELLED_REQUESTS.add(request_id)
        if len(_CANCELLED_REQUESTS) > _MAX_CANCELLED_IDS:
            for old in list(_CANCELLED_REQUESTS)[: len(_CANCELLED_REQUESTS) - _MAX_CANCELLED_IDS]:
                _CANCELLED_REQUESTS.discard(old)
    aborted = 0
    try:
        aborted = int(model.cancel_request(request_id) or 0)
    except Exception:
        pass
    return aborted


def _request_cancelled(request_id: str) -> bool:
    if not request_id:
        return False
    with _REQUEST_LOCK:
        return request_id in _CANCELLED_REQUESTS


def _delivery_state(status: str, request_id: str, *, validated: bool = True,
                    audio_heard: bool = False) -> dict:
    """Explicit delivery/playback lifecycle; transmission is never playback."""
    delivered = status == "transmitted"
    return {
        "status": status,
        "request_id": request_id,
        "validated": bool(validated),
        "audio_heard": bool(audio_heard),
        "lifecycle": {
            "generated": True,
            "validated": bool(validated),
            "transmitted": delivered,
            "queued": False,
            "playback_started": False,
            "playback_completed": False,
            "playback_interrupted": False,
            "playback_cancelled": False,
            "audio_heard": bool(audio_heard),
            "playback_source": "server_not_client_reported",
            "comprehension": "not_measured",
        },
    }


class StudyRequest(BaseModel):
    document_id: str
    language: Literal["fr", "en"] = "fr"
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"


class ChapterRange(BaseModel):
    start: int = Field(ge=1)
    end: int = Field(ge=1)


def chapter_chunks(chunks, chapter):
    selected = [chunk for chunk in chunks if chapter.start <= chunk["page"] <= chapter.end]
    if not selected:
        raise HTTPException(422, "Ce chapitre ne contient pas de texte exploitable.")
    return selected


def _restore_hidden_pending(state, hidden):
    """Put back a check question that was hidden because the learner had not heard it yet."""
    if hidden and not state.pending_question:
        state.pending_question, state.pending_question_id, state.attempt_count = hidden


class TutorRequest(StudyRequest):
    session: str | None = Field(default=None, max_length=32)
    request_id: str | None = Field(default=None, max_length=64)
    question: str = Field(min_length=1, max_length=4000)
    mode: Literal["question", "lesson", "next", "summary", "mindmap"] = "question"
    source_mode: Literal["source", "ai"] = "source"
    visual: bool = False
    illustration: bool = False
    generate_image: bool = False
    conversational: bool = False
    stream: bool = False
    web_fallback: bool = False
    prepare_quiz: bool = False
    source_language: Literal["fr", "en"] | None = None
    prepared_source_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    prepare_only: bool = False
    # False when the learner interrupts a lesson before its check question was spoken
    # (owner video 6: "pour revenir à ma question en attente…" for a question never heard).
    pending_heard: bool | None = None
    prepared_lesson_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    chapter: ChapterRange | None = None
    pages: list[int] = Field(default_factory=list, max_length=15)
    summary_length: Literal["short", "standard", "detailed"] = "standard"
    summary_focus: Literal["beginner", "exam"] | None = None


class CancelTutorRequest(BaseModel):
    request_id: str = Field(min_length=1, max_length=64)


class PlaybackEventRequest(BaseModel):
    document_id: str
    session: str | None = Field(default=None, max_length=32)
    request_id: str = Field(min_length=1, max_length=64)
    event: Literal["queued", "playback_started", "playback_completed",
                   "playback_interrupted", "playback_cancelled"]
    clip_index: int = Field(default=0, ge=0)
    total_clips: int = Field(default=0, ge=0)
    elapsed_ms: int | None = Field(default=None, ge=0)


class NoteRequest(BaseModel):
    document_id: str
    id: str | None = Field(default=None, max_length=32)
    title: str = Field(default="", max_length=240)
    content: str = Field(default="", max_length=40000)
    template: str = Field(default="", max_length=60)


class MaskBox(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)
    label: str = Field(default="", max_length=120)


class ManualCardRequest(BaseModel):
    document_id: str
    question: str = Field(min_length=2, max_length=800)
    answer: str = Field(min_length=1, max_length=1200)
    page: int = Field(default=1, ge=1)
    deck: str = Field(default="", max_length=120)
    figure_index: int | None = Field(default=None, ge=0)
    masks: list[MaskBox] = Field(default_factory=list, max_length=25)


class ActivityRequest(StudyRequest):
    count: int = Field(default=5, ge=1, le=15)
    exam: bool = False
    chapter: ChapterRange | None = None
    pages: list[int] | None = None


class Choice(BaseModel):
    question: str = Field(min_length=3, max_length=800)
    correct_answer: str = Field(min_length=1, max_length=400)
    distractors: list[str] = Field(min_length=2, max_length=3)
    explanation: str = Field(min_length=3, max_length=1200)
    page: int

    @field_validator("distractors")
    @classmethod
    def distinct(cls, options):
        if any(not value.strip() or len(value) > 400 for value in options):
            raise ValueError("Option invalide")
        if len({value.strip().casefold() for value in options}) != len(options):
            raise ValueError("Options en double")
        return options


class Card(BaseModel):
    question: str = Field(min_length=3, max_length=800)
    answer: str = Field(min_length=1, max_length=1200)
    page: int


class Submission(BaseModel):
    # one answer per question: an option index, a list of indices (several answers, order,
    # matching) or a short written answer (Agent 5)
    answers: list[int | list[int] | str] = Field(min_length=1, max_length=15)


class Review(BaseModel):
    rating: Literal["again", "hard", "good", "easy"]


def materials(chunks, limit=5):
    tables = [chunk for chunk in chunks if chunk.get("source_kind") == "table"]
    if tables and limit > 1:
        prose = [chunk for chunk in chunks if chunk.get("source_kind") != "table"]
        table_samples = tables[:min(len(tables), max(1, limit // 2))]
        return sorted([*materials(prose, limit - len(table_samples)), *table_samples], key=lambda chunk: chunk["page"])
    return [chunks[i * len(chunks) // min(limit, len(chunks))]
            for i in range(min(limit, len(chunks)))]


def prompt_for(request, task, passages, learner=None, course_outline=None):
    header = pedagogy.core_teacher_header(request.language, request.level)
    payload = {"extraits": passages, "échange": learner}
    if course_outline:
        payload["plan_complet_du_cours"] = course_outline
    note = (
        "Rely on the course outline and the excerpts below to explain clearly, and cite [Page N] references.\n"
        if request.language == "en" else
        "Appuie-toi sur le plan du cours et les extraits ci-dessous pour expliquer clairement, et cite les références [Page N].\n"
    )
    return (
        f"{header} {task}\n"
        + note
        + json.dumps(payload, ensure_ascii=False)
    )


def public_quiz(item):
    from . import evaluation_agent
    return [evaluation_agent.public(row) for row in item["questions"]]


def direct_spoken_answer(raw):
    answer = raw.partition("[[EXERCICE]]")[0].strip()
    answer = agents.strip_internal_pedagogy_markers(answer)
    answer = re.sub(r"\*\*|__|`", "", answer).strip()
    parts = re.split(r"(?<=[.!?])\s+|\n+", answer, maxsplit=1)
    if len(parts) == 2 and re.match(
        r"^(?:ah[ ,!]+)?(?:(?:eh )?bien[ ,!]+)?(?:je (?:vous |t[’'])?(?:ai |avais )?"
        r"(?:compris|reconnu|comprends) que (?:ta|votre|la) question|"
        r"si j[’']ai bien compris|(?:ta|votre) question (?:est|était))\b",
        parts[0], re.IGNORECASE,
    ):
        answer = parts[1].strip()
    return answer[:1400]


CONVERSATIONAL_TASK = (
    "Tu es un professeur chaleureux dans une conversation vocale en direct. Réponds de façon fluide, naturelle et directe en 2 à 3 phrases claires (style oral, sans lourdeur). "
    "Commence directement par le contenu utile, sans répéter la question ni utiliser de Markdown, de titres, de listes, de guillemets superflus ou d’exercices. "
    "Si la question vient d’une dictée vocale contenant une légère erreur phonétique, interprète-la simplement dans le thème du cours fourni et réponds directement sans jamais commenter la dictée ni refuser de répondre. "
    "Si l’élève te salue, réponds brièvement avec cordialité et propose tout de suite d’aborder le sujet principal du support. "
    "Si l’élève dit « non », « pas de question », « oui », « continue », « poursuis », « tu n’as pas fini » ou demande de développer, poursuis immédiatement la suite logique du cours avec de nouvelles informations, sans t’arrêter et sans jamais répéter ce que tu viens de dire. "
    "Ne réponds jamais uniquement par « Qu’est-ce que tu veux savoir ? » et ne répète jamais une réponse déjà présente dans l’historique. "
    "Si l’élève demande une reformulation, explique autrement avec un exemple concret."
)


def _course_units(document_id):
    for item in store.items(document_id, "source"):
        source = item["payload"]
        if source.get("units"):
            return source["units"]
    return []


def _course_outline(document_id, doc, question="", max_chars=2600):
    """Build a compact full-course syllabus so the tutor sees the entire course, not just the active page."""
    units = _course_units(document_id)
    total_pages = doc.get("pages", 0) or len({c["page"] for c in doc["chunks"]})
    entries = []
    if units:
        for idx, unit in enumerate(units, 1):
            title = (unit.get("title") or "").strip()
            if title:
                entries.append((idx, title))
    else:
        seen = set()
        for chunk in doc["chunks"]:
            p = chunk["page"]
            if p in seen:
                continue
            seen.add(p)
            first_line = next((ln.strip() for ln in chunk["text"].splitlines() if ln.strip()), "")
            if first_line:
                entries.append((p, first_line[:95]))
    if not entries:
        return ""
    header = f"Cours complet : {doc.get('name', 'Support')} ({total_pages} pages/unités)."
    q_tokens = set(core.tokens(question)) if question else set()
    matched = []
    if q_tokens:
        scored = []
        for p, title in entries:
            hits = sum(1 for tok in core.tokens(title) if tok in q_tokens)
            if hits:
                scored.append((hits, p, title))
        scored.sort(key=lambda x: (-x[0], x[1]))
        matched = [(p, title) for _, p, title in scored[:12]]
    lines = [header]
    if matched:
        lines.append("Unités correspondant directement à la question : " + " | ".join(f"[Page {p}] {t}" for p, t in matched))
    if len(entries) <= 45:
        overview = [f"[Page {p}] {t}" for p, t in entries]
    else:
        # Spread evenly across all modules/units of large Microsoft Learn courses (e.g. 277 units)
        step = max(1, len(entries) // 36)
        sampled = entries[::step]
        if entries[-1] not in sampled:
            sampled.append(entries[-1])
        overview = [f"[Page {p}] {t}" for p, t in sampled]
    lines.append("Plan global du cours : " + " | ".join(overview))
    return "\n".join(lines)[:max_chars]


CURRENT_PAGE_INTENT = re.compile(
    r"\b(?:cette page|page actuelle|page affich[eé]e|ici|ce paragraphe|cet [eé]cran|this page|current page)\b",
    re.IGNORECASE,
)

LESSON_SOURCE_REFUSAL = re.compile(
    r"\b(?:je n[’']ai pas acc[eè]s|je ne peux pas (?:acc[eé]der|consulter|ouvrir|lire|reproduire|traduire)"
    r"|i (?:can(?:not|['’]t) (?:access|open|read|reproduce|translate)|do not have access))"
    r"[^.!?\n]{0,160}\b(?:document\w*|extraits?|contenu|cours|source\w*|file\w*|text\w*|course)\b"
    r"|\b(?:merci de|veuillez|je vous sugg[eè]re de|peux-tu)\b[^.!?\n]{0,130}"
    r"\b(?:copier[- ](?:coller|paste)|coller)\b"
    r"|\b(?:please paste|could you paste)\b[^.!?\n]{0,100}\b(?:document|text|excerpt|content)\b",
    re.IGNORECASE,
)


def lesson_source_refusal(answer):
    echoed_instructions = re.search(
        r"enseigne en t['’]appuyant sur le tableau|teach using the board|"
        r"couvre dans leur ordre les notions et les exemples importants|"
        r"cover the important concepts and examples from the requested passage|"
        r"consacre un court paragraphe à chaque notion|"
        r"expliqu(?:e|ez) clairement cette partie du cours en mots simples",
        answer, re.IGNORECASE,
    )
    content = re.sub(r"\[Page\s+\d+\]|[\s#*_—-]", "", answer, flags=re.IGNORECASE)
    return not content or bool(echoed_instructions or LESSON_SOURCE_REFUSAL.search(answer[:650]))


def lesson_source_pages(passages):
    if passages and all("start" in p and "end" in p for p in passages):
        return {page: text for page, text in core.page_texts(
            [p for p in passages if p["page"] > 0 and str(p.get("text") or "").strip()]).items() if text.strip()}
    pages = {}
    for passage in passages:
        page, content = passage["page"], passage["text"]
        if page <= 0 or not content.strip():
            continue
        previous = pages.get(page, "")
        if previous and len(content) > 180 and previous.endswith(content[:180]):
            pages[page] = previous + content[180:]
        else:
            pages[page] = (previous + "\n\n" + content).strip()
    return pages


def recover_lesson(q, passages):
    excerpts = [p for p in passages if p["page"] > 0 and p["text"].strip()]
    if not excerpts:
        return "", False
    task = {
        "fr": "Explique la question en français en trois phrases à partir des seuls extraits ci-dessous. Garde les notions et leur ordre. Termine avec la référence [Page N] indiquée dans l’extrait.",
        "en": "Answer the question in English in three sentences using only the excerpts below. Preserve the concepts and their order. End with the excerpt's [Page N] reference.",
    }[q.language]
    sources = "\n\n".join(f"[Page {p['page']}] {p['text']}" for p in excerpts)
    prompt = f"{task}\n\nQuestion : {q.question}\n\n{sources}"
    try:
        retry = core.generate(prompt).strip()
    except HTTPException:
        retry = ""
    cited_pages = set(re.findall(r"\[Page (\d+)\]", retry, flags=re.IGNORECASE))
    allowed_pages = {str(p["page"]) for p in excerpts}
    if cited_pages and cited_pages <= allowed_pages and not lesson_source_refusal(retry):
        return retry, False

    previews = [
        "\n\n".join(part.strip() for part in text.splitlines() if part.strip()) + f" [Page {page}]"
        for page, text in lesson_source_pages(passages).items()
    ]
    lead = {
        "fr": "Voici les passages du cours pour cette étape.",
        "en": "Here are the course excerpts for this step.",
    }[q.language]
    return "\n\n".join([lead, *previews]), True


def _select_conversational_passages(document_id, doc, question, history, current_pages, limit=5):
    """Retrieve across the ENTIRE course (unit titles + full text + embeddings), keeping the active page only as fallback/context."""
    chunks = doc["chunks"]
    units = _course_units(document_id)
    q_tokens = set(core.tokens(question))
    merged = []

    def add_chunk(chunk):
        if chunk and chunk not in merged:
            merged.append(chunk)

    # 1. If the student explicitly asks about "this page", prioritize the active page first
    active_chunks = [c for c in chunks if c["page"] in current_pages] if current_pages else []
    if active_chunks and CURRENT_PAGE_INTENT.search(question):
        for c in active_chunks[:2]:
            add_chunk(c)

    # 2. Match unit/chapter titles across the ENTIRE course (vital for 200+ unit Microsoft Learn courses)
    if units and q_tokens:
        title_hits = []
        for idx, unit in enumerate(units, 1):
            t_tokens = set(core.tokens(unit.get("title", "")))
            overlap = len(q_tokens & t_tokens)
            if overlap:
                title_hits.append((overlap, idx))
        title_hits.sort(key=lambda x: (-x[0], x[1]))
        for _, page_no in title_hits[:3]:
            for c in chunks:
                if c["page"] == page_no:
                    add_chunk(c)
                    break

    # 3. Full-course retrieval on the current question alone (prevents earlier turns from hijacking topic switches)
    for c in core.retrieve_context(document_id, chunks, question):
        add_chunk(c)

    # 4. If question is a short follow-up (e.g. "continue", "donne un exemple"), also include history-aware retrieval
    if len(q_tokens) <= 2 and history:
        hist_query = " ".join([turn["question"] for turn in history[-2:]] + [question])
        for c in core.retrieve_context(document_id, chunks, hist_query):
            add_chunk(c)

    # 5. Keep the active page as secondary context (never crowding out full-course matches)
    if active_chunks and len(merged) < limit:
        add_chunk(active_chunks[0])

    # 6. Broad overview fallback across the whole course (e.g., "de quoi parle ce cours ?")
    if len(merged) < min(3, len(chunks)):
        for c in materials(chunks, limit):
            add_chunk(c)

    return merged[:limit]


def tutor_text(q, passages, recent, course_outline=None, recovery_passages=None):
    is_it = pedagogy.is_it_or_code_context(passages, q.question, course_outline or "")
    if q.conversational and q.mode == "question":
        fast_tok = model.fast_mode.set(True)
        try:
            conv_task = pedagogy.build_conversational_task(
                q.language,
                is_it=is_it,
                student_question=q.question,
                has_web_access=bool(q.web_fallback),
            )
            raw = core.generate(prompt_for(q, conv_task, passages, {"historique": recent, "question": q.question}, course_outline=course_outline))
        finally:
            model.fast_mode.reset(fast_tok)
        return direct_spoken_answer(raw)

    if q.source_mode == "ai" and q.mode == "question":
        prompt = pedagogy.build_ai_chat_prompt(q, passages, recent, course_outline=course_outline, is_it=is_it)
        return core.generate(prompt).strip()[:4200]

    task = pedagogy.build_tutor_task(
        q.mode,
        q.language,
        q.level,
        chapter=q.chapter,
        is_it=is_it,
        visual_requested=bool(q.visual or q.illustration),
        student_question=q.question,
        has_history=bool(recent),
        has_web_access=bool(q.web_fallback),
        summary_length=q.summary_length,
        summary_focus=q.summary_focus,
    )
    prompt = prompt_for(q, task, passages, {"historique": recent, "question": q.question}, course_outline=course_outline)
    local_lesson = q.mode == "lesson" and model.remote_provider.get() == "ollama"
    if local_lesson:
        budget = model.max_tokens.set(max(1000, model.max_tokens.get() or 0))
        try:
            raw = core.generate(prompt)
        finally:
            model.max_tokens.reset(budget)
    else:
        raw = core.generate(prompt)
    source_excerpt = False
    if q.mode in {"lesson", "next"} and lesson_source_refusal(raw):
        recovered, source_excerpt = recover_lesson(q, recovery_passages or passages)
        if recovered:
            raw = recovered
    explanation, _, practice = raw.partition("[[EXERCICE]]")
    explanation = raw if source_excerpt else (explanation.strip()[:4200] or raw[:4200])
    if local_lesson and not source_excerpt and not explanation.endswith((".", "!", "?", "]")):
        last_paragraph = explanation.rsplit("\n\n", 1)[-1]
        if len(last_paragraph) > 100 and not last_paragraph.startswith(("-", "*", "#")):
            endings = list(re.finditer(r"[.!?](?=\s|$)", explanation))
            if endings:
                explanation = explanation[:endings[-1].end()]
    if q.mode == "lesson" and recovery_passages and not source_excerpt:
        known = set(re.findall(r"\b[A-Z]{2,8}\b", explanation))
        extra = []
        for page, text in lesson_source_pages(recovery_passages).items():
            for line in re.split(r"\n+|(?<=[.!?])\s+", text):
                terms = set(re.findall(r"\(([A-Z]{2,8})\)", line)) - known
                if terms:
                    extra.append(f"{line.strip()} [Page {page}]")
                    known.update(terms)
        # CL-R8-16: never append source lines in another language than the lesson, keep
        # the reminder short, and keep the final comprehension question as the last line.
        from . import language_quality
        extra = [line for line in extra
                 if language_quality.validate_narration_language(line, q.language)[0]][:3]
        if extra:
            title = "Points clés du cours" if q.language == "fr" else "Key points from the course"
            block = "\n\n".join([f"## {title}", *extra])
            head, sep, last = explanation.rstrip().rpartition("\n\n")
            if sep and last.rstrip().endswith("?"):
                explanation = f"{head}\n\n{block}\n\n{last}"
            else:
                explanation += "\n\n" + block
    if q.mode in {"summary", "lesson"} or q.chapter:
        return agents.strip_internal_pedagogy_markers(explanation)
    label, fallback = (
        ("Question de vérification", "Peux-tu expliquer l’idée principale avec tes propres mots")
        if q.language == "fr" else
        ("Check your understanding", "Can you explain the main idea in your own words")
    )
    question = practice.strip().partition("?")[0].strip()[:180] if "?" in practice else fallback
    return f"{explanation}\n\n{label}\n{question or fallback}?"


# Owner 2026-12-22: the summary talked about itself ("D'après le support", "La précision
# pédagogique importante ici :"). Those words are removed; the course content stays.
_SUMMARY_COMMENTARY = re.compile(
    r"(?i)\b(?:d['’]après le support|selon le support|according to the (?:material|source))\s*,\s*"
    r"|\b(?:la précision pédagogique (?:importante )?(?:ici)?|le support l['’]explique|le support (?:le )?précise"
    r"|the material explains)\s*:\s*")


def _summary_sections(answer, passages, language="fr"):
    """Split a generated summary into accordion-ready sections with page citations."""
    allowed_pages = sorted({p["page"] for p in passages})
    default_pages = allowed_pages[:2] if allowed_pages else [1]
    sections = []
    current_title = ""
    current_lines = []

    def flush():
        nonlocal current_title, current_lines
        body = _SUMMARY_COMMENTARY.sub("", "\n".join(line for line in current_lines if line.strip())).strip()
        body = re.sub(r"(^|[.!?]\s+)([a-zà-öø-ÿ])", lambda m: m.group(1) + m.group(2).upper(), body)
        if not body:
            current_lines = []
            return
        found = [int(n) for n in re.findall(r"\[\s*(?:page|p\.)\s*(\d+)\s*\]", body, flags=re.IGNORECASE)]
        pages = sorted(set(p for p in found if not allowed_pages or p in allowed_pages)) or default_pages
        title = current_title or (
            ("Points essentiels" if language == "fr" else "Key takeaways")
            if not sections else (f"Section {len(sections) + 1}")
        )
        sections.append({"title": title[:120], "content": body, "pages": pages})
        current_title = ""
        current_lines = []

    for raw_line in answer.splitlines():
        line = raw_line.strip()
        if not line:
            if current_lines and not current_title:
                flush()
            continue
        heading = re.match(r"^#{1,4}\s+(.+)$", line)
        bold_head = re.match(r"^\*\*([^*]{3,90})\*\*\s*[:：-]?\s*(.*)$", line)
        if heading:
            flush()
            current_title = heading.group(1).strip(" *:-")
        elif bold_head and not current_lines:
            current_title = bold_head.group(1).strip(" *:-")
            if bold_head.group(2).strip():
                current_lines.append(bold_head.group(2).strip())
        elif bold_head and len(current_lines) >= 1:
            flush()
            current_title = bold_head.group(1).strip(" *:-")
            if bold_head.group(2).strip():
                current_lines.append(bold_head.group(2).strip())
        else:
            current_lines.append(line)
    flush()
    if not sections and answer.strip():
        sections.append({
            "title": "Vue d’ensemble" if language == "fr" else "Overview",
            "content": answer.strip(),
            "pages": default_pages,
        })
    return sections[:10]

class VisualItem(BaseModel):
    label: str = Field(min_length=1, max_length=65)
    detail: str = Field(min_length=1, max_length=220)
    page: int | None = None
    icon: str | None = None

    @field_validator("icon")
    @classmethod
    def normalize_icon(cls, value):
        allowed = {"compute", "storage", "network", "security", "person", "cloud", "terminal", "database", "workflow"}
        if not value:
            return None
        cleaned = str(value).strip().lower()
        return cleaned if cleaned in allowed else None


class VisualLink(BaseModel):
    source: int = Field(alias="from", ge=1, le=6)
    target: int = Field(alias="to", ge=1, le=6)
    label: str = Field(min_length=1, max_length=36)


class LessonVisual(BaseModel):
    kind: Literal["diagram", "timeline", "bars"]
    title: str = Field(min_length=1, max_length=100)
    page: int
    items: list[VisualItem] = Field(min_length=2, max_length=6)
    links: list[VisualLink] | None = Field(default=None, max_length=8)


GENERIC_VISUAL_LABEL = re.compile(
    r"(?:extraits?|excerpts?|sources?|items?|él[ée]ments?|elements?)\s*[n°#]?\s*\d+",
    re.IGNORECASE,
)



def _study_map_for(q, passages):
    """Owner (23 Dec): a real study map, step by step, from the course text (agent 3)."""
    from . import illustration_plan, library
    try:
        doc = core.document_or_404(q.document_id)
        chapters = library.lesson_chapters(q.document_id)
    except Exception:  # noqa: BLE001 - the map is built from the passages alone
        doc, chapters = {}, []
    # The mind-map request gets five sampled chunks (materials()), which made the map poor on
    # a long course: the study map reads every chunk of the selected scope.
    chunks = (doc or {}).get("chunks") or passages
    if q.pages:
        chunks = [chunk for chunk in chunks if chunk["page"] in q.pages]
    elif q.chapter:
        chunks = chapter_chunks(chunks, q.chapter)
    chunks = chunks or passages
    pages = {int(p.get("page") or 0) for p in chunks}
    chapters = [c for c in chapters if any(int(c["start"]) <= page <= int(c.get("end") or c["start"]) for page in pages)]
    study = illustration_plan.study_map(chunks, chapters, (doc or {}).get("name", ""))
    if not study:
        return None
    study.pop("source", None)
    from . import language_quality
    source_language = language_quality.detect_language(" ".join(str(p.get("text") or "")[:400] for p in chunks[:6]))
    if q.language in ("fr", "en") and source_language in ("fr", "en") and source_language != q.language:
        _translate_study_map(study, q.language)
    return study


def _translate_study_map(study, language):
    """Agent 7: every text of the map in the learner's language (bounded calls; course text kept on failure)."""
    from . import documentary_integration as bridge
    slots = [(study, "title")]
    for item in study["items"]:
        slots += [(item, "label"), (item, "detail"), (item, "example")]
        slots += [(child, key) for child in item.get("children", []) for key in ("label", "detail")]
    for link in study.get("connections", []):
        slots.append((link, "detail"))
    slots = [(owner, key) for owner, key in slots if str(owner.get(key) or "").strip()]
    for start in range(0, len(slots), 24):
        batch = slots[start:start + 24]
        try:
            rows = bridge._translate_sentences([owner[key] for owner, key in batch], language)
        except Exception:  # noqa: BLE001
            rows = []
        for (owner, key), row in zip(batch, rows):
            if row and row.strip():
                owner[key] = row.strip()
    study["translated"] = True


def lesson_visual(q, passages, explanation):
    if q.mode == "mindmap":
        from . import illustration_plan
        study = _study_map_for(q, passages)
        if study:
            return study
        grounded = illustration_plan.mind_map(passages)
        if grounded:
            grounded.pop("source", None)
            return grounded
    task = (
        "Crée un seul visuel simple qui répond à la question. Utilise la page indiquée comme source unique. "
        "Retourne un objet JSON avec kind, title, page et items (2 à 5 objets avec label et detail). "
        "kind vaut diagram pour des étapes reliées ou des éléments associés, timeline pour une chronologie, "
        "bars pour des valeurs positives réellement comparables dans une même unité. Pour bars uniquement, "
        "detail contient le nombre exact du support, sans unité, et title précise l’unité. "
        "Pour timeline, label commence par la date et detail explique l’événement. "
        "Utilise des noms précis du cours (GPM, Microsoft Intune, nuage…) : "
        "n’utilise jamais de légendes génériques comme « Extrait 1 » ou « Extrait 2 ». "
        "Si les sources ne permettent pas un visuel fiable, retourne {}."
    )
    if q.visual and not q.illustration:
        task += (
            " Utilise des titres concrets, par exemple Fonctionnement ou À quoi ça sert, si la page s’y prête. "
            "Dans detail, explique chaque idée à un enfant en phrases courtes. Définis les mots difficiles "
            "et donne un exemple concret si la source le permet. Ajoute icon parmi compute, storage, network, "
            "security, person si l’icône correspond au concept."
        )
    if q.illustration:
        task += (
            " Agis comme un illustrateur pédagogique créatif : conçois une carte visuelle / infographie claire et mémorable "
            "qui aide un étudiant à visualiser concrètement le fonctionnement du concept. "
            "Pour un diagramme, items décrit 3 à 6 composants ou étapes clés avec des intitulés courts, des explications visuelles simples "
            "et icon parmi cloud, compute, storage, database, network, security, terminal, person, workflow. "
            "Ajoute links (2 à 8 connexions avec from, to et un verbe d’action court de 36 caractères max) pour montrer clairement "
            "comment les éléments interagissent dans le cours."
        )
    if q.mode == "mindmap":
        task = (
            "Agis comme un créateur de cartes mentales visuelles pédagogiques. Retourne un objet JSON avec kind égal à diagram, "
            "title pour le sujet central, page pour une page représentative, et items pour 4 à 6 branches visuelles "
            "distinctes et complémentaires. Chaque branche a un label court et parlant, un detail concret en une ou deux phrases simples "
            "et une page du support. Appuie chaque branche sur la page attribuée. Si les extraits sont insuffisants, retourne {}."
        )
    if q.language == "en":
        # CL-R8-16: an English lesson gets an English visual (title, labels, details).
        task += " Rédige title, label et detail en anglais (English), quelle que soit la langue du support."
    prompt = prompt_for(q, task, passages, {"question": q.question, "explication à illustrer": explanation[:1800]})
    try:
        allowed_pages = sorted({p["page"] for p in passages})
        if q.mode == "mindmap":
            shape = {
                "type": "object",
                "required": ["kind", "title", "page", "items"],
                "properties": {
                    "kind": {"type": "string", "enum": ["diagram"]},
                    "title": {"type": "string"},
                    "page": {"type": "integer", "enum": allowed_pages},
                    "items": {
                        "type": "array", "minItems": 3, "maxItems": 6,
                        "items": {
                            "type": "object", "required": ["label", "detail", "page"],
                            "properties": {
                                "label": {"type": "string"},
                                "detail": {"type": "string"},
                                "page": {"type": "integer", "enum": allowed_pages},
                            },
                        },
                    },
                },
            }
        else:
            shape = {
                "type": "object",
                "required": ["kind", "title", "page", "items"],
                "properties": {
                    "kind": {"type": "string", "enum": ["diagram", "timeline", "bars"]},
                    "title": {"type": "string"},
                    "page": {"type": "integer", "enum": allowed_pages},
                    "items": {
                        "type": "array", "minItems": 2, "maxItems": 6,
                        "items": {
                            "type": "object", "required": ["label", "detail"],
                            "properties": {
                                "label": {"type": "string"},
                                "detail": {"type": "string"},
                                "icon": {"type": "string", "enum": ["cloud", "compute", "storage", "database", "network", "security", "terminal", "person", "workflow"]},
                            },
                        },
                    },
                    "links": {
                        "type": "array", "maxItems": 8,
                        "items": {
                            "type": "object", "required": ["from", "to", "label"],
                            "properties": {
                                "from": {"type": "integer", "minimum": 1, "maximum": 6},
                                "to": {"type": "integer", "minimum": 1, "maximum": 6},
                                "label": {"type": "string"},
                            },
                        },
                    },
                },
            }
        visual = LessonVisual.model_validate_json(core.generate_json(prompt, shape))
        allowed_set = set(allowed_pages)
        if visual.page not in allowed_set and visual.kind != "bars" and allowed_pages:
            visual.page = allowed_pages[0]
        texts = [p["text"] for p in passages if p["page"] == visual.page]
        if not texts or any(item.page is not None and item.page not in allowed_set for item in visual.items):
            return None
        if visual.kind != "bars" and all(
            GENERIC_VISUAL_LABEL.fullmatch(item.label.strip()) for item in visual.items
        ):
            return None
        if visual.kind == "bars":
            for item in visual.items:
                if not re.fullmatch(r"[0-9]{1,12}(?:[.,][0-9]{1,4})?", item.detail):
                    return None
                number = re.escape(item.detail).replace(r"\.", "[.,]").replace(",", "[.,]")
                if not any(re.search(r"(?<![\d.,])" + number + r"(?!\d|[.,]\d)", text) for text in texts):
                    return None
        if q.mode == "mindmap" and visual.kind != "diagram":
            return None
        if visual.links:
            visual.links = [link for link in visual.links
                            if link.source != link.target and max(link.source, link.target) <= len(visual.items)]
        return visual.model_dump(exclude_none=True, by_alias=True)
    except (HTTPException, ValidationError):
        return None

def excerpt_visual(passages, page, language):
    """Present source sentences without adding relationships or figures."""
    entries = []
    for passage in passages:
        if passage["page"] != page:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", passage["text"].strip()):
            detail = " ".join(sentence.split())
            if 30 <= len(detail) <= 220 and detail.endswith((".", "!", "?")) and detail not in entries:
                entries.append(detail)
            if len(entries) == 3:
                break
        if len(entries) == 3:
            break
    if len(entries) < 2:
        return None
    title, label = ("Repères du support", "Extrait") if language == "fr" else ("Source highlights", "Excerpt")
    return {"kind": "diagram", "title": title, "page": page,
            "items": [{"label": f"{label} {index}", "detail": detail}
                      for index, detail in enumerate(entries, 1)]}


@router.post("/tutor/live")
async def tutor_live(
    file: UploadFile = File(...),
    document_id: str = Form(...),
    language: Literal["fr", "en"] = Form("fr"),
    session: str = Form("", max_length=32),
    consent: bool = Form(False),
    page: int | None = Form(None, ge=1),
):
    key = credentials.gemini_key()
    gemini_live.validate(key, consent)
    data = await file.read(4_000_001)
    if not data or len(data) > 4_000_000:
        raise HTTPException(413, "Audio Gemini Live vide ou trop volumineux.")
    doc = core.document_or_404(document_id)
    selected = [chunk for chunk in doc["chunks"] if chunk["page"] == page] if page else []
    spread = materials(doc["chunks"], 5)
    passages = []
    for chunk in [*selected[:2], *spread]:
        if chunk not in passages:
            passages.append(chunk)
    passages = passages[:6]
    course_outline = _course_outline(document_id, doc)
    history = []
    if session:
        with store.connect() as db:
            history = store.read_item(db, document_id, "session", session)
        if history is None:
            raise HTTPException(404, "Session introuvable")
    request = StudyRequest(document_id=document_id, language=language)
    instruction = prompt_for(
        request,
        "Réponds directement et brièvement à la dernière question orale. "
        "Tu as accès au plan complet de tout le cours (pas seulement la page affichée) : réponds sur n’importe quel module ou partie du cours en citant [Page N]. "
        "Si l’élève demande une reformulation, utilise d’autres mots.",
        passages,
        [{"question": x["question"][:500], "answer": x["answer"][:700]} for x in history[-3:]],
        course_outline=course_outline,
    )
    sources = sorted({p["page"] for p in passages})

    def persist(question, answer):
        if not question or not answer:
            return session
        turn = {"question": question, "answer": answer, "mode": "question",
                "sources": sources, "language": language, "conversational": True}
        if not session:
            return store.save(document_id, "session", [turn])
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = store.read_item(db, document_id, "session", session)
            if latest is None:
                return ""
            store.update_item(db, session, latest + [turn])
        return session

    return StreamingResponse(gemini_live.exchange(key, instruction, data, persist),
                             media_type="application/x-ndjson")


@router.post("/tutor/ready")
def tutor_ready(q: StudyRequest):
    core.document_or_404(q.document_id)
    fast_tok = model.fast_mode.set(True)
    lim_tok = model.max_tokens.set(6)
    try:
        core.generate("Réponds par OK, sans explication.")
    finally:
        model.max_tokens.reset(lim_tok)
        model.fast_mode.reset(fast_tok)
    try:
        media.whisper()
    except Exception:
        pass
    return {"ready": True}


def _persist_turn(document_id, session, turn, *, profile_key=None, new_key=None):
    token = store.profile.set(profile_key) if profile_key is not None else None
    try:
        if session:
            with store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                latest = store.read_item(db, document_id, "session", session)
                if latest is None:
                    raise HTTPException(404, "Session introuvable")
                store.update_item(db, session, latest + [turn])
            return session
        key = new_key or uuid.uuid4().hex
        with store.connect() as db:
            db.execute("INSERT OR IGNORE INTO study_items VALUES (?,?,?,?,?)",
                       (key, document_id, "session",
                        json.dumps([turn], ensure_ascii=False), store.timestamp()))
        return key
    finally:
        if token is not None:
            store.profile.reset(token)


def _learner_unit_id(q, doc) -> str:
    if getattr(q, "chapter", None):
        return f"chapter:{q.chapter.start}-{q.chapter.end}"
    pages = getattr(q, "pages", None)
    if pages:
        return "pages:" + "-".join(str(page) for page in sorted(set(pages)))
    return "document"


def _current_state_revision(document_id: str, session: str | None, unit_id: str,
                            profile_key: str | None) -> int:
    """Read the persisted optimistic revision for stream validation (0 if absent)."""
    if not session:
        return 0
    state = lstate.load_state(document_id, session, unit_id=unit_id, profile_id=profile_key)
    return state.revision if state else 0


def _board_revision_for(turn, q, unit_id: str, previous: str | None = None) -> str | None:
    visual = turn.get("visual") or {}
    segments = turn.get("documentary", {}).get("segments") or []
    if not visual and not segments:
        return previous
    payload = {
        "course": q.document_id, "unit": unit_id,
        "visual": {"kind": visual.get("kind"), "title": visual.get("title"),
                   "items": [item.get("label") for item in visual.get("items") or []]},
        "segments": [segment.get("id") for segment in segments],
        "previous": previous,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _compact_passages(passages, limit=5, max_chars=1200):
    return [{"page": p["page"], "text": p["text"][:max_chars]} for p in passages[:limit]]


def _chat_messages(request, passages, recent, web_rows=None, course_outline=None):
    language = {"fr": "français", "en": "anglais"}[request.language]
    excerpts = "\n\n".join(f"[Page {p['page']}] {p['text']}" for p in passages)
    outline_block = f"\n\nPLAN COMPLET DU COURS (tu connais l’ensemble du cours, pas uniquement la page affichée) :\n{course_outline}" if course_outline else ""
    web_block = ""
    if web_rows:
        web_lines = "\n\n".join(
            f"[Web: {r['title']} | {r.get('url', '')}] {r['snippet']}" for r in web_rows
        )
        web_block = (
            "\n\nRESSOURCES WEB VÉRIFIÉES (sites officiels de pratique, labos gratuits et Web public) — "
            "Appuie-toi sur ces liens officiels vérifiés pour conseiller à l’élève où s’entraîner, "
            "préciser les conditions gratuites/essai ou indiquer « non confirmée » si non vérifié en direct :\n" + web_lines
        )
    is_it = pedagogy.is_it_or_code_context(passages, request.question, course_outline or "")
    conv_rules = pedagogy.build_conversational_task(
        request.language,
        is_it=is_it,
        student_question=request.question,
        has_web_access=bool(request.web_fallback),
    )
    system = (
        f"Tu es un professeur humain patient, rigoureux et naturel. Réponds en {language}. Niveau : {request.level}.\n"
        f"{conv_rules}\n"
        "Tu as accès à l’INTÉGRALITÉ du cours (plan global + extraits pertinents issus de toutes les pages du cours). "
        "Ne dis jamais que tu n’as accès qu’à la page affichée si l’information se trouve dans le plan ou les extraits ci-dessous. "
        "Fonde tes réponses sur le plan et les extraits ci-dessous. Cite [Page N] uniquement à la fin si tu utilises le cours."
        f"{outline_block}\n\nEXTRAITS PERTINENTS DU COURS :\n{excerpts}{web_block}"
    )
    messages = [{"role": "system", "content": system}]
    for turn in recent:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": request.question})
    return messages


WEB_INTENT = re.compile(r"\b(?:web|internet|wikip[eé]dia|en ligne|actualit[eé]|cherche(?:r)? sur)\b", re.IGNORECASE)
GREETING_OR_CONTINUE = re.compile(
    r"^\s*(?:bonjour|salut|bonsoir|hello|hi|all[oô]|oui|ok|d['’]accord|continue\w*|poursui\w*|d[eé]veloppe\w*|encore|merci)[\s.!?,]*$",
    re.IGNORECASE,
)


def _should_web_fallback(q, doc_chunks):
    if not q.web_fallback or q.mode != "question":
        return False
    if GREETING_OR_CONTINUE.match(q.question):
        return False
    if WEB_INTENT.search(q.question):
        return True
    # Trigger Web lookup when the question has meaningful words not found in the course
    q_tokens = core.tokens(q.question)
    if not q_tokens:
        return False
    return not core.retrieve(doc_chunks, q.question, limit=1)


def _extract_ready_sentences(buffer):
    sentences = []
    while True:
        match = re.search(r"[.!?](?:\s+|$)|\n+", buffer)
        if not match:
            break
        end = match.end()
        piece = buffer[:end].strip()
        buffer = buffer[end:]
        if piece:
            sentences.append(piece)
    return sentences, buffer


def _chapter_plan_identity(q):
    identity = [
        1, q.document_id, q.chapter.model_dump(), q.language, q.level, q.question,
        q.prepared_source_id, q.source_language, model.model_choice.get() or model._default_local_model(),
    ]
    from . import documentary_integration as bridge
    if bridge.enabled():
        revision = bridge.documentary_routes.documentary_store.source_identity(q.document_id)[1]
        identity += ["documentary-2d-budget-v1", revision, os.getenv("PROFESSEUR_OLLAMA_FIXED_4096", "")]
    return identity



def _passage_evidence(passages):
    return [
        {"id": f"page-{p.get('page', 1)}", "text": p.get("text", ""),
         "locator": {"page": p.get("page", 1)}, "page": p.get("page", 1)}
        for p in passages
    ]


def _validate_first_stream_answer(text, q, state_before, evidence, learner_unit, session_key,
                                   profile_key):
    cleaned = agents.strip_internal_pedagogy_markers(direct_spoken_answer(text or ""))
    cleaned = re.sub(r"\*\*|__|`", "", cleaned).strip()
    if not cleaned:
        return {"valid": False, "reason": "empty", "text": "", "limited": True}
    state = state_before
    if state is None:
        state = lstate.new_state(
            q.document_id, session_key, unit_id=learner_unit, profile_id=profile_key,
            objective_id=ldialogue._question_id(session_key, q.question or q.document_id),
            teaching_stage="explain")
    return ltransitions.validate_adaptive_response(
        cleaned, state, evidence, language=q.language, action_name="initial_stream",
        positive_grounding=False)


# Round 10 forensic (D11): after this many consecutive failed adaptive replies on the same
# pending question, the question is released so the session can move on.
_RELEASE_AFTER_FAILURES = 2


def _consume_live_answer(stream, q, state_before, dialogue_evidence, learner_unit, session_key,
                         profile_key, is_current):
    """Consume the provider stream and publish each validated sentence immediately.

    The deterministic adaptive guard is applied to the growing prefix; only the
    newly validated sentence is published, so the browser can synthesize and play
    the first useful sentence before the complete answer is generated. The full
    answer still goes through the same guard (and repair loop) afterwards.
    """
    emitter = _EARLY_SENTENCE_EMITTER.get()
    raw = ""
    buffer = ""
    validated_prefix = ""
    published = ""
    for piece in stream:
        if is_current is not None and not is_current():
            raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
        text = piece or ""
        raw += text
        if emitter is None:
            continue
        buffer += text
        ready, buffer = _extract_ready_sentences(buffer)
        for sentence in ready:
            candidate = (validated_prefix + " " + sentence).strip()
            verdict = _validate_first_stream_answer(
                candidate, q, state_before, dialogue_evidence, learner_unit, session_key, profile_key)
            if not verdict.get("valid"):
                continue
            cleaned = str(verdict.get("text") or "")
            if not cleaned.startswith(published):
                continue
            addition = cleaned[len(published):].strip()
            validated_prefix = candidate
            published = cleaned
            if not addition:
                continue
            try:
                emitter({"type": "sentence", "value": addition, "validated": True, "early": True,
                         "request_id": getattr(q, "request_id", "") or ""})
            except Exception:  # noqa: BLE001 - never break generation for a delivery hint
                pass
    return raw


_CHAPTER_TITLE = re.compile(r"(?:Chapitre|Chapter)\s*:\s*([^\n]+?)\s*(?:\n|$)", re.I)


def _objective_check_question(question: str, language: str = "fr") -> str:
    """Derive a comprehension check from the lesson objective instead of internal rhetoric.

    R8C-NEW-03: for lessons the request is the client's internal teaching prompt
    ("Commence par … Chapitre : X" + board instructions). Only the chapter title may be
    quoted back to the learner; a multi-sentence instruction is never read aloud.
    """
    raw = str(question or "")
    chapter = _CHAPTER_TITLE.search(raw)
    if chapter:
        title = chapter.group(1).strip().strip("«»\"' .")[:90]
        if len(title) < 3:
            return ""
        if title.endswith("?") or re.match(r"(?i)^(?:qu|comment|pourquoi|quel|what|how|why|which)", title):
            # Owner video 7: "… ce que tu retiens de « Qu'est-ce que Microsoft Intune et
            # comment fonctionne-t-il ? » ?". A title that is a question is asked as such.
            asked = title.rstrip(" ?")
            asked = asked[:1].lower() + asked[1:]
            return (f"In your own words: {asked}?" if language == "en"
                    else f"Avec tes propres mots : {asked} ?")
        return (f"Can you explain in your own words what you remember about “{title}”?" if language == "en"
                else f"Peux-tu expliquer avec tes propres mots ce que tu retiens de « {title} » ?")
    if len([part for part in re.split(r"(?<=[.!?])\s+", raw.strip()) if part]) > 1 or len(raw) > 160:
        return ""
    text = re.sub(r"\s+", " ", raw).strip().rstrip("?.! ")
    text = re.sub(
        r"^(?:explique(?:-moi)?|expliquer|explain|pr[ée]sente|present|d[ée]cris|describe|"
        r"parle(?:-moi)? de|tell me about)\s+", "", text, flags=re.I)
    if len(text) < 5:
        return ""
    if re.match(
        r"^(?:(?:la|le|les|l['’])\s*)?(?:notion|id[ée]e|concept|sujet|point|chose|mati[èe]re|"
        r"main\s+idea|main\s+concept|main\s+point|topic)\b", text, flags=re.I):
        return ""
    if language == "en":
        return f"Can you explain in your own words {text}?"
    return f"Peux-tu expliquer avec tes propres mots {text} ?"


def _answer_topic_question(answer: str, language: str = "fr") -> str:
    concepts = set(ldialogue._concepts(answer or ""))
    labels = ldialogue._ENTITY_LABELS
    if {"gpm", "gam"} <= concepts and re.search(r"\bGPM\b", str(answer or "")) and re.search(r"\bGAM\b", str(answer or "")):
        return ("Can you explain the difference between GPM and GAM?" if language == "en"
                else "Peux-tu expliquer la différence entre GPM et GAM ?")
    for entity in ("gam", "gpm", "intune", "entra", "azure", "byod", "bitlocker", "rbac"):
        if entity in concepts:
            label = labels.get(entity, entity.upper())
            if label.isupper() and not re.search(rf"\b{re.escape(label)}\b", str(answer or "")):
                # Owner video 12: « gestion des appareils mobiles » was asked back as « GPM »,
                # an acronym that chapter never says. Ask only about words the learner heard.
                continue
            return (f"Can you explain in your own words what you remember about {label}?" if language == "en"
                    else f"Peux-tu expliquer avec tes propres mots ce que tu retiens sur {label} ?")
    return ""


_DEFINED_TERM = re.compile(
    r"(?:^|[.!?\n]\s*)(?:(?:Le|La|Les|L'|L’|Un|Une|The|A|An)\s+)?"
    r"([A-ZÀ-Ý][\wÀ-ÿ'’-]*(?:\s+[\wÀ-ÿ'’()-]+){0,3})\s*(?::\s+|\s+(?:est|désigne|signifie|is|means)\s+"
    r"(?:un|une|le|la|l'|l’|a|an|the)\s)")


def _defined_term_question(answer: str, language: str = "fr") -> str:
    """Owner test 2026-12-21 (every course): the check question names a notion the lesson
    defined ("Clé primaire : une colonne…"), never the page title ("ce que tu retiens de
    présentation du cours")."""
    for match in _DEFINED_TERM.finditer(str(answer or "")):
        term = match.group(1).strip(" '’")
        words = term.split()
        if not 1 <= len(words) <= 4 or len(term) < 3:
            continue
        if words[0].casefold() in {"ce", "cette", "cela", "il", "elle", "ils", "elles", "on", "vous",
                                   "nous", "this", "it", "they", "we", "you", "dans", "pour", "en",
                                   "si", "if", "in", "for", "exemple", "example", "remarque", "note"}:
            continue
        term = re.sub(r"(?i)^(?:le|la|les|l'|l’|un|une|the|a|an)\s+", "", term).strip()
        if len(term) < 3:
            continue
        term = term[:1].lower() + term[1:] if not term[:2].isupper() else term
        elided = re.match(r"(?i)^[aeiouyàâéèêh]", term) is not None
        return (f"Can you explain in your own words the idea of {term}?" if language == "en"
                else f"Peux-tu expliquer avec tes propres mots la notion {'d’' if elided else 'de '}{term} ?")
    return ""


def _lesson_check_question(question, answer_text, state, evidence, language):
    """A check question on a notion: course entity, then a defined term, then the title only
    when it is itself a question, then the first untested clause of the evidence."""
    title_question = _objective_check_question(question, language)
    asked_title = title_question.startswith(("Avec tes propres mots", "In your own words"))
    return (_answer_topic_question(answer_text, language)
            or _defined_term_question(answer_text, language)
            or (title_question if asked_title else "")
            or ltransitions._next_check_question(state, evidence, language)
            or title_question)


def _last_question_at_paragraph_end(answer: str) -> str:
    for paragraph in reversed(str(answer or "").splitlines()):
        cleaned = re.sub(r"\[(?:Page|p\.)\s*\d+\]", "", paragraph, flags=re.I).strip()
        if cleaned.endswith("?"):
            question = ldialogue.extract_last_question(paragraph)
            if question:
                return question
    return ""


def _attach_initial_learner_state(turn, q, evidence, unit_id: str, session_key: str, *,
                                  profile_key=None):
    existing = None
    if q.session:
        existing = lstate.load_state(q.document_id, session_key, unit_id=unit_id,
                                     profile_id=profile_key)
    language = getattr(q, "language", "fr") or "fr"
    question = getattr(q, "question", "") or q.document_id
    mode = getattr(q, "mode", "lesson") or "lesson"
    state = existing if existing is not None else lstate.new_state(
        q.document_id, session_key, unit_id=unit_id, profile_id=profile_key,
        objective_id=ldialogue._question_id(session_key, question),
        teaching_stage="explain")
    answer_text = turn.get("answer") or ""
    intro = mode in {"lesson", "next"} and _is_intro_chapter(question)
    if intro and _drop_questions(answer_text):
        answer_text = turn["answer"] = _drop_questions(answer_text)
    final_question = _last_question_at_paragraph_end(answer_text)
    if mode in {"lesson", "next"} and not final_question and not intro:
        follow_up = _lesson_check_question(question, answer_text, state, evidence, language)
        if follow_up:
            if answer_text and not answer_text.rstrip().endswith((".", "!", "?")):
                answer_text = answer_text.rstrip() + "."
            turn["answer"] = f"{answer_text} {follow_up}".strip()
    state = ldialogue.update_pending_from_response(
        state, turn.get("answer") or "", evidence, language=language)
    if not state.current_objective_id:
        state.current_objective_id = ldialogue._question_id(session_key, question)
    state.board_revision = _board_revision_for(turn, q, unit_id, state.board_revision)
    if state.last_intent == "":
        state.last_intent = "initial"
    state.last_action = "teach_and_check" if state.pending_question else "teach"
    lstate.update_checkpoint(state)
    try:
        saved = lstate.save_state(state, expected_revision=existing.revision if existing else 0)
        public = lstate.public_state(saved)
        public.update({"intent": state.last_intent or "initial", "action": state.last_action,
                       "evaluation": None, "limited": False, "state_saved": True})
    except lstate.StaleLearnerStateError:
        public = {"state_saved": False, "stale": True, "session_id": session_key,
                  "unit_id": unit_id}
    except Exception:
        public = {"state_saved": False, "error": True, "session_id": session_key,
                  "unit_id": unit_id}
    turn["pedagogy_state"] = public
    return turn


def _deliver_prepared_chapter(q, plan):
    turn = plan["turn"]
    doc = core.document_or_404(q.document_id)
    chapter = getattr(q, "chapter", None)
    passages = chapter_chunks(doc["chunks"], chapter) if chapter else doc["chunks"]
    session_key = q.session or uuid.uuid4().hex
    unit_id = _learner_unit_id(q, doc)
    _attach_initial_learner_state(turn, q, _passage_evidence(passages), unit_id, session_key,
                                  profile_key=store.profile.get())
    session = _persist_turn(q.document_id, q.session, turn, new_key=session_key)
    response = {**turn, "session": session, "source_preparation": plan["source_preparation"],
                "documentary_valid": plan.get("documentary_valid", True)}
    if plan["quiz"]:
        response["prepared_quiz_id"] = plan.get("quiz_id") or store.save(q.document_id, "quiz", plan["quiz"])
    return response


def _prepared_chapter_chunks(q, doc):
    """Segments préparés du chapitre, pour ancrer un quiz ajouté après coup."""
    chunks = chapter_chunks(doc["chunks"], q.chapter)
    if not q.prepared_source_id:
        return chunks
    prepared = course_source.prepared_chapter(
        q.document_id, q.prepared_source_id, q.language, q.chapter.start, q.chapter.end, chunks)
    return (prepared or (chunks, None))[0]


def _complete_prepared_quiz(q, doc, key, timings, started):
    """Ajoute le quiz à un plan déjà préparé, sans refaire la narration."""
    with store.connect() as db:
        cached_plan = store.read_item(db, q.document_id, "prepared_lesson", key)
    if cached_plan is None:
        raise HTTPException(404, "Cette leçon préparée n’est plus disponible.")
    cached_turn = cached_plan.get("turn") or {}
    cached_documentary = cached_turn.get("documentary") or {}
    cached_report = cached_documentary.get("context_budget") or {}
    if (cached_plan.get("documentary_valid") is False or cached_documentary.get("limited")
            or cached_report.get("limited")
            or int(cached_report.get("critical_unresolved", 0) or 0) > 0):
        diagnostics.log_event("COURSE_PREPARATION", "Quiz preparation blocked",
                              reason="documentary_incomplete")
        return {"prepared_lesson_id": key, "cached": True, "quiz_ready": False,
                "quiz_blocked": "documentary_incomplete", "documentary_valid": False}
    evaluation = ActivityRequest(document_id=q.document_id, language=q.language,
                                 level=q.level, chapter=q.chapter, count=3)
    source_chunks = _prepared_chapter_chunks(q, doc)
    quiz = course_preparation.measure(
        timings, "evaluation", lambda: _prepare_quiz_item(evaluation, source_chunks=source_chunks))
    from . import documentary_integration as bridge

    dossier = bridge.dossier_for(q, doc, source_chunks, priority_lane="P1") if bridge.enabled() else None
    if dossier is not None:
        quiz = attach_and_complete_quiz(quiz, dossier, q.language, evaluation.count) if quiz else None
    quiz_id = None
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        plan = store.read_item(db, q.document_id, "prepared_lesson", key)
        if plan is None:
            raise HTTPException(404, "Cette leçon préparée n’est plus disponible.")
        if dossier is not None:
            revision = db.execute("SELECT revision FROM documentary_revisions WHERE document_id=?",
                                  (q.document_id,)).fetchone()
            expected = (plan["turn"].get("documentary") or {}).get("revision")
            if not revision or revision[0] != dossier["revision"] or expected != dossier["revision"]:
                raise HTTPException(409, "La source a changé pendant la préparation du quiz.")
        if plan.get("quiz_id"):
            return {"prepared_lesson_id": key, "cached": True, "quiz_ready": True,
                    "prepared_quiz_id": plan["quiz_id"]}
        quiz_id = store.save_item(db, q.document_id, "quiz", quiz) if quiz else None
        plan["quiz"] = quiz
        plan["quiz_id"] = quiz_id
        store.update_item(db, key, plan)
    timings["total"] = round(1000 * (perf_counter() - started))
    if quiz:
        timings["quiz_origin"] = quiz.get("origin")
    diagnostics.log_event("COURSE_PREPARATION", "Chapter quiz prepared", page=q.chapter.start,
                          timings_ms=timings, quiz_ready=bool(quiz))
    return {"prepared_lesson_id": key, "cached": False, "quiz_ready": bool(quiz),
            "prepared_quiz_id": quiz_id, "quiz_origin": (quiz or {}).get("origin"), "timings_ms": timings}


@router.post("/tutor")
def tutor_stream(q: TutorRequest):
    """Learner-facing tutor endpoint.

    A conversational question requesting streaming is relayed through a bounded
    queue so every sentence that passes the adaptive guard is delivered (and can
    be synthesized) while the rest of the answer is still being generated.
    """
    if q.stream and q.conversational and q.mode == "question":
        return _live_question_stream(q)
    return tutor(q)


def _live_question_stream(q: TutorRequest):
    events: "queue_module.Queue[dict]" = queue_module.Queue()
    stop_flag = threading.Event()

    def worker():
        token = _EARLY_SENTENCE_EMITTER.set(lambda event: events.put(dict(event)))

        def relay(chunk):
            text = chunk.decode("utf-8", "replace") if isinstance(chunk, (bytes, bytearray)) else str(chunk)
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    events.put(json.loads(line))
                except ValueError:
                    continue

        try:
            response = tutor(q)
            body = getattr(response, "body_iterator", None)
            if body is None:
                events.put({"type": "complete", "turn": response})
            elif hasattr(body, "__aiter__"):
                import asyncio

                async def consume():
                    try:
                        async for chunk in body:
                            if stop_flag.is_set():
                                break
                            relay(chunk)
                    finally:
                        aclose = getattr(body, "aclose", None)
                        if aclose is not None:
                            try:
                                await aclose()
                            except Exception:  # noqa: BLE001
                                pass

                asyncio.run(consume())
            else:
                for chunk in body:
                    relay(chunk)
        except HTTPException as exc:
            cancelled = bool(q.request_id and _request_cancelled(q.request_id))
            events.put({"type": "error", "value": "cancelled" if cancelled else exc.detail,
                        "status": exc.status_code, "status_code": exc.status_code,
                        "request_id": q.request_id or ""})
        except Exception as exc:  # noqa: BLE001
            import sys as _sys
            import traceback
            if os.getenv("PROFESSEUR_DEBUG_STREAM") == "1":
                print("TUTOR_STREAM_ERROR", traceback.format_exc()[-900:], file=_sys.stderr, flush=True)
            diagnostics.log_event("TUTOR_STREAM", "Live question worker failed", level="ERROR",
                                  error=type(exc).__name__, detail=str(exc)[:240],
                                  stack=traceback.format_exc()[-600:])
            events.put({"type": "error", "value": "Erreur interne du tuteur.", "status": 500,
                        "request_id": q.request_id or ""})
        finally:
            _EARLY_SENTENCE_EMITTER.reset(token)
            events.put({"type": "__done__"})

    worker_context = contextvars.copy_context()
    worker_thread = threading.Thread(target=worker_context.run, args=(worker,), name="live-question", daemon=True)
    worker_thread.start()

    def prewarm_online_voice():
        """Open the authorized online voice path while the answer is generated."""
        _start_voice_prewarm(q.language)

    prewarm_online_voice()

    def generator():
        published: set[str] = set()
        completed = False

        def normalize(value):
            return re.sub(r"\s+", " ", str(value or "")).strip().casefold()

        try:
            while True:
                item = events.get()
                kind = item.get("type")
                if kind == "__done__":
                    break
                if kind == "complete":
                    completed = True
                if kind == "sentence":
                    text = normalize(item.get("value"))
                    if not text or text in published:
                        continue
                    published.add(text)
                yield json.dumps(item, ensure_ascii=False) + "\n"
        finally:
            events.put({"type": "__done__"})
            # A learner who closes the stream stops the relayed pipeline exactly as
            # the previous buffered stream did: the interrupted evaluation is saved
            # but the undelivered teacher turn is not persisted. Explicit
            # interruptions are also cancelled through /study/tutor/cancel.
            if not completed:
                stop_flag.set()
                worker_thread.join(timeout=20)

    return StreamingResponse(generator(), media_type="application/x-ndjson")


def tutor(q: TutorRequest):
    doc = core.document_or_404(q.document_id)
    request_id = (q.request_id or "").strip() or uuid.uuid4().hex
    stream_scope = None
    stream_token = None
    try:
        model.request_id.set(request_id)
        model.fallback_used.set(False)
        model.fallback_reason.set("")
        model.provider_trace.set([])
    except Exception:
        pass

    def _is_request_current() -> bool:
        if _request_cancelled(request_id):
            return False
        if stream_scope is None:
            return True
        return _request_is_current(stream_scope, stream_token, request_id)

    def _cancellable(callable_obj, *args, **kwargs):
        cancel_token = model.request_cancelled.set(lambda: not _is_request_current())
        try:
            return callable_obj(*args, **kwargs)
        except Exception as exc:  # bridge.RequestCancelled without a circular import
            if type(exc).__name__ in {"RequestCancelled", "GenerationCancelled"}:
                raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.") from exc
            raise
        finally:
            model.request_cancelled.reset(cancel_token)

    started = perf_counter()
    timings = {}
    chapter_plan_id = None
    if q.prepare_only or q.prepared_lesson_id:
        if q.mode != "lesson" or not q.chapter or not q.prepared_source_id or q.conversational:
            raise HTTPException(422, "Ce parcours exige un chapitre et un support préparés.")
        identity = _chapter_plan_identity(q)
        chapter_plan_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:32]
        key = q.prepared_lesson_id or chapter_plan_id
        if key != chapter_plan_id:
            raise HTTPException(404, "Cette leçon préparée n’est plus disponible avec ces réglages.")
        with store.connect() as db:
            plan = store.read_item(db, q.document_id, "prepared_lesson", key)
        if q.prepare_only:
            # Round 8: an explicit per-request online consent (one-shot header) may
            # prepare the first chapter with the authorized provider. Background
            # prefetch never sends that consent, so it stays local by construction.
            if (q.session or q.generate_image
                    or q.web_fallback or q.visual or q.illustration or q.source_mode != "source"
                    or q.pages):
                raise HTTPException(422, "La préparation du programme utilise les ressources locales.")
            if plan and plan.get("quiz") is not None:
                return {"prepared_lesson_id": key, "cached": True, "quiz_ready": True,
                        "timings_ms": {"lookup": round((perf_counter() - started) * 1000)}}
            if plan and q.prepare_quiz:
                return _complete_prepared_quiz(q, doc, key, timings, started)
            if plan:
                return {"prepared_lesson_id": key, "cached": True, "quiz_ready": False,
                        "timings_ms": {"lookup": round((perf_counter() - started) * 1000)}}
        elif key == chapter_plan_id and plan:
            return _deliver_prepared_chapter(q, plan)
        else:
            raise HTTPException(404, "Cette leçon préparée n’est plus disponible avec ces réglages.")
    history = []
    if q.session:
        with store.connect() as db:
            history = store.read_item(db, q.document_id, "session", q.session)
        if history is None:
            raise HTTPException(404, "Session introuvable")
    query = " ".join([turn["question"] for turn in history[-2:]] + [q.question])
    course_outline = None
    recovery_passages = None
    preparation = None
    if q.chapter:
        recovery_passages = chapter_chunks(doc["chunks"], q.chapter)
        if q.prepare_quiz and q.mode == "lesson":
            prepared = course_source.prepared_chapter(
                q.document_id, q.prepared_source_id, q.language, q.chapter.start, q.chapter.end,
                recovery_passages) if q.prepared_source_id else None
            if q.prepare_only and not prepared:
                raise HTTPException(404, "Le support préparé n’est plus disponible.")
            recovery_passages, preparation = prepared or course_preparation.prepare_document(
                lambda: course_source.prepare_source(recovery_passages, q.language, q.source_language))
        passages = materials(recovery_passages)
    elif q.conversational and q.mode == "question":
        passages = _select_conversational_passages(q.document_id, doc, q.question, history, q.pages, limit=5)
        course_outline = _course_outline(q.document_id, doc, q.question)
    elif q.pages:
        recovery_passages = [chunk for chunk in doc["chunks"] if chunk["page"] in q.pages]
        passages = materials(recovery_passages)
    elif q.mode in {"summary", "mindmap"} or (q.mode == "lesson" and not history):
        passages = materials(doc["chunks"])
    else:
        passages = _select_conversational_passages(q.document_id, doc, q.question, history, [], limit=5)
        course_outline = _course_outline(q.document_id, doc, q.question)
    if not passages:
        passages = materials(doc["chunks"])
    from . import documentary_integration as bridge
    dossier = None
    if bridge.enabled() and q.mode in {"lesson", "question", "next"} and q.source_mode == "source":
        dossier = bridge.dossier_for(q, doc, passages)
        if dossier and dossier["evidence"]:
            passages = bridge.passages(dossier)
            recovery_passages = passages
    web_rows = []
    seen_web_urls = set()
    if q.web_fallback and q.mode in {"lesson", "question", "next"}:
        topic_sample = " ".join([
            doc.get("name", ""),
            (q.chapter.title if q.chapter and getattr(q.chapter, "title", None) else ""),
            " ".join((p.get("text") or "")[:320] for p in passages[:2]),
        ])
        want_lab_search = (
            pedagogy.is_practice_or_lab_request(q.question)
            or q.mode == "lesson"
            or bool(WEB_INTENT.search(q.question or ""))
        )
        if want_lab_search:
            for row in web_study.lookup_official_practice_resources(
                topic_sample,
                q.question if pedagogy.is_practice_or_lab_request(q.question) else "",
                q.language,
                allow_live_fetch=True,
                limit=3,
            ):
                if row["url"] not in seen_web_urls:
                    seen_web_urls.add(row["url"])
                    web_rows.append(row)
        if _should_web_fallback(q, doc["chunks"]):
            for row in web_study.live_web_search(q.question, q.language, limit=3):
                if row["url"] not in seen_web_urls:
                    seen_web_urls.add(row["url"])
                    web_rows.append(row)
    web_sources = [{"title": row["title"], "url": row["url"]} for row in web_rows]
    if q.conversational and q.mode == "question":
        passages = _compact_passages(passages)
        recent = [{"question": turn["question"][:320], "answer": turn["answer"][:650]} for turn in history[-3:]]
    else:
        recent = [{"question": turn["question"][:700], "answer": turn["answer"][:1200]} for turn in history[-4:]]

    profile_key = store.profile.get()
    session_key = q.session or uuid.uuid4().hex
    learner_unit = _learner_unit_id(q, doc)
    if dossier is not None and dossier.get("evidence"):
        dialogue_evidence = dossier["evidence"]
    else:
        dialogue_evidence = [
            {"id": f"page-{p.get('page', 1)}", "text": p.get("text", ""),
             "locator": {"page": p.get("page", 1)}, "page": p.get("page", 1)}
            for p in passages
        ]
    state_before = None
    hidden_pending = None
    adaptive = None
    adaptive_generation = None
    greeting_state = False
    if (not q.prepare_only and not q.prepare_quiz
            and q.mode in {"lesson", "question", "next"} and q.source_mode == "source"):
        if q.session:
            explicit_unit = bool(getattr(q, "chapter", None) or getattr(q, "pages", None))
            if explicit_unit:
                state_before = lstate.load_state(q.document_id, q.session, unit_id=learner_unit,
                                                 profile_id=profile_key)
                # Canonical scope continuity: a page-scoped voice turn reuses the
                # active chapter state when that page belongs to the chapter.
                if state_before is None and getattr(q, "pages", None) and not getattr(q, "chapter", None):
                    latest = lstate.load_latest_state(q.document_id, q.session, profile_id=profile_key)
                    match = re.match(r"^chapter:(\d+)-(\d+)$", latest.unit_id or "") if latest else None
                    if match:
                        start, end = int(match.group(1)), int(match.group(2))
                        pages = {int(page) for page in q.pages if str(page).isdigit()}
                        if pages and all(start <= page <= end for page in pages):
                            learner_unit = latest.unit_id
                            state_before = latest
            else:
                state_before = lstate.load_latest_state(q.document_id, q.session,
                                                        profile_id=profile_key)
                if state_before is not None:
                    learner_unit = state_before.unit_id
        stream_scope = _request_scope(q, session_key, learner_unit, profile_key)
        stream_token = _claim_request(stream_scope, request_id)
        if (state_before is not None and state_before.pending_question
                and getattr(q, "pending_heard", None) is False):
            # The check question is still ahead in the lesson: answer without recalling it,
            # and keep it for when the lesson reaches it.
            hidden_pending = (state_before.pending_question, state_before.pending_question_id,
                              state_before.attempt_count)
            state_before = state_before.copy()
            state_before.pending_question = None
            state_before.pending_question_id = None
            state_before.attempt_count = 0
        if ldialogue.is_greeting(ldialogue.strip_board_wrapper(q.question)) and q.mode == "question":
            # Owner video 11: "Bonjour professeur" got a lesson resumed on another topic, then
            # was marked as a wrong answer. A greeting gets a greeting; the state is unchanged.
            greeting_state = state_before
            state_before = None
        else:
            greeting_state = False
        if state_before is not None:
            learner_question = ldialogue.strip_board_wrapper(q.question)
            intent = ldialogue.classify_learner_intent(
                learner_question, state_before, evidence=dialogue_evidence, reference=passages)
            if not state_before.pending_question and intent == lstate.LearnerIntent.UNCERTAINTY:
                # Owner (23 Dec 06:18 UTC): "je n'ai pas compris" after an explanation got
                # "Peux-tu reformuler ?". A teacher explains again, more simply.
                learner_question = _explain_again_request(learner_question, history, q.language)
                intent = lstate.LearnerIntent.QUESTION
                q = q.model_copy(update={"question": learner_question})
            evaluation = None
            if intent == lstate.LearnerIntent.ANSWER_ATTEMPT and state_before.pending_question:
                evaluation = ldialogue.evaluate_learner_answer(
                    learner_question, state_before, dialogue_evidence, language=q.language)
            adaptive_intents = {
                "interruption", "resume_request", "repeat_request", "clarification_request",
                "off_topic", "ambiguous", "acknowledgement", "uncertainty", "answer_attempt",
            }
            if state_before.pending_question or intent.value in adaptive_intents:
                if learner_question != q.question:
                    q = q.model_copy(update={"question": learner_question})
                next_state, action = ltransitions.transition_learner_state(
                    state_before, intent, evaluation, utterance=learner_question,
                    evidence=dialogue_evidence, language=q.language)
                if not next_state.current_objective_id and next_state.pending_question_id:
                    next_state.current_objective_id = next_state.pending_question_id
                adaptive = {"prior": state_before, "state": next_state, "action": action,
                            "intent": intent, "evaluation": evaluation, "evidence": dialogue_evidence}

    teaching_passages = [
        *passages,
        *[{"page": 0, "text": f"[Ressource Web officielle : {r['title']} ({r.get('url', '')})] {r['snippet']}"}
          for r in web_rows[:3]],
    ] if web_rows and q.mode in {"lesson", "question", "next"} else passages

    original_question = q.question
    figure_references = (preparation or {}).get("figures", [])
    if figure_references:
        teaching_passages = [
            *teaching_passages,
            *({"page": figure["page"], "text": figure["caption"], "source_kind": "figure_caption"}
              for figure in figure_references[:5]),
        ]
        q = q.model_copy(update={"question": q.question + (
            "\nQuand une figure numérotée du support aide à expliquer le point en cours, cite son numéro exact au moment de l’explication. "
            "Appuie la description sur le texte du support."
            if q.language == "fr" else
            "\nWhen a numbered source figure helps explain a point, cite its exact number at that point. "
            "Base the description on the source text."
        )})

    budgeted_claims = None
    context_report = None
    direct_question = False

    def prepare_answer():
        nonlocal budgeted_claims, context_report, adaptive_generation, direct_question
        if not _is_request_current():
            raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
        if greeting_state is not False:
            adaptive_generation = {"valid": True, "reason": "greeting", "limited": False}
            budgeted_claims, context_report = [], None
            return ldialogue.greeting_reply(greeting_state, q.language)
        if q.mode == "question":
            spoken = ldialogue.strip_board_wrapper(original_question)
            pending_now = bool(adaptive is not None and adaptive["prior"].pending_question)
            direct = None
            if not pending_now and ldialogue.asks_for_answer(spoken):
                direct = quiz_correction(q.document_id, spoken, q.language)
            elif (not pending_now and ldialogue._REPEAT_RE.search(spoken) and len(spoken.split()) <= 12):
                direct = _repeat_last_answer(history, q.language)
            if direct:
                adaptive_generation = {"valid": True, "reason": "direct_reply", "limited": False}
                budgeted_claims, context_report = [], None
                return direct
        if adaptive is not None:
            action = adaptive["action"]
            state = adaptive["state"]
            prior = adaptive["prior"]
            evidence_for = adaptive["evidence"]
            deterministic = ltransitions.deterministic_adaptive_response(action, state, q.language)
            if deterministic is None and adaptive["intent"].value == "question":
                definition = ltransitions.definition_answer(q.question, evidence_for, q.language)
                if definition:
                    diagnostics.log_event("DEFINITION_ANSWER", "Answered from the course definition",
                                          term=ldialogue.definition_subject(q.question))
                    deterministic = ltransitions.ensure_adaptive_question(
                        definition, state, evidence_for, action, q.language)
            if deterministic is None and pedagogy_kb.enabled() and action.get("name") == "reveal_answer_advance":
                # KB 4.2 / PK-42: second wrong answer -> the expected answer and why the
                # learner's answer differs, computed from the evidence; then move on.
                deterministic = ltransitions.incorrect_answer_feedback(
                    prior, q.question, evidence_for, q.language, final=True)
            if deterministic is None and adaptive["intent"].value in {"clarification_request", "uncertainty"}:
                # Round 10 replay: asked "why did you talk about a website?" when the lesson
                # never did, the model invented a justification. Say it was not said.
                lesson_text = " ".join(str(turn.get("answer") or "") for turn in history or []
                                       if isinstance(turn, dict))
                # Our own "I did not talk about X" replies must not count as having taught X.
                lesson_text = re.sub(r"(?:Je n'ai pas parlé de|I did not talk about)[^.]*\.", " ", lesson_text)
                premise = ltransitions.false_premise_reference(q.question, lesson_text, evidence_for)
                if premise:
                    diagnostics.log_event("FALSE_PREMISE", "Learner refers to something never taught",
                                          topic=premise)
                    deterministic = ltransitions.false_premise_response(premise, state, q.language)
            if deterministic is not None:
                adaptive_generation = {"valid": True, "reason": "deterministic", "limited": False}
                budgeted_claims, context_report = [], None
                return deterministic
            if adaptive["intent"].value == "question" and dossier is not None:
                # Owner decision 2026-12-22: a learner question is never blocked (see
                # answer_learner_question); the pending question is then recalled once.
                direct = answer_learner_question(
                    q.question, _question_passages(q.question, doc["chunks"], passages), recent, q.language)
                adaptive_generation = {"valid": True, "reason": "learner_question", "limited": False,
                                       "answer": direct}
                budgeted_claims, context_report = [], None
                return ltransitions.ensure_adaptive_question(direct, state, evidence_for, action, q.language)
            prompt = ltransitions.build_adaptive_prompt(
                action, state, adaptive["evaluation"], q.question, q.language,
                evidence_for, recent, q.level)
            repair_reasons: list[str] = []
            try:
                if not _is_request_current():
                    raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                raw = _short_dialogue_generate(prompt)
                if not _is_request_current():
                    raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                checked = ltransitions.validate_adaptive_response(
                    raw, state, evidence_for, language=q.language,
                    action_name=action.get("name", ""), utterance=q.question)
            except (HTTPException, model.GenerationCancelled):
                raise
            except Exception:
                raw = ""
                checked = {"valid": False, "reason": "generation_error", "text": "", "limited": True}
            # Bounded runtime repair: one targeted repair plus at most one controlled
            # regeneration. Never publish an invalid reply; never mark degraded as ok.
            for _ in range(2):
                if checked.get("valid"):
                    break
                reason = checked.get("reason", "invalid")
                repair_reasons.append(reason)
                try:
                    repair_prompt = ltransitions.build_repair_prompt(
                        action, state, adaptive["evaluation"], q.question, q.language,
                        evidence_for, recent, q.level, rejected_response=raw, reason=reason,
                        offending=checked.get("unsupported", ""))
                    if not _is_request_current():
                        raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                    seed_token = model.generation_seed.set(23 + 7 * len(repair_reasons))
                    try:
                        raw = _short_dialogue_generate(repair_prompt)
                    finally:
                        model.generation_seed.reset(seed_token)
                    if not _is_request_current():
                        raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                    checked = ltransitions.validate_adaptive_response(
                        raw, state, evidence_for, language=q.language,
                        action_name=action.get("name", ""), utterance=q.question)
                except (HTTPException, model.GenerationCancelled):
                    raise
                except Exception:
                    raw = ""
                    checked = {"valid": False, "reason": "generation_error", "text": "", "limited": True}
                    break
            if checked.get("valid"):
                answer = ltransitions.ensure_adaptive_question(
                    checked["text"], state, evidence_for, action, q.language)
                final_check = ltransitions.validate_adaptive_response(
                    answer, state, evidence_for, language=q.language,
                    action_name=action.get("name", ""), utterance=q.question)
                if final_check.get("valid"):
                    grounding = None
                    if dossier is not None:
                        answer, grounding = _verify_adaptive_facts(answer, dossier, q, state)
                    adaptive_generation = {"valid": True, "reason": "ok", "limited": False,
                                           "answer": answer,
                                           "repair_attempts": len(repair_reasons),
                                           "repair_reasons": repair_reasons,
                                           **({"grounding": grounding} if grounding else {})}
                    budgeted_claims, context_report = [], None
                    return answer
                checked = final_check
            answer = ltransitions.fallback_adaptive_response(
                action, prior, q.language, checked.get("reason", "invalid"))
            try:
                # Round 10 forensic (D21): the rejection reasons were never recorded.
                diagnostics.log_event("ADAPTIVE_REJECTED", "Adaptive reply rejected",
                                      reasons=repair_reasons + [checked.get("reason", "invalid")],
                                      unsupported=str(checked.get("unsupported", ""))[:160],
                                      action=action.get("name", ""))
            except Exception:
                pass
            # Round 10 forensic (D11): a second consecutive failure on the same pending
            # question released nothing and replayed the same fallback forever. Release the
            # question so the next turn can move on instead of looping.
            failures = (prior.generation_failures if prior.last_action == "adaptive_generation_failed" else 0) + 1
            release_pending = bool(prior.pending_question) and failures >= _RELEASE_AFTER_FAILURES
            if release_pending:
                answer = ltransitions.release_pending_response(prior, q.language)
            elif (pedagogy_kb.enabled() and prior.pending_question
                    and action.get("name") == "remediate_misconception"):
                # KB 4.2: the generated correction was rejected; still tell the learner why
                # the answer is wrong, from the evidence only, and ask again.
                answer = ltransitions.incorrect_answer_feedback(prior, q.question, evidence_for, q.language)
            if (not release_pending and dossier is not None
                    and action.get("name") in {"answer_question_keep_pending", "clarify_keep_question"}):
                if adaptive["intent"].value == "question":
                    notice = answer_learner_question(
                    q.question, _question_passages(q.question, doc["chunks"], passages), recent, q.language)
                else:
                    notice = _ADAPTIVE_TAKE_AGAIN[q.language if q.language in {"fr", "en"} else "fr"]
                answer = ltransitions.ensure_adaptive_question(notice, prior, evidence_for, action, q.language)
            rollback = prior.copy()
            if adaptive["evaluation"] and adaptive["evaluation"].misconceptions:
                remembered = list(rollback.unresolved_misconceptions)
                for misconception in adaptive["evaluation"].misconceptions:
                    if misconception not in remembered:
                        remembered.append(misconception)
                rollback.unresolved_misconceptions = remembered[:8]
            if release_pending:
                rollback.pending_question = None
                rollback.pending_question_id = None
                rollback.attempt_count = 0
            rollback.generation_failures = 0 if release_pending else failures
            rollback.last_intent = adaptive["intent"].value
            rollback.last_action = "adaptive_generation_failed"
            rollback.last_outcome = "generation_failed"
            lstate.update_checkpoint(rollback)
            adaptive["state"] = rollback
            adaptive_generation = {"valid": False, "reason": checked.get("reason", "invalid"),
                                   "limited": True, "answer": answer,
                                   "repair_attempts": len(repair_reasons),
                                   "repair_reasons": repair_reasons}
            budgeted_claims, context_report = [], None
            return answer
        if q.mode == "question" and not q.prepare_only:
            definition = ltransitions.definition_answer(
                ldialogue.strip_board_wrapper(q.question), dialogue_evidence, q.language)
            if definition:
                diagnostics.log_event("DEFINITION_ANSWER", "Answered from the course definition",
                                      term=ldialogue.definition_subject(q.question))
                adaptive_generation = {"valid": True, "reason": "course_definition", "limited": False}
                budgeted_claims, context_report = [], None
                return definition
        if q.stream and q.conversational and q.mode == "question":
            # Streaming is buffered, validated (language/scaffolds/facts/numbers/conditions),
            # bounded-repaired and persisted exactly once before NDJSON publication.
            prompt = prompt_for(q, CONVERSATIONAL_TASK, passages, {
                "historique": recent, "question": q.question,
                **({"web": web_rows} if web_rows else {})}, course_outline=course_outline)
            messages = _chat_messages(q, passages, recent, web_rows, course_outline=course_outline)
            fast_tok = model.fast_mode.set(True)
            repair_reasons = []
            try:
                try:
                    if not _is_request_current():
                        raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                    raw = _consume_live_answer(core.stream_chat(messages, prompt), q, state_before,
                                               dialogue_evidence, learner_unit, session_key,
                                               profile_key, _is_request_current)
                    if not _is_request_current():
                        raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                    checked = _validate_first_stream_answer(
                        raw, q, state_before, dialogue_evidence, learner_unit,
                        session_key, profile_key)
                except (HTTPException, model.GenerationCancelled):
                    raise
                except Exception:
                    raw = ""
                    checked = {"valid": False, "reason": "generation_error",
                               "text": "", "limited": True}
                for _ in range(2):
                    if checked.get("valid"):
                        break
                    reason = checked.get("reason", "invalid")
                    repair_reasons.append(reason)
                    try:
                        repair_prompt = (
                            prompt + "\n\nLa réponse précédente a été rejetée (raison: "
                            + reason + "). Réécris uniquement dans la langue demandée, "
                            "sans Markdown, sans fait non soutenu, sans numéro non vérifié. "
                            "Réponse rejetée: " + str(checked.get("text") or raw)[:500])
                        if not _is_request_current():
                            raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                        raw = "".join(core.stream_chat(messages, repair_prompt))
                        if not _is_request_current():
                            raise HTTPException(409, "Réponse annulée ou remplacée par une demande plus récente.")
                        checked = _validate_first_stream_answer(
                            raw, q, state_before, dialogue_evidence, learner_unit,
                            session_key, profile_key)
                    except (HTTPException, model.GenerationCancelled):
                        raise
                    except Exception:
                        raw = ""
                        checked = {"valid": False, "reason": "generation_error",
                                   "text": "", "limited": True}
                        break
            finally:
                model.fast_mode.reset(fast_tok)
            if checked.get("valid"):
                answer = checked["text"]
                adaptive_generation = {
                    "valid": True, "reason": "stream_validated", "limited": False,
                    "repair_attempts": len(repair_reasons),
                    "repair_reasons": repair_reasons}
            else:
                answer = answer_learner_question(ldialogue.strip_board_wrapper(q.question),
                                                 _question_passages(q.question, doc["chunks"], passages),
                                                 recent, q.language)
                adaptive_generation = {
                    "valid": False, "reason": checked.get("reason", "invalid"),
                    "limited": True, "repair_attempts": len(repair_reasons),
                    "repair_reasons": repair_reasons}
            budgeted_claims, context_report = [], None
            return answer
        if q.mode == "question" and not q.prepare_only and dossier is not None:
            direct_question = True
            adaptive_generation = {"valid": True, "reason": "learner_question", "limited": False}
            direct_report = {}
            direct = answer_learner_question(ldialogue.strip_board_wrapper(q.question),
                                                 _question_passages(q.question, doc["chunks"], passages),
                                             recent, q.language, q.level, report=direct_report)
            budgeted_claims = None
            context_report = {"mode": "learner_question", "limited": False, **direct_report}
            context_report["provider"] = model.resolved_provider.get() or direct_report.get("provider", "ollama")
            return direct
        if dossier is not None:
            # Unified pipeline (RC-4): local Ollama and cloud providers share the
            # same documentary grounding, validation, language gate and bounded
            # fallback accounting; only the context window size differs.
            answer, budgeted_claims, context_report = _cancellable(
                bridge.teach_with_budget, q, dossier, history[-4:], preparing=q.prepare_only)
            return answer
        return tutor_text(q, teaching_passages, recent, course_outline=course_outline,
                          recovery_passages=recovery_passages)

    orchestrator = course_preparation.ChapterOrchestrator(timings)
    if preparation is not None:
        orchestrator.record_trace(
            agents.AgentRole.DOCUMENT,
            agents.AgentStatus.CACHED if preparation.get("prepared_document") else agents.AgentStatus.RAN,
            notes=f"chunks={preparation.get('source_chunks', len(passages))}",
        )
        orchestrator.record_trace(
            agents.AgentRole.TRANSLATION,
            agents.AgentStatus.RAN if preparation.get("translated_chunks") else agents.AgentStatus.SKIPPED,
            notes=f"translated={preparation.get('translated_chunks', 0)},untranslated={len(preparation.get('untranslated_pages') or [])}",
        )
    else:
        orchestrator.record_trace(agents.AgentRole.DOCUMENT, agents.AgentStatus.RAN, notes=f"passages={len(passages)}")
        orchestrator.record_trace(agents.AgentRole.TRANSLATION, agents.AgentStatus.SKIPPED, notes="same_language_or_direct")

    def documentary_lesson_valid():
        report = context_report
        if report is None:
            return True
        return not (report.get("limited") or report.get("fallback_used")
                    or report.get("grounded_ok") is False
                    or int(report.get("critical_unresolved", 0) or 0) > 0
                    or report.get("condition_extraction_failed"))

    prepared_quiz = None
    deferred_quiz = _DEFERRED_QUIZ.get()
    if (q.prepare_quiz and q.mode == "lesson" and q.chapter and deferred_quiz is not None
            and not q.prepare_only):
        evaluation = ActivityRequest(document_id=q.document_id, language=q.language,
                                     level=q.level, chapter=q.chapter, count=3)
        answer = course_preparation.measure(timings, "pedagogy", prepare_answer)
        orchestrator.record_trace(agents.AgentRole.PEDAGOGY, agents.AgentStatus.RAN,
                                  duration_ms=timings.get("pedagogy", 0), model=model.model_choice.get() or "")
        deferred_quiz["evaluation"] = evaluation
        deferred_quiz["source_chunks"] = recovery_passages
        deferred_quiz["gate"] = documentary_lesson_valid
    elif q.prepare_quiz and q.mode == "lesson" and q.chapter:
        evaluation = ActivityRequest(document_id=q.document_id, language=q.language,
                                     level=q.level, chapter=q.chapter, count=3)
        answer, prepared_quiz = course_preparation.prepare_chapter(
            prepare_answer, lambda: _prepare_quiz_item(evaluation, source_chunks=recovery_passages),
            timings=timings, gate=documentary_lesson_valid)
        orchestrator.record_trace(agents.AgentRole.PEDAGOGY, agents.AgentStatus.RAN,
                                  duration_ms=timings.get("pedagogy", 0), model=model.model_choice.get() or "")
        orchestrator.record_trace(
            agents.AgentRole.EVALUATION,
            agents.AgentStatus.RAN if prepared_quiz else agents.AgentStatus.FAILED,
            duration_ms=timings.get("evaluation", 0),
            model=((prepared_quiz or {}).get("origin") or {}).get("model_name", ""),
        )
    else:
        learner_turn = q.mode == "question" and not q.prepare_only
        if learner_turn:
            # The whole learner turn (reply, repairs, verification) holds background work.
            resource_manager.interactive_started()
        try:
            answer = course_preparation.measure(timings, "pedagogy", prepare_answer) if q.mode != "mindmap" else ""
        finally:
            if learner_turn:
                resource_manager.interactive_finished()
        orchestrator.record_trace(
            agents.AgentRole.PEDAGOGY,
            agents.AgentStatus.RAN if q.mode != "mindmap" else agents.AgentStatus.SKIPPED,
            duration_ms=timings.get("pedagogy", 0),
            model=model.model_choice.get() or "",
        )
    claims = []
    language_gate = {"status": "ok", "limited": False}
    if dossier is not None:
        if budgeted_claims is None and direct_question:
            claims = []  # a direct learner answer: course part and labelled outside part
        elif budgeted_claims is None:
            answer, claims = _cancellable(bridge.ground_answer, answer, dossier, q.language, original_question,
                                          preparing=q.prepare_only, lesson=q.mode == "lesson")
            if bridge.is_fallback_result(claims):
                # Never report a quoted-only degraded answer as limited=False.
                language_gate = {"status": "ok", "limited": True}
        else:
            claims = budgeted_claims
        if not answer:
            answer = ("Le support ne permet pas de confirmer une réponse fiable à ce passage."
                      if q.language == "fr" else "The material does not establish a reliable answer for this passage.")
        if answer and q.mode != "mindmap" and budgeted_claims is None:
            # Non-budgeted path only: teach_with_budget already applied the single
            # shared bilingual gate (RC-6, no double processing).
            gate_q = q.model_copy(update={"question": original_question})
            answer, claims, gate_status, gate_limited = _cancellable(
                bridge.apply_language_gate, gate_q, answer, claims,
                {**dossier, "evidence": dossier.get("source_evidence", dossier["evidence"])},
                lesson=q.mode in {"lesson", "next"}, preparing=q.prepare_only)
            language_gate = {"status": gate_status, "limited": bool(gate_limited)}
            if direct_question and gate_status == "language_fallback":
                # Never answer a learner question with page quotes (owner video 8).
                answer = _COURSE_SILENT["en" if q.language == "en" else "fr"]
                claims = []
        if prepared_quiz is not None:
            prepared_quiz = attach_and_complete_quiz(prepared_quiz, dossier, q.language, 3)
    if (answer and q.mode == "question" and not q.prepare_only
            and (adaptive is None or adaptive["intent"].value in {"question", "clarification_request", "off_topic"})):
        # After grounding and the language gate, so the labelled outside-course part is not
        # removed as "unsupported by the course" (it is announced as not coming from it).
        answer = _with_general_knowledge(answer, ldialogue.strip_board_wrapper(original_question), q.language)
    answer = agents.strip_internal_pedagogy_markers(answer) if answer else answer
    if answer and q.mode == "question":
        # Owner video 8: internal notices and raw-extract labels were spoken in answers.
        answer = _INTERNAL_ANSWER_NOTICE.sub("", answer).strip() or answer
    if answer and q.mode != "summary":
        answer = re.sub(r"(?m)^\s*#{1,4}\s*", "", answer)
        answer = re.sub(r"(?m)^\s*[-*•]\s+", "", answer)
        answer = re.sub(r"\n{3,}", "\n\n", answer).strip()
    turn = {"question": original_question, "mode": q.mode, "answer": answer, "language": q.language,
            "sources": sorted({p["page"] for p in passages}), "request_id": request_id}
    try:
        actual_provider = model.resolved_provider.get() or (
            "ollama" if not model.remote_consent.get() else model.remote_provider.get())
        trace = list(model.provider_trace.get() or [])
        turn["provider"] = actual_provider
        turn["provider_trace"] = trace
        turn["provider_fallback"] = bool(model.fallback_used.get())
        if model.fallback_reason.get():
            turn["provider_fallback_reason"] = model.fallback_reason.get()
    except Exception:
        turn.setdefault("provider", "ollama")
    if dossier is not None:
        bridge.attach_trace(turn, {**dossier, "evidence": dossier.get("source_evidence", dossier["evidence"])}, claims)
        if context_report is not None:
            turn["documentary"]["request_id"] = request_id
            if context_report.get("cooperation"):
                turn["documentary"]["cooperation"] = context_report["cooperation"]
                turn["documentary"]["cooperation"]["providers_used"] = list(model.provider_trace.get() or [])
                turn["documentary"]["cooperation"]["fallback_used"] = bool(model.fallback_used.get())
                turn["documentary"]["cooperation"]["provider"] = model.resolved_provider.get() or turn["documentary"]["cooperation"].get("provider", "ollama")
            if context_report.get("claim_categories"):
                turn["documentary"]["claim_categories"] = context_report["claim_categories"]
            turn["documentary"]["provider"] = model.resolved_provider.get() or context_report.get("provider", "ollama")
            turn["documentary"]["language"] = context_report.get("language", language_gate["status"])
            turn["documentary"]["context_budget"] = {
                **context_report,
                "language": context_report.get("language", language_gate["status"]),
                "limited": bool(context_report.get("limited") or language_gate["limited"]),
            }
            if context_report.get("segments"):
                turn["documentary"]["segments"] = context_report["segments"]
            if context_report.get("plan"):
                turn["documentary"]["pedagogical_plan"] = context_report["plan"]
            if context_report.get("addendum_used"):
                turn["documentary"]["addendum_used"] = True
            if context_report.get("fallback_used") or context_report.get("limited") or language_gate["limited"]:
                turn["documentary"]["limited"] = True
        else:
            turn["documentary"]["language"] = language_gate["status"]
            if language_gate["limited"]:
                turn["documentary"]["limited"] = True
    documentary_report = context_report or {}
    documentary_invalid = bool(dossier is not None and context_report is not None and (
        documentary_report.get("limited") or documentary_report.get("fallback_used")
        or documentary_report.get("grounded_ok") is False
        or int(documentary_report.get("critical_unresolved", 0) or 0) > 0
        or documentary_report.get("condition_extraction_failed")))
    if documentary_invalid:
        prepared_quiz = None
        if turn.get("documentary") is not None:
            turn["documentary"]["limited"] = True
    if deferred_quiz is not None and "evaluation" in deferred_quiz:
        deferred_quiz["dossier"] = dossier
        deferred_quiz["invalid"] = documentary_invalid
        turn["quiz_deferred"] = not documentary_invalid
    if turn.get("documentary") is not None:
        turn["documentary"]["speech_allowed"] = not documentary_invalid
    if q.source_mode == "ai":
        turn["source_mode"] = "ai"
    if q.mode == "summary":
        turn["sections"] = _summary_sections(answer, passages, q.language)
        turn["summary_length"] = q.summary_length
        if q.summary_focus:
            turn["summary_focus"] = q.summary_focus
    if web_sources:
        turn["web_sources"] = web_sources
    if q.conversational:
        turn["conversational"] = True
    visual_keywords = r"\b(schéma\w*|diagram\w*|frise\w*|chronolog\w*|graphique\w*|chart\w*|timeline\w*|dessin\w*|image\w*|illustrat\w*|carte\w*|map|infographi\w*|visuel\w*)\b"
    draw_keywords = r"\b(dessin\w*|image\w*|illustrat\w*|carte\w*|map|infographi\w*)\b"
    explicit_image_keywords = r"\b(?:cr[eé]\w*|g[eé]n[eè]r\w*|dessin\w*|fais|montre|produis)\b.{0,40}\b(?:image\w*|illustration\w*|infographi\w*|visuel\w*|dessin\w*)\b|\bimage\s+contextuelle\b"
    want_draw = bool(q.illustration or q.generate_image or re.search(draw_keywords, q.question, re.IGNORECASE))
    # Never auto-trigger external image generation just because the text provider is
    # a cloud provider (RC-4): only an explicit image request enables it.
    want_ai_image = bool(
        q.generate_image
        or re.search(explicit_image_keywords, q.question, re.IGNORECASE)
    )
    visual_requested = bool(q.visual or want_draw or q.mode in {"lesson", "mindmap"}
                            or re.search(visual_keywords, q.question, re.IGNORECASE))
    if adaptive is not None and not (q.visual or want_draw
                                     or re.search(visual_keywords, q.question, re.IGNORECASE)):
        visual_requested = False
    if not documentary_invalid and visual_requested:
        if want_draw and not q.illustration:
            q = q.model_copy(update={"illustration": True})
        cloud_visual_provider = (
            model.remote_provider.get()
            if dossier is not None and model.remote_consent.get()
            and model.remote_provider.get() in model.CHAT_PROVIDERS else None
        )
        turn["visual"] = course_preparation.measure(
            timings, "illustration", lambda: lesson_visual(q, passages, answer),
            provider=cloud_visual_provider)
        if not turn["visual"] and (q.visual or want_draw or want_ai_image):
            if len(q.pages) == 1:
                turn["visual"] = excerpt_visual(passages, q.pages[0], q.language)
            elif passages:
                turn["visual"] = excerpt_visual(passages, passages[0]["page"], q.language)
        if q.mode == "mindmap":
            if not turn["visual"]:
                raise HTTPException(502, "Le modèle ne fournit pas une carte valide pour ce support.")
            turn["answer"] = turn["visual"]["title"]
        if (q.illustration or want_draw or want_ai_image) and turn["visual"]:
            turn["illustration"] = True
        if want_ai_image and q.mode != "mindmap":
            ctx_text = "\n\n".join(p["text"][:800] for p in passages[:3])
            vis_title = (turn.get("visual") or {}).get("title") or (
                _course_units(q.document_id)[passages[0]["page"] - 1].get("title", "")
                if _course_units(q.document_id) and passages and passages[0]["page"] <= len(_course_units(q.document_id))
                else doc.get("name", "Cours")
            )
            img_meta = image_gen.generate_contextual_image(
                title=vis_title,
                context_text=ctx_text or answer,
                question=q.question,
                items=(turn.get("visual") or {}).get("items"),
                language=q.language,
                style="editorial",
                allow_remote=bool(
                    q.generate_image
                    or re.search(explicit_image_keywords, q.question, re.IGNORECASE)
                ),
            )
            if not turn.get("visual"):
                turn["visual"] = {
                    "kind": "diagram",
                    "title": vis_title[:100],
                    "page": passages[0]["page"] if passages else 1,
                    "items": img_meta.get("items") or [{"label": vis_title[:65], "detail": (answer or ctx_text)[:200]}],
                }
            turn["visual"].update(img_meta)
            turn["illustration"] = True
        elif turn.get("visual") and len(turn["visual"].get("items") or []) < 2 and q.mode != "mindmap":
            ctx_text = "\n\n".join(p["text"][:800] for p in passages[:3])
            turn["visual"]["items"] = image_gen.extract_interactive_items(
                turn["visual"].get("title") or doc.get("name", "Cours"),
                ctx_text or answer,
                turn["visual"].get("items"),
                q.language,
                max_items=4,
            )
        orchestrator.record_trace(
            agents.AgentRole.ILLUSTRATION,
            agents.AgentStatus.RAN if turn.get("visual") else agents.AgentStatus.SKIPPED,
            duration_ms=timings.get("illustration", 0),
            model=model.model_choice.get() or "",
        )
    if q.mode in {"lesson", "summary"} or turn.get("visual"):
        final_visual, composition_plan, quality_report = orchestrator.finalize_scene_and_quality(
            answer=answer,
            passages=passages,
            visual=turn.get("visual"),
            language=q.language,
            preparation=preparation,
            quiz=prepared_quiz,
            figures=figure_references,
        )
        if final_visual is not None:
            turn["visual"] = final_visual
        if composition_plan is not None:
            turn["composition"] = composition_plan
        turn["quality"] = quality_report.to_dict()
        turn["orchestration"] = timings.get("agents", [])
    if dossier is not None:
        current = bridge.documentary_routes.documentary_store.source_identity(q.document_id)[1]
        if current != dossier["revision"]:
            raise HTTPException(409, "Le support a changé pendant la préparation de la réponse.")
        bridge.trace_visual(turn)
    stream_deferred = None
    stream_perf = {"first_segment_ms": None}
    state_save_error = ""
    if (not q.prepare_only and q.mode in {"lesson", "question", "next"}
            and q.source_mode == "source"):
        try:
            if adaptive is not None:
                prior_state = adaptive["prior"]
                state_after = adaptive["state"]
                if (adaptive_generation and adaptive_generation.get("valid")
                        and adaptive_generation.get("reason") != "direct_reply"):
                    # A quiz correction or a repeat quotes questions: none becomes a check question.
                    preserve = bool(adaptive["action"].get("preserve_pending"))
                    state_after = ldialogue.update_pending_from_response(
                        state_after, answer, dialogue_evidence,
                        preserve_pending=preserve, language=q.language)
                    if not state_after.current_objective_id and state_after.pending_question_id:
                        state_after.current_objective_id = state_after.pending_question_id
                state_after.board_revision = _board_revision_for(
                    turn, q, learner_unit, prior_state.board_revision)
                _restore_hidden_pending(state_after, hidden_pending)
                lstate.update_checkpoint(state_after)
                if q.stream and q.conversational:
                    eval_only = adaptive["state"].copy()
                    eval_only.board_revision = prior_state.board_revision
                    stream_deferred = {
                        "mode": "adaptive", "prior": prior_state, "final": state_after,
                        "eval": eval_only, "intent": adaptive["intent"].value,
                        "action": adaptive["action"].get("name"),
                        "evaluation": adaptive["evaluation"].to_dict() if adaptive["evaluation"] else None,
                        "adaptive_generation": dict(adaptive_generation or {}),
                        "expected_revision": prior_state.revision,
                    }
                else:
                    if stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                        raise HTTPException(409, "Réponse remplacée par une demande plus récente.")
                    try:
                        saved = lstate.save_state(state_after, expected_revision=prior_state.revision)
                    except lstate.StaleLearnerStateError:
                        state_save_error = "stale"
                        raise
                    except Exception:
                        state_save_error = "error"
                        raise
                    public = lstate.public_state(saved)
                    public.update({
                        "intent": adaptive["intent"].value,
                        "action": adaptive["action"].get("name"),
                        "evaluation": adaptive["evaluation"].to_dict() if adaptive["evaluation"] else None,
                        "limited": bool(adaptive_generation and not adaptive_generation.get("valid")),
                        "validation_reason": (adaptive_generation or {}).get("reason"),
                        "repair_attempts": (adaptive_generation or {}).get("repair_attempts", 0),
                        "repair_reasons": (adaptive_generation or {}).get("repair_reasons", []),
                        "state_saved": True,
                    })
                    turn["pedagogy_state"] = public
                    if adaptive_generation and not adaptive_generation.get("valid"):
                        if turn.get("documentary") is not None:
                            turn["documentary"]["limited"] = True
            else:
                existing = state_before if state_before is not None else lstate.new_state(
                    q.document_id, session_key, unit_id=learner_unit, profile_id=profile_key,
                    objective_id=ldialogue._question_id(session_key, q.question or q.document_id),
                    teaching_stage="explain")
                initial_answer = turn.get("answer") or ""
                intro = q.mode in {"lesson", "next"} and _is_intro_chapter(q.question)
                if intro and _drop_questions(initial_answer):
                    initial_answer = turn["answer"] = answer = _drop_questions(initial_answer)
                final_q = _last_question_at_paragraph_end(initial_answer)
                if q.mode in {"lesson", "next"} and not final_q and not intro:
                    question = _lesson_check_question(q.question, initial_answer, existing,
                                                      dialogue_evidence, q.language)
                    if question:
                        updated_answer = turn.get("answer") or ""
                        if updated_answer and not updated_answer.rstrip().endswith((".", "!", "?")):
                            updated_answer = updated_answer.rstrip() + "."
                        turn["answer"] = f"{updated_answer} {question}".strip()
                        answer = turn["answer"]
                direct_reply = bool(adaptive_generation and adaptive_generation.get("reason") == "direct_reply")
                state_after = (existing.copy() if direct_reply else ldialogue.update_pending_from_response(
                    existing, answer, dialogue_evidence, language=q.language))
                if not state_after.current_objective_id:
                    state_after.current_objective_id = ldialogue._question_id(
                        session_key, q.question or q.document_id)
                state_after.board_revision = _board_revision_for(
                    turn, q, learner_unit, state_after.board_revision)
                if existing.pending_question is None and existing.attempt_count == 0:
                    state_after.last_intent = "initial"
                _restore_hidden_pending(state_after, hidden_pending)
                state_after.last_action = "teach_and_check" if state_after.pending_question else "teach"
                lstate.update_checkpoint(state_after)
                if q.stream and q.conversational:
                    eval_only = existing.copy()
                    stream_deferred = {
                        "mode": "initial", "prior": existing, "final": state_after,
                        "eval": eval_only, "intent": state_after.last_intent or "initial",
                        "action": state_after.last_action, "evaluation": None,
                        "adaptive_generation": dict(adaptive_generation or {}),
                        "expected_revision": existing.revision,
                    }
                else:
                    if stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                        raise HTTPException(409, "Réponse remplacée par une demande plus récente.")
                    try:
                        saved = lstate.save_state(state_after, expected_revision=existing.revision)
                    except lstate.StaleLearnerStateError:
                        state_save_error = "stale"
                        raise
                    except Exception:
                        state_save_error = "error"
                        raise
                    public = lstate.public_state(saved)
                    public.update({
                        "intent": state_after.last_intent or "initial",
                        "action": state_after.last_action,
                        "evaluation": None,
                        "limited": bool((turn.get("documentary") or {}).get("limited"))
                        or bool(adaptive_generation and not adaptive_generation.get("valid")),
                        "validation_reason": (adaptive_generation or {}).get("reason"),
                        "repair_attempts": (adaptive_generation or {}).get("repair_attempts", 0),
                        "repair_reasons": (adaptive_generation or {}).get("repair_reasons", []),
                        "state_saved": True,
                    })
                    turn["pedagogy_state"] = public
        except lstate.StaleLearnerStateError:
            state_save_error = "stale"
            turn["pedagogy_state"] = {"state_saved": False, "stale": True,
                                      "session_id": session_key, "unit_id": learner_unit}
        except Exception:
            state_save_error = state_save_error or "error"
            turn["pedagogy_state"] = {"state_saved": False, "error": True,
                                      "session_id": session_key, "unit_id": learner_unit}
    if state_save_error == "stale":
        raise HTTPException(409, "État élève mis à jour par une autre requête; réessayez.")
    if state_save_error:
        raise HTTPException(503, "Impossible d'enregistrer l'état élève; aucun historique n'a été écrit.")
    if q.prepare_only:
        plan = {"turn": turn, "source_preparation": preparation, "quiz": prepared_quiz,
                "orchestration": timings.get("agents", []),
                "documentary_valid": not documentary_invalid}
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if dossier is not None:
                revision = db.execute("SELECT revision FROM documentary_revisions WHERE document_id=?",
                                      (q.document_id,)).fetchone()
                if not revision or revision[0] != dossier["revision"]:
                    raise HTTPException(409, "Le support a changé pendant la préparation de la réponse.")
            db.execute("INSERT OR IGNORE INTO study_items VALUES (?,?,?,?,?)",
                       (chapter_plan_id, q.document_id, "prepared_lesson",
                        json.dumps(plan, ensure_ascii=False), store.timestamp()))
        timings["total"] = round(1000 * (perf_counter() - started))
        if prepared_quiz:
            timings["quiz_origin"] = prepared_quiz.get("origin")
        diagnostics.log_event("COURSE_PREPARATION", "Chapter prepared", page=q.chapter.start,
                              timings_ms=timings, quiz_ready=bool(prepared_quiz))
        return {"prepared_lesson_id": chapter_plan_id, "cached": False, "quiz_ready": bool(prepared_quiz),
                "documentary_valid": not documentary_invalid,
                "timings_ms": timings, "quality": turn.get("quality"), "orchestration": timings.get("agents", [])}
    if q.stream and q.conversational and stream_deferred is not None:
        def _is_active() -> bool:
            if stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                return False
            if q.session and _current_state_revision(q.document_id, session_key, learner_unit, profile_key) != stream_deferred.get("expected_revision", 0):
                return False
            return True

        def _reject(reason: str):
            turn["delivery"] = _delivery_state(
                "state_rejected" if reason == "state_update_rejected" else reason,
                request_id, validated=False)
            turn["pedagogy_state"] = {"state_saved": False, "stale": True,
                                      "delivery_status": turn["delivery"]["status"],
                                      "request_id": request_id}

        def _finalize_stream(delivered, reason="completed"):
            nonlocal response
            d = stream_deferred
            if not delivered:
                # Only a genuine interruption preserves the legitimate learner
                # evaluation. Superseded/cancelled/stale responses write nothing.
                if reason == "interrupted" and _is_active() and d["mode"] == "adaptive":
                    try:
                        lstate.save_state(d["eval"], expected_revision=d["prior"].revision)
                    except Exception:
                        pass
                return None, None
            if not _is_active():
                if _request_cancelled(request_id):
                    why = "cancelled"
                elif stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                    why = "superseded"
                else:
                    why = "state_update_rejected"
                _reject(why)
                return None, None
            try:
                saved = lstate.save_state(d["final"], expected_revision=d["prior"].revision)
            except lstate.StaleLearnerStateError:
                _reject("state_update_rejected")
                return None, None
            except Exception as exc:
                turn["pedagogy_state"] = {"state_saved": False, "error": True,
                                          "reason": type(exc).__name__,
                                          "delivery_status": "state_rejected"}
                turn["delivery"] = _delivery_state("state_rejected", request_id, validated=False)
                return None, None
            public = lstate.public_state(saved)
            ag = d["adaptive_generation"]
            public.update({
                "intent": d["intent"], "action": d["action"], "evaluation": d["evaluation"],
                "limited": bool(ag and not ag.get("valid")),
                "validation_reason": ag.get("reason"),
                "repair_attempts": ag.get("repair_attempts", 0),
                "repair_reasons": ag.get("repair_reasons", []),
                "state_saved": True, "delivery_status": "transmitted",
            })
            turn["pedagogy_state"] = public
            turn["performance"] = {
                "buffer_strategy": "buffered_validated_ndjson",
                "request_id": request_id,
                "generation_ms": ag.get("generation_ms") or timings.get("pedagogy"),
                "first_validated_segment_ms": stream_perf.get("first_segment_ms"),
                "first_validated_sentence_ms": stream_perf.get("first_validated_segment_ms"),
                "total_response_ms": round((perf_counter() - started) * 1000),
                "first_audio_ms": None, "audio_heard": False,
                "ttft_ms": None, "incremental_tokens": False,
            }
            if ag and not ag.get("valid") and turn.get("documentary") is not None:
                turn["documentary"]["limited"] = True
            return saved, public

        def stream_events():
            finalized = False
            answer_text = turn.get("answer") or ""
            sentences, _ = _extract_ready_sentences(answer_text)
            if not sentences and answer_text:
                sentences = [answer_text]

            def _failure_code() -> str:
                if _is_active():
                    return ""
                if _request_cancelled(request_id):
                    return "cancelled"
                if stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                    return "superseded"
                return "state_update_rejected"

            def _event(payload: dict) -> str:
                return json.dumps({**payload, "request_id": request_id, "session": session_key},
                                  ensure_ascii=False) + "\n"

            try:
                failure = _failure_code()
                if failure:
                    _reject(failure)
                    yield _event({"type": "error", "value": failure})
                    return
                if answer_text:
                    stream_perf["first_segment_ms"] = round((perf_counter() - started) * 1000)
                    yield _event({"type": "delta", "value": answer_text})
                validated_sentences = []
                for sentence in sentences:
                    failure = _failure_code()
                    if failure:
                        _reject(failure)
                        yield _event({"type": "error", "value": failure})
                        return
                    ok, cleaned, reason = progressive_delivery.validate_segment(
                        sentence, language=q.language)
                    if not ok:
                        turn.setdefault("progressive_rejected", []).append({"reason": reason})
                        continue
                    validated_sentences.append(cleaned)
                    if len(validated_sentences) == 1:
                        stream_perf["first_validated_segment_ms"] = round((perf_counter() - started) * 1000, 1)
                    yield _event({"type": "sentence", "value": cleaned, "validated": True,
                                  "segment_index": len(validated_sentences) - 1,
                                  "total_segments": len(sentences),
                                  "request_id": request_id})
                saved, _public = _finalize_stream(True)
                if saved is None:
                    failure = "state_update_rejected"
                    if _request_cancelled(request_id):
                        failure = "cancelled"
                    elif stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
                        failure = "superseded"
                    _reject(failure)
                    yield _event({"type": "error", "value": failure})
                    return
                finalized = True
                turn["delivery"] = _delivery_state("transmitted", request_id)
                turn["delivery"]["finalized_revision"] = True
                _flush_pending_playback(turn, q.document_id, q.session or session_key, request_id)
                key = _persist_turn(q.document_id, q.session, turn, new_key=session_key)
                stream_response = {**turn, "session": key}
                if preparation is not None:
                    stream_response["source_preparation"] = preparation
                if prepared_quiz:
                    stream_response["prepared_quiz_id"] = store.save(q.document_id, "quiz", prepared_quiz)
                yield _event({"type": "complete", "turn": stream_response})
            except GeneratorExit:
                if not finalized:
                    _finalize_stream(False, "interrupted")
                raise
            except Exception:
                if not finalized:
                    try:
                        _finalize_stream(False, "interrupted")
                    except Exception:
                        pass
                raise
            finally:
                _release_request(stream_scope, stream_token, request_id)

        return StreamingResponse(stream_events(), media_type="application/x-ndjson")
    if stream_scope is not None and not _request_is_current(stream_scope, stream_token, request_id):
        raise HTTPException(409, "Réponse remplacée par une demande plus récente.")
    turn["delivery"] = _delivery_state("server_response", request_id)
    turn["performance"] = {"buffer_strategy": "non_stream",
                           "request_id": request_id,
                           "total_response_ms": round((perf_counter() - started) * 1000),
                           "first_audio_ms": None, "audio_heard": False}
    _flush_pending_playback(turn, q.document_id, q.session or session_key, request_id)
    key = _persist_turn(q.document_id, q.session, turn, new_key=session_key)
    response = {**turn, "session": key}
    if preparation is not None:
        response["source_preparation"] = preparation
    if prepared_quiz:
        response["prepared_quiz_id"] = store.save(q.document_id, "quiz", prepared_quiz)
    _release_request(stream_scope, stream_token, request_id)
    return response


@router.post("/tutor/cancel")
def tutor_cancel(q: CancelTutorRequest):
    """Propagate an explicit client cancellation/supersession to in-flight work."""
    aborted = _mark_request_cancelled(q.request_id)
    return {"cancelled": True, "request_id": q.request_id, "active_inference_aborted": aborted}


@router.post("/tutor/playback")
def tutor_playback(q: PlaybackEventRequest):
    """Record client-reported playback lifecycle without equating it to comprehension."""
    if not q.session:
        return {"updated": False, "reason": "session_missing"}
    profile_key = store.profile.get()
    token = store.profile.set(profile_key) if profile_key is not None else None
    try:
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            turns = store.read_item(db, q.document_id, "session", q.session)
            if not isinstance(turns, list):
                return {"updated": False, "reason": "session_not_found"}
            target = next((t for t in reversed(turns) if t.get("request_id") == q.request_id), None)
            if target is None:
                with _REQUEST_LOCK:
                    pending = _PENDING_PLAYBACK.setdefault((q.document_id, q.session, q.request_id), [])
                    if len(pending) < 16:
                        pending.append({"event": q.event, "elapsed_ms": q.elapsed_ms})
                    if len(_PENDING_PLAYBACK) > 256:
                        for old in list(_PENDING_PLAYBACK)[: len(_PENDING_PLAYBACK) - 256]:
                            _PENDING_PLAYBACK.pop(old, None)
                return {"updated": False, "reason": "turn_not_found", "buffered": True}
            delivery = _apply_playback_event(target, q.event, q.elapsed_ms)
            store.update_item(db, q.session, turns)
            return {"updated": True, "request_id": q.request_id, "event": q.event,
                    "audio_heard": bool(delivery.get("audio_heard")),
                    "playback_status": delivery.get("playback_status")}
    finally:
        if token is not None:
            store.profile.reset(token)


def _delivery_plan(turn: dict, segments: list[str], language: str = "") -> list[dict]:
    """Plan items for a lesson delivered from cache: one item per delivered segment.

    Objectives come from the documentary segment report when it lines up one-to-one with
    the delivered segments; otherwise from the first sentence of each delivered segment.
    """
    report = ((turn.get("documentary") or {}).get("segments") or []) if isinstance(turn, dict) else []
    objectives = [str(item.get("objective") or "").strip() for item in report if isinstance(item, dict)]
    language = language or (str(turn.get("language") or "") if isinstance(turn, dict) else "")
    if language == "en":
        # Agent 7: a lesson prepared before plan titles were translated still holds the
        # French course titles; the plan then uses the lesson's own English sentences.
        from . import documentary_integration as bridge, language_quality
        if any(bridge.foreign_label(objective, "en")
               or language_quality.sentence_language(objective) == "fr" for objective in objectives):
            objectives = []
    if len(objectives) != len(segments) or not all(objectives):
        objectives = []
        for text in segments:
            clean = re.sub(r"\[Page \d+\]", " ", str(text))
            first = re.split(r"(?<=[.!?])\s+", " ".join(clean.split()))[0].strip(" .:-—*")
            objectives.append(first[:96])
    return [{"order": index + 1, "total": len(segments), "objective": objective}
            for index, objective in enumerate(objectives) if objective]


def _run_deferred_quiz(job: dict, document_id: str):
    """Prepare the chapter quiz after `complete` (P1 follow-up). Returns the stored quiz id or None."""
    if not job or "evaluation" not in job or job.get("invalid"):
        return None
    from . import documentary_integration as bridge
    gate = job.get("gate")
    if gate is not None and not gate():
        diagnostics.log_event("COURSE_PREPARATION", "Deferred quiz skipped", reason="lesson_quality_gate")
        return None
    from . import resource_manager
    token = model.resource_priority.set(resource_manager.Priority.P1_PREPARATION)
    try:
        quiz = course_preparation.measure({}, "evaluation", lambda: course_preparation._prepare_evaluation(
            lambda: _prepare_quiz_item(job["evaluation"], source_chunks=job.get("source_chunks"))))
    finally:
        model.resource_priority.reset(token)
    if not quiz:
        return None
    if job.get("dossier") is not None:
        quiz = attach_and_complete_quiz(quiz, job["dossier"], job["evaluation"].language,
                                        job["evaluation"].count)
        if quiz is None:
            return None
    return store.save(document_id, "quiz", quiz)


FIRST_PART_MAX_CHARS = 200


# Owner decision (2026-12-21): "j'aimerais aussi que le professeur arrive à répondre aux
# questions générales" (e.g. "Entra ID joue-t-il le rôle d'Active Directory ?", which the
# MD-102 course does not discuss). When the course does not answer a learner's question,
# a cloud model (never the local 3B, which invents too much) adds a short answer from
# general knowledge, always announced as being outside the course.
_NOT_IN_COURSE = re.compile(
    r"ne permet pas de répondre|le (?:cours|support|passage)[^.?!]{0,40}?\bne\s+(?:parle|décrit|dit|mentionne|"
    r"précise|traite|présente|aborde|compare|explique)\w*\s+pas|n['’]est pas (?:abordé|traité|décrit|mentionné)"
    r"|(?:course|material|passage)[^.?!]{0,40}?\bdoes not (?:answer|say|describe|mention|cover|discuss)", re.I)
_GENERAL_PREFIX = {"fr": "En dehors du cours : ", "en": "Outside the course: "}


def _general_knowledge_prompt(question, language):
    if language == "en":
        return ("A student asked: \"" + question + "\". The course material does not answer it. Answer in 2 or 3 "
                "short spoken sentences from accurate, widely established general knowledge. If you are not "
                "sure, say so. Never say it comes from the course. No list, no Markdown.")
    return ("Un élève demande : « " + question + " ». Le support du cours ne répond pas à cette question. Réponds "
            "en 2 ou 3 phrases courtes, à l'oral, en français, avec des connaissances générales exactes et "
            "largement établies. Si tu n'es pas sûr, dis-le. Ne dis jamais que cela vient du cours. "
            "Pas de liste, pas de Markdown.")


def _with_general_knowledge(answer, question, language):
    language = language if language in {"fr", "en"} else "fr"
    if not question or not _NOT_IN_COURSE.search(answer or "") or any(
            marker.strip() in (answer or "")
            for marker in (*_OUTSIDE_PREFIX.values(), *_COURSE_SILENT.values())):
        return answer
    # Owner decision 2026-12-22: same behaviour for the local and the online teacher.
    used = model.fallback_used.set(False)
    try:
        general = _short_dialogue_generate(_general_knowledge_prompt(question, language))
        fell_back = model.fallback_used.get()
    except Exception:
        general, fell_back = "", True
    finally:
        model.fallback_used.reset(used)
    general = re.sub(r"[*#`]+", "", str(general or "")).strip()
    if fell_back or len(general.split()) < 5:
        return answer  # no usable answer
    diagnostics.log_event("GENERAL_KNOWLEDGE", "Answer outside the course added", provider=model.remote_provider.get() if model.remote_consent.get() else "ollama",
                          words=len(general.split()))
    addition = _GENERAL_PREFIX[language] + general
    parts = re.split(r"(?<=[.!?])\s+", answer.strip())
    if len(parts) > 1 and parts[-1].endswith("?"):
        return " ".join(parts[:-1] + [addition, parts[-1]])
    return answer.strip() + " " + addition


_ADAPTIVE_NOT_IN_PASSAGE = {
    "fr": "Le passage du cours que nous étudions ne permet pas de répondre à cela avec certitude.",
    "en": "The part of the course we are studying does not answer that with certainty.",
}
# Owner video 12 (22 Dec, 22:59 and 23:04): the learner was ANSWERING the professor's
# question ("on continue", a partial answer), and heard "the course does not answer that
# with certainty" twice. That sentence answers a question; a reply gets a neutral re-prompt.
_ADAPTIVE_TAKE_AGAIN = {"fr": "Reprenons cette question ensemble.",
                        "en": "Let's go over this question together."}
# Coaching addressed to the learner ("Essaie de…", "Pense à…", "Bien sûr, on continue.")
# states nothing about the course: it is not sent to the fact verifier.
_COACHING = re.compile(
    r"^(?:essaie|essaye|pense|penses|dis-moi|redis-moi|rappelle-toi|prends|relis|regarde|observe|"
    r"reprends|reformule|imagine|bien sûr|très bien|d.accord|pas de souci|pas de problème|on continue|"
    r"allons-y|try|think|tell me|remember|take|look|go back|rephrase|of course|sure|okay|ok|no problem|"
    r"let.s (?:continue|go on|try))\b", re.I)


def _learner_reply_is_question(text):
    text = str(text or "").strip()
    return text.endswith("?") or bool(re.match(
        r"(?i)^(?:pourquoi|comment|qu.est|quel|quelle|quels|quelles|est-ce|c.est quoi|peux-tu|"
        r"why|how|what|which|who|when|where|can you|could you|is it|are there|does|do)\b", text))


_RESTATE_STOP = frozenset("""
le la les un une des du de d l au aux et ou en dans sur pour par avec sans est sont a ont qui que
quoi dont ce cet cette ces se sa son ses leur leurs il elle ils elles on nous vous tu je ne pas plus
tres bien aussi donc ainsi c s n qu y the a an of to in on for by with without is are was were be
it its this that these those and or not as at from which who their there
""".split())


def _restate_words(text):
    words = re.findall(r"[0-9a-zà-öø-ÿ]+", str(text or "").casefold())
    return {word for word in words if word not in _RESTATE_STOP and (len(word) > 2 or word.isdigit())}


def _restates_source(sentence, evidence_sentences):
    words = _restate_words(sentence)
    if len(words) < 2:
        return False
    return any(words <= _restate_words(item) for item in evidence_sentences)


# Round 10 owner video test 2: an answer to "c'est quoi la GPM ?" ran to 309 tokens (a
# long invented scenario) and, with its verification, kept the learner waiting ~25 s on the
# GTX 1070 (~41 tokens/s). A spoken dialogue reply is asked for in 2 to 4 short sentences:
# its output is bounded accordingly, and a reply cut by the bound keeps whole sentences.
ADAPTIVE_OUTPUT_TOKENS = int(os.getenv("PROFESSEUR_ADAPTIVE_OUTPUT_TOKENS", "170") or 170)


# Owner decision 2026-12-22: "quand on pose la question, il ne faut pas qu'il y ait de
# blocus pour répondre … enlever tous les blocages", for every course. A learner question
# is answered directly: what the course supports is said as the course's; what it does not
# is said under "En dehors du cours :" (local and cloud teachers alike, owner 2026-12-22),
# instead of being refused, stripped, or replaced by sentences of the page.
_INTERNAL_ANSWER_NOTICE = re.compile(
    r"(?:Certains passages sont présentés sous forme d.extraits ou restent à vérifier\.?|"
    r"Some passages are quoted directly or still require verification\.?|"
    r"Extrait essentiel du support\s*:\s*|Essential excerpt from the material\s*:\s*)\s*", re.I)
_OUTSIDE_PREFIX = {"fr": "En dehors du cours : ", "en": "Outside the course: "}
_SOCIAL_PHRASE = re.compile(
    r"^(?:pas\s+de\s+(?:souci|probl[èe]me)|bien\s+s[ûu]r|d['’]accord|tr[èe]s\s+bien|bonne\s+question|"
    r"je\s+reprends|reprenons|allons-y|volontiers|avec\s+plaisir|no\s+problem|of\s+course|sure|"
    r"good\s+question|let['’]s\s+go|let\s+me\s+(?:explain|go\s+over)|okay|alright)\b", re.I)
_COURSE_SILENT = {"fr": "Le cours n'en parle pas directement.",
                  "en": "The course does not cover this directly."}


def _learner_question_prompt(question, passages, recent, language, level=""):
    excerpts = "\n".join(f"[Page {p.get('page', '?')}] {str(p.get('text') or '')[:900]}"
                          for p in (passages or [])[:6])
    history = " ".join(
        f"{turn.get('question', '')} → {str(turn.get('answer') or '')[:200]}"
        for turn in (recent or [])[-2:] if isinstance(turn, dict))
    if level:
        history = f"(niveau de l'élève / learner level: {level}) {history}"
    if language == "en":
        return ("You are a teacher answering a student's question out loud.\n"
                f"Course excerpts:\n{excerpts}\n\nRecent lesson: {history}\n\n"
                f"Student question: {question}\n\n"
                "Answer the question itself in 2 to 4 short spoken sentences, in English. Use the excerpts "
                "first; if they do not answer, answer from accurate, widely established knowledge. Do not "
                "recite unrelated parts of the excerpts. No list, no Markdown, no page numbers.")
    return ("Tu es un professeur qui répond à voix haute à la question d'un élève.\n"
            f"Extraits du cours :\n{excerpts}\n\nLeçon récente : {history}\n\n"
            f"Question de l'élève : {question}\n\n"
            "Réponds à la question elle-même en 2 à 4 phrases courtes, à l'oral, en français. Appuie-toi "
            "d'abord sur les extraits ; s'ils ne répondent pas, réponds avec des connaissances générales "
            "exactes et largement établies. Ne récite pas des parties des extraits sans rapport avec la "
            "question. Pas de liste, pas de Markdown, pas de numéro de page.")


def _sentence_in_course(sentence, evidence_text):
    from . import documentary_integration as bridge
    concepts = set(ldialogue._concepts(sentence)) - ltransitions._GROUNDING_META
    allowed = set(ldialogue._concepts(evidence_text)) - ltransitions._GROUNDING_META
    if len(concepts) >= 2 and not (concepts & allowed):
        return False
    return bridge._novel_content_share(sentence, evidence_text) < bridge._NOVELTY_MAX_SHARE


def _explain_again_request(said, history, language):
    last = next((str(turn.get("answer") or "") for turn in reversed(history or []) if isinstance(turn, dict)
                 and str(turn.get("answer") or "").strip()), "")
    topic = " ".join(last.split()[:60])
    if language == "en":
        return (f"{said} Explain again, more simply and with a short example from the course, what you just said"
                + (f": {topic}" if topic else "."))
    return (f"{said} Réexplique plus simplement, avec un court exemple du cours, ce que tu viens de dire"
            + (f" : {topic}" if topic else "."))


def _repeat_last_answer(history, language):
    last = next((str(turn.get("answer") or "").strip() for turn in reversed(history or []) if isinstance(turn, dict)
                 and str(turn.get("answer") or "").strip()), "")
    if not last:
        return None
    return ("Of course, I repeat: " if language == "en" else "Bien sûr, je répète : ") + last


def quiz_correction(document_id, said, language="fr"):
    """Owner (23 Dec 06:18 UTC): "si je lui dis où j'ai mal répondu à une question, il peut me
    donner la réponse." The last graded quiz of the course gives the learner's wrong answers
    and the right ones (deterministic: the quiz key and its explanation)."""
    recent_since = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    graded = next((row["payload"] for row in store.items(document_id, "quiz")
                   if (row["payload"].get("result") or {}).get("details")
                   and str(row.get("updated") or "") >= recent_since), None)  # a quiz of this sitting
    if not graded:
        return None
    details = graded["result"]["details"]
    number = re.search(r"\b(?:question|n[°o]|num[ée]ro)\s*(\d{1,2})\b", said, re.I)
    if number and 1 <= int(number.group(1)) <= len(details):
        chosen = [(int(number.group(1)), details[int(number.group(1)) - 1])]
    else:
        chosen = [(index, row) for index, row in enumerate(details, 1) if not row.get("correct")]
    if not chosen:
        return ("You answered every question of the last quiz correctly. Well done! Ask me about any point you want to review."
                if language == "en" else
                "Tu as bien répondu à toutes les questions du dernier quiz, bravo ! Demande-moi un point si tu veux le revoir.")
    parts = []
    for index, row in chosen[:3]:
        question = str(row.get("question") or "").strip()
        expected = str(row.get("expected_text") or row.get("answer") or "").strip()
        given = str(row.get("chosen_text") or "").strip()
        why = re.sub(r"['\"\]\}\)]+$", "", str(row.get("explanation") or "").strip()).strip()
        if why and not why.endswith((".", "!", "?")):
            why += "."
        if language == "en":
            line = f"Question {index}, \"{question}\": "
            line += (f"you answered \"{given}\", " if given and not row.get("correct") else "")
            line += f"the right answer is \"{expected}\"."
        else:
            line = f"Question {index}, « {question} » : "
            line += (f"tu as répondu « {given} », " if given and not row.get("correct") else "")
            line += f"la bonne réponse est « {expected} »."
        if why:
            line += " " + why
        parts.append(line)
    head = "No problem, let's correct it together. " if language == "en" else "Pas de souci, on corrige ensemble. "
    tail = (" Ask me if you want me to explain one of these points again." if language == "en"
            else " Demande-moi si tu veux que je réexplique un de ces points.")
    return head + " ".join(parts) + tail


def _question_passages(question, chunks, passages, limit=2):
    """The passages of the whole course that match the question, then the current ones.

    A question asked during a page or a chapter was answered from that page alone: asked which
    planet is closest to the Sun, the local teacher invented an answer that page 2 gives.
    """
    current = list(passages or [])
    known = " ".join(" ".join(str(p.get("text") or "").split()) for p in current)
    found = [chunk for chunk in core.retrieve(chunks or [], question, limit)
             if " ".join(str(chunk.get("text") or "").split()) not in known]
    return found + current


_FACT_QUESTION = re.compile(
    r"^\W*(?:(?:et|mais|and|but|so)\s+)?(?:quel(?:le)?s?|qui|combien|quand|o[ùu]|which|who|what|when|where|how\s+(?:many|much|long))\b",
    re.I)


def _course_sentence_answering(question, passages):
    """The one course sentence that says everything a factual question asks about, or ""."""
    from . import documentary_integration as bridge
    asked = bridge._topic_stems(question)
    if len(asked) < 2 or not _FACT_QUESTION.search(str(question or "")):
        return ""
    found = []
    for passage in passages or []:
        for sentence in bridge.SENTENCE.split(str(passage.get("text") or "")):
            lines = [line.strip() for line in sentence.splitlines() if line.strip()]
            # A page title has no full stop: it is not the beginning of the sentence below it.
            while len(lines) > 1 and lines[1][:1].isupper() and asked <= bridge._topic_stems(" ".join(lines[1:])):
                lines = lines[1:]
            sentence = " ".join(" ".join(lines).split())
            if asked <= bridge._topic_stems(sentence) and len(sentence.split()) <= 30 and not sentence.endswith("?"):
                found.append(sentence)
    return found[0] if len(set(found)) == 1 else ""


def _says_the_same(answer, sentence, question):
    """True when the answer holds at least one word or number that the sentence adds to the question."""
    from . import documentary_integration as bridge

    def facts(text):
        return bridge._topic_stems(text) | set(re.findall(r"\d+", str(text or "")))
    added = facts(sentence) - facts(question)
    return not added or bool(added & facts(answer))


def answer_learner_question(question, passages, recent, language="fr", level="", report=None):
    """A direct answer to the learner's question, never blocked (see _OUTSIDE_PREFIX)."""
    from . import documentary_integration as bridge
    from . import language_quality
    language = language if language in {"fr", "en"} else "fr"
    provider = model.remote_provider.get()
    cloud = bool(model.remote_consent.get() and provider in model.CHAT_PROVIDERS)
    used = model.fallback_used.set(False)
    try:
        raw = _short_dialogue_generate(_learner_question_prompt(question, passages, recent, language, level))
        fell_back = model.fallback_used.get()
    except model.GenerationCancelled:
        raise
    except Exception:
        raw, fell_back = "", True
    finally:
        model.fallback_used.reset(used)
    text = agents.strip_internal_pedagogy_markers(direct_spoken_answer(raw or ""))
    text = re.sub(r"\[(?:Page|p\.)\s*\d+\]", "", re.sub(r"[*#`]+", "", text or "")).strip()
    evidence_text = " ".join(str(p.get("text") or "") for p in passages or [])
    inside, outside, foreign = [], [], 0
    for sentence in (part.strip() for part in bridge.SENTENCE.split(text) if part.strip()):
        if sentence.endswith("?"):
            continue
        if language_quality.sentence_language(sentence) not in (language, "unknown"):
            foreign += 1
            continue  # never answer in another language than the learner's
        if len(sentence.split()) <= 7 and _SOCIAL_PHRASE.search(sentence):
            # "Pas de souci, je reprends." is how a teacher talks, not a claim outside the course.
            inside.insert(0, sentence) if not inside else None
            continue
        (inside if _sentence_in_course(sentence, evidence_text) else outside).append(sentence)
    # The small local model sometimes recites the lesson instead of answering. When one course
    # sentence holds the answer and the reply misses it, the course answers.
    course_says = _course_sentence_answering(question, passages)
    if course_says and not _says_the_same(" ".join(inside + outside), course_says, question):
        inside = [("The course gives the answer: " if language == "en" else "Le cours donne la réponse : ") + course_says]
        outside = []
    # Owner decision 2026-12-22: "il ne faut pas qu'il y ait de différence entre le modèle
    # local et le online modèle": the local teacher answers outside the course too, labelled.
    allow_outside = not fell_back
    parts = inside[:]
    if outside and allow_outside:
        if not inside:
            parts.append(_COURSE_SILENT[language])
        parts.append(_OUTSIDE_PREFIX[language] + " ".join(outside))
    if not parts:
        parts.append(_COURSE_SILENT[language])
    if report is not None:
        report.update({"provider": provider if cloud else "ollama", "foreign_dropped": foreign,
                       "limited": bool(foreign and not inside and not (outside and allow_outside)),
                       **({"language": "language_fallback"} if foreign and not inside
                          and not (outside and allow_outside) else {})})
    diagnostics.log_event("LEARNER_QUESTION", "Question answered directly", inside=len(inside),
                          outside=len(outside) if allow_outside else 0,
                          dropped=0 if allow_outside else len(outside), provider=provider if cloud else "ollama")
    return " ".join(parts)


def _short_dialogue_generate(prompt):
    from . import documentary_integration as bridge
    token = model.max_tokens.set(ADAPTIVE_OUTPUT_TOKENS)
    try:
        raw = core.generate(prompt)
        if raw and model.generation_limited.get():
            raw = bridge._complete_sentences(raw) or raw
        return raw
    finally:
        model.max_tokens.reset(token)


def _verify_adaptive_facts(answer, dossier, q, state):
    """R8C-NEW-17: verify the factual sentences of an adaptive (dialogue) reply.

    The adaptive validator only checks that each sentence shares one concept with the
    evidence, so "La planète la plus proche du Soleil est Vénus" passed (the course says
    Mercure; real run, 12/12). Declarative sentences now go through the same
    sentence-level documentary verifier as lessons; unsupported ones are removed, and a
    reply left with no verified fact says so plainly instead of inventing. Questions
    (the restated pending question) are kept as they are.
    """
    from . import documentary_integration as bridge
    sentences = [part.strip() for part in bridge.SENTENCE.split(answer or "") if part.strip()]
    facts = [sentence for sentence in sentences
             if not sentence.endswith("?") and not _COACHING.match(sentence)
             and len([word for word in sentence.split() if any(ch.isalpha() for ch in word)]) >= 4]
    # A sentence whose every content word occurs in ONE evidence sentence restates the
    # source; it is accepted without a model call (the small local verifier sometimes
    # labels verbatim course sentences as "additional knowledge").
    evidence_sentences = [part for item in dossier.get("evidence", []) if isinstance(item, dict)
                          for part in bridge.SENTENCE.split(str(item.get("text") or "")) if part.strip()]
    approved = {fact for fact in facts if getattr(q, "mode", None) != "next" and _restates_source(fact, evidence_sentences)}
    remaining = [fact for fact in facts if fact not in approved]
    if remaining:
        _text, claims = bridge.ground_answer(" ".join(remaining), dossier, q.language, q.question)
        approved |= {claim["text"] for claim in claims if claim.get("validation_status") == "validated"}
    kept = [sentence for sentence in sentences if sentence not in facts or sentence in approved]
    report = {"checked": len(facts), "approved": sum(1 for fact in facts if fact in approved),
              "removed": [fact[:160] for fact in facts if fact not in approved][:6]}
    coaching = [sentence for sentence in kept if sentence not in facts and not sentence.endswith("?")
                and _COACHING.match(sentence)]
    if report["approved"] == 0:
        code = "en" if q.language == "en" else "fr"
        notice = (_ADAPTIVE_NOT_IN_PASSAGE if _learner_reply_is_question(q.question) else _ADAPTIVE_TAKE_AGAIN)[code]
        questions = [sentence for sentence in kept if sentence.endswith("?")]
        # one question: the restated pending one; coaching, when there is some, replaces the notice
        kept = (coaching[-2:] if coaching else [notice]) + questions[-1:]
        pending = (state.pending_question or "").strip() if state is not None else ""
        if pending and not any(sentence.endswith("?") for sentence in kept):
            kept.append(pending)
    return " ".join(kept), report


def _attach_board_slide(packet, state=None):
    """Agent 3 (VPB v1, behind PROFESSEUR_AGENT3_BOARD=1): the board slide for this segment,
    built only from the segment's own validated words (app.illustration_plan)."""
    if os.getenv("PROFESSEUR_AGENT3_BOARD") != "1" or not packet.get("text"):
        return
    try:
        from . import illustration_plan
        slide = illustration_plan.board_slide(packet["text"])
        slide.pop("source", None)
        packet["illustration"] = slide
        packet["board_blocks"] = illustration_plan.board_blocks(packet["text"])
        sentences_rows = illustration_plan.sentence_visuals(packet["text"])
        try:
            from . import lesson_images
            lesson_images.attach(sentences_rows, (state or {}).get("image_scope"))
        except Exception as exc:  # the board keeps its verified drawing
            diagnostics.log_event("AGENT3_IMAGES", "Pictures not attached", level="WARNING", error=type(exc).__name__)
        packet["board_sentences"] = sentences_rows
        if state is not None:
            state["board_text"] = (state.get("board_text", "") + " " + packet["text"]).strip()
            packet["concept_map"] = illustration_plan.concept_map(state["board_text"])
    except Exception as exc:  # the lesson never stops for a board problem
        diagnostics.log_event("AGENT3_BOARD", "Slide not built", level="WARNING", error=str(exc)[:120])


# Owner remark (23 Dec, 04:07 UTC): "il pose des questions même sur les introductions". An
# introduction presents the course (scenario, objectives); the professor asks nothing there
# and the learner goes on to the first real chapter.
_INTRO_TITLE = re.compile(
    r"^\W*(?:#+\s*)?(?:(?:chapitre|unit[ée]|module|chapter|unit)\s*\d*\s*[:.\-–]?\s*)?(?:\d+[.)]?\s*)?"
    r"(?:introduction|intro\b|pr[ée]sentation\s+(?:du\s+cours|g[ée]n[ée]rale|du\s+module)|aper[çc]u\s+du\s+cours|"
    r"course\s+(?:introduction|overview)|overview\b|welcome\b|bienvenue\b)", re.I)


def _is_intro_chapter(question, first_text=""):
    title = ""
    match = _CHAPTER_TITLE.search(str(question or ""))
    if match:
        title = match.group(1)
    elif len(str(question or "")) <= 90:
        title = str(question or "")
    return bool(_INTRO_TITLE.match(title.strip()) or _INTRO_TITLE.match(str(first_text or "").strip()[:80]))


def _drop_questions(text):
    """The text without its question sentences; paragraph breaks are kept."""
    paragraphs = []
    for paragraph in re.split(r"(\n+)", str(text or "").strip()):
        if paragraph.startswith("\n"):
            paragraphs.append(paragraph)
            continue
        sentences = re.split(r"(?<=[.!?])[ \t]+", paragraph)
        paragraphs.append(" ".join(s for s in sentences if not re.sub(r"\[(?:Page|p\.)\s*\d+\]", "", s).rstrip().endswith("?")))
    result = re.sub(r"\n{3,}", "\n\n", "".join(paragraphs)).strip()
    return result


def _review_spoken_text(text, state, rid, segment_id=""):
    """Agents 6 and 7 on one piece of lesson text, before it is shown and spoken."""
    if state.get("intro_chapter") and "?" in str(text or ""):
        unasked = _drop_questions(text)
        if unasked:
            text = unasked
            diagnostics.log_event("AGENT6_QUALITY", "Lesson segment reviewed", request_id=rid,
                                  segment=segment_id, findings="intro_question_dropped")
    # Agent 6: accuracy and consistency of what is said, before it is shown and spoken
    try:
        from . import quality_agent
        text, findings = quality_agent.review_segment(text, state.get("qc_facts"), state.setdefault("qc_spoken", set()),
                                                     state.get("language", "fr"))
        if findings:
            diagnostics.log_event("AGENT6_QUALITY", "Lesson segment reviewed", request_id=rid,
                                  segment=segment_id, findings=",".join(findings[:6]))
    except Exception as exc:  # the lesson never stops for a quality check
        diagnostics.log_event("AGENT6_QUALITY", "Review skipped", level="WARNING", error=type(exc).__name__)
    try:  # Agent 7: the English term beside a translated acronym, course translation slips
        from . import translation_agent
        text, changes = translation_agent.localize_segment(text, state.get("language", "fr"),
                                                           state.setdefault("l10n_seen", set()))
        if changes:
            diagnostics.log_event("AGENT7_TRANSLATION", "Lesson segment localized", request_id=rid,
                                  segment=segment_id, changes=",".join(changes[:6]))
    except Exception as exc:
        diagnostics.log_event("AGENT7_TRANSLATION", "Localization skipped", level="WARNING", error=type(exc).__name__)
    return text


def _segment_parts(item, state, rid, started, chapter_event):
    """Split one validated segment into speakable parts (same order, distinct ids).

    Only sentence boundaries of already-validated text are used, so no part carries
    content the documentary gate did not approve. The very first part of a lesson is
    kept short so the learner hears the teacher as soon as possible.
    """
    text = str(item.get("text") or "")
    text = _review_spoken_text(text, state, rid, item.get("segment_id", ""))
    parts = progressive_delivery.split_segments(text) or ([text] if text.strip() else [])
    if state["segments"] == 0 and parts and len(parts[0]) > FIRST_PART_MAX_CHARS:
        head = progressive_delivery.split_segments(parts[0], max_chars=FIRST_PART_MAX_CHARS)
        if len(head) > 1:
            parts = [head[0], " ".join(head[1:])] + parts[1:]
    base_id = item.get("segment_id", "")
    for position, part in enumerate(parts):
        if state["first_segment_ms"] is None:
            state["first_segment_ms"] = round((perf_counter() - started) * 1000, 1)
        packet = {
            "type": "sequence" if chapter_event else "segment", "index": state["segments"],
            "text": part, "validated": True, "request_id": rid,
            "revision": item.get("revision", ""),
            "segment_id": base_id if position == 0 or not base_id else f"{base_id}:{position}",
            "order": item.get("order"), "total": item.get("total"),
            "part": position + 1, "parts": len(parts),
            "claims": item.get("claims", 0),
            "first_validated_segment_ms": state["first_segment_ms"],
            "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        }
        if chapter_event:
            packet["domain"] = item.get("domain", "")
        _attach_board_slide(packet, state)
        state["segments"] += 1
        yield packet


def _prepare_lesson_images(q):
    """Pictures of the chapter being taught first, then of the next one."""
    from . import lesson_images
    if not lesson_images.enabled() or q.mode != "lesson":
        return

    def queue_pages():
        try:
            span = min(q.chapter.end - q.chapter.start, 5)
            lesson_images.prepare(q.document_id, q.chapter.end + 1, q.chapter.end + 1 + span)
            lesson_images.prepare(q.document_id, q.chapter.start, q.chapter.end, first=True)
        except Exception as exc:
            diagnostics.log_event("AGENT3_IMAGES", "Preparation not started", level="WARNING", error=type(exc).__name__)

    context = contextvars.copy_context()
    threading.Thread(target=context.run, args=(queue_pages,), name="agent3-queue", daemon=True).start()


def _progressive_tutor_events(q: TutorRequest, *, chapter_event: bool = False):
    """Run the real tutor pipeline in a worker and stream validated documentary segments.

    Reuses tutor() for full validation, state persistence, visuals and quizzes.
    Only segments already validated against documentary evidence/language are
    emitted as early events; the final complete event carries the canonical turn.
    """
    from . import documentary_integration as bridge
    rid = (q.request_id or "").strip() or uuid.uuid4().hex
    q = q.model_copy(update={"request_id": rid, "stream": False})
    events: "queue_module.Queue[dict]" = queue_module.Queue()
    started = perf_counter()
    state = {"segments": 0, "first_segment_ms": None, "language": q.language}
    try:  # Agent 6 compares what is said with this chapter's own text
        from . import quality_agent
        doc_chunks = core.document_or_404(q.document_id)["chunks"]
        scope = chapter_chunks(doc_chunks, q.chapter) if q.chapter else doc_chunks[:80]
        state["qc_facts"] = quality_agent.course_facts(" ".join(c.get("text") or "" for c in scope))
        state["intro_chapter"] = _is_intro_chapter(q.question, (scope[0].get("text") if scope else ""))
    except Exception:  # noqa: BLE001 - no facts means the checks that need them are skipped
        state["qc_facts"] = None
    if q.chapter:
        state["image_scope"] = (q.document_id, q.chapter.start, q.chapter.end)
        _prepare_lesson_images(q)
    # Lesson start is a live P0 turn: warm the authorized online voice while the
    # first validated segment is prepared (the lesson player speaks clips too).
    _start_voice_prewarm(q.language)

    def worker():
        token = None
        immediate_token = model.immediate_turn.set(True)
        quiz_job: dict = {}
        quiz_token = _DEFERRED_QUIZ.set(quiz_job)
        try:
            token = bridge.set_progress_emitter(lambda event: events.put(dict(event)))
            if _request_cancelled(rid):
                # Cancelled before it started (R8C-NEW-01): never generate or bill it.
                raise model.GenerationCancelled("Requête annulée avant démarrage.")
            result = tutor(q)
            events.put({"type": "complete", "turn": result})
            if quiz_job.get("evaluation") is not None and not _request_cancelled(rid):
                model.immediate_turn.reset(immediate_token)
                immediate_token = model.immediate_turn.set(False)
                try:
                    quiz_id = _run_deferred_quiz(quiz_job, q.document_id)
                except Exception as exc:  # noqa: BLE001 - the lesson is already complete
                    diagnostics.log_event("PROGRESSIVE_TUTOR", "Deferred quiz failed", level="WARNING",
                                          error=type(exc).__name__)
                    quiz_id = None
                events.put({"type": "quiz_ready", "prepared_quiz_id": quiz_id, "quiz_ready": bool(quiz_id),
                            "request_id": rid})
        except HTTPException as exc:
            events.put({"type": "error", "value": exc.detail, "status": exc.status_code, "request_id": rid})
        except model.GenerationCancelled:
            events.put({"type": "error", "value": "Réponse annulée ou remplacée.", "status": 409, "request_id": rid})
        except Exception as exc:  # noqa: BLE001
            frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
            diagnostics.log_event("PROGRESSIVE_TUTOR", "Progressive tutor worker failed", level="ERROR",
                                  error=type(exc).__name__, detail=str(exc)[:200],
                                  at=f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}" if frame else "",
                                  cancelled=_request_cancelled(rid))
            events.put({"type": "error", "value": "Erreur interne du tuteur progressif.", "status": 500,
                        "request_id": rid})
        finally:
            if token is not None:
                bridge.reset_progress_emitter(token)
            model.immediate_turn.reset(immediate_token)
            _DEFERRED_QUIZ.reset(quiz_token)
            events.put({"type": "_end"})

    # Preserve request-scoped consent/provider/model context in the worker thread.
    # Without this copy, stream-lesson/stream-chapter silently fell back to local
    # Ollama even when the caller authorized a remote provider via headers.
    worker_context = contextvars.copy_context()
    threading.Thread(target=worker_context.run, args=(worker,), name="progressive-tutor", daemon=True).start()

    def generator():
        completed = False
        try:
            while True:
                item = events.get()
                kind = item.get("type")
                if kind == "_end":
                    break
                if kind == "plan":
                    state["plan_sent"] = True
                    yield json.dumps({"type": "plan", "segments": item.get("segments") or [],
                                      "revision": item.get("revision", ""), "request_id": rid,
                                      "elapsed_ms": round((perf_counter() - started) * 1000, 1)},
                                     ensure_ascii=False) + "\n"
                    continue
                if kind == "quiz_ready":
                    yield json.dumps(item, ensure_ascii=False) + "\n"
                    continue
                if kind in {"segment", "complete"} and _request_cancelled(rid) and not completed:
                    # A cancelled or superseded request never delivers teaching (R8C-NEW-01).
                    completed = kind == "complete"
                    yield json.dumps({"type": "error", "value": "Réponse annulée ou remplacée.",
                                      "status": 409, "request_id": rid}, ensure_ascii=False) + "\n"
                    break
                if kind == "segment":
                    # A validated objective can hold a whole paragraph group (1 000+ chars when
                    # an earlier objective was rejected). Speech is synthesized per packet, so a
                    # long packet delays the first audible sentence by seconds (R8C-NEW-08):
                    # deliver it as sentence-bounded parts of the same validated segment.
                    for packet in _segment_parts(item, state, rid, started, chapter_event):
                        yield json.dumps(packet, ensure_ascii=False) + "\n"
                    continue
                if kind == "complete":
                    completed = True
                    turn = item.get("turn") or {}
                    if state["segments"] == 0 and str(turn.get("answer") or "").strip():
                        accepted, _audit = progressive_delivery.split_validated_segments(
                            str(turn.get("answer") or ""), language=turn.get("language") or q.language)
                        if not state.get("plan_sent") and accepted and q.mode == "lesson":
                            # Prepared (cached) lesson: the plan is still shown first (CL-R8-15).
                            state["plan_sent"] = True
                            yield json.dumps({"type": "plan", "segments": _delivery_plan(turn, accepted, q.language),
                                              "revision": "prepared", "request_id": rid,
                                              "elapsed_ms": round((perf_counter() - started) * 1000, 1)},
                                             ensure_ascii=False) + "\n"
                        for position, text in enumerate(accepted, start=1):
                            text = _review_spoken_text(text, state, rid, f"prepared:{position}")
                            if state["first_segment_ms"] is None:
                                state["first_segment_ms"] = round((perf_counter() - started) * 1000, 1)
                            cached_packet = {
                                "type": "sequence" if chapter_event else "segment",
                                "index": state["segments"], "text": text,
                                "order": position, "total": len(accepted),
                                "domain": turn.get("composition", {}).get("domain", "") if isinstance(turn.get("composition"), dict) else "",
                                "validated": True, "cached": True, "request_id": rid,
                                "first_validated_segment_ms": state["first_segment_ms"],
                                "elapsed_ms": round((perf_counter() - started) * 1000, 1),
                            }
                            _attach_board_slide(cached_packet, state)
                            state["segments"] += 1
                            yield json.dumps(cached_packet, ensure_ascii=False) + "\n"
                    if chapter_event:
                        packet = {
                            "type": "complete",
                            "prepared_lesson_id": turn.get("prepared_lesson_id"),
                            "quiz_ready": bool(turn.get("prepared_quiz_id") or turn.get("quiz_ready")),
                            "turn": turn, "first_validated_segment_ms": state["first_segment_ms"],
                            "segments_validated": state["segments"],
                            "timings_ms": {"first_validated_segment": state["first_segment_ms"],
                                           "total": round((perf_counter() - started) * 1000, 1)},
                        }
                    else:
                        packet = {
                            "type": "complete", "turn": turn,
                            "first_validated_segment_ms": state["first_segment_ms"],
                            "segments_validated": state["segments"],
                            "timings_ms": {"first_validated_segment": state["first_segment_ms"],
                                           "total": round((perf_counter() - started) * 1000, 1)},
                        }
                    yield json.dumps(packet, ensure_ascii=False) + "\n"
                    # Keep the stream open for the deferred quiz_ready follow-up (CL-R8-15).
                    continue
                else:
                    yield json.dumps(item, ensure_ascii=False) + "\n"
                    break
        finally:
            if not completed:
                _mark_request_cancelled(rid)

    return StreamingResponse(generator(), media_type="application/x-ndjson")


@router.post("/tutor/stream-lesson")
def stream_lesson(q: TutorRequest):
    """Progressive main tutor path: validated segments stream before completion."""
    return _progressive_tutor_events(q, chapter_event=False)


@router.post("/tutor/stream-chapter")
def stream_chapter(q: TutorRequest):
    """Progressive chapter narration (NDJSON): emit validated segments before completion."""
    from . import documentary_integration as bridge
    if bridge.enabled() and q.mode == "lesson" and q.chapter and q.source_mode == "source":
        return _progressive_tutor_events(q, chapter_event=True)
    doc = core.document_or_404(q.document_id)
    if q.mode != "lesson" or not q.chapter:
        raise HTTPException(422, "La narration progressive exige un mode leçon et un chapitre.")
    try:
        model.request_id.set(q.request_id or "")
        model.fallback_used.set(False)
        model.fallback_reason.set("")
        model.provider_trace.set([])
    except Exception:
        pass
    started = perf_counter()
    timings: dict = {}
    orchestrator = course_preparation.ChapterOrchestrator(timings)
    profile_key = store.profile.get()

    chapter_plan_id = None
    if q.prepared_source_id:
        identity = _chapter_plan_identity(q)
        chapter_plan_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:32]
        with store.connect() as db:
            cached_plan = store.read_item(db, q.document_id, "prepared_lesson", chapter_plan_id)
        if cached_plan and cached_plan.get("turn"):
            orchestrator.record_trace(agents.AgentRole.PEDAGOGY, agents.AgentStatus.CACHED, duration_ms=0)
            def cached_stream():
                delivered = _deliver_prepared_chapter(q, cached_plan)
                yield json.dumps({
                    "type": "cached",
                    "prepared_lesson_id": chapter_plan_id,
                    "quiz_ready": bool(cached_plan.get("quiz")),
                    "turn": delivered,
                    "orchestration": cached_plan.get("orchestration", []),
                    "timings_ms": {"lookup": round((perf_counter() - started) * 1000)},
                }, ensure_ascii=False) + "\n"
            return StreamingResponse(cached_stream(), media_type="application/x-ndjson")

    raw_chapter = chapter_chunks(doc["chunks"], q.chapter)
    prepared = (
        course_source.prepared_chapter(
            q.document_id, q.prepared_source_id, q.language, q.chapter.start, q.chapter.end, raw_chapter
        )
        if q.prepared_source_id
        else None
    )
    recovery_passages, preparation = prepared or (raw_chapter, None)
    passages = materials(recovery_passages) or materials(doc["chunks"])
    figure_references = (preparation or {}).get("figures", [])
    teaching_passages = [
        *passages,
        *({"page": f["page"], "text": f["caption"], "source_kind": "figure_caption"} for f in figure_references[:5]),
    ] if figure_references else passages

    orchestrator.record_trace(agents.AgentRole.DOCUMENT, agents.AgentStatus.CACHED if (preparation or {}).get("prepared_document") else agents.AgentStatus.RAN)
    orchestrator.record_trace(agents.AgentRole.TRANSLATION, agents.AgentStatus.RAN if (preparation or {}).get("translated_chunks") else agents.AgentStatus.SKIPPED)

    domain = agents.detect_subject_domain(doc.get("name", ""), " ".join((p.get("text") or "")[:300] for p in passages[:3]))
    is_it = pedagogy.is_it_or_code_context(passages, q.question)
    task = pedagogy.build_tutor_task(
        q.mode,
        q.language,
        q.level,
        chapter=q.chapter,
        is_it=is_it,
        visual_requested=True,
        student_question=q.question,
        has_history=False,
        has_web_access=False,
    )
    prompt = prompt_for(q, task, teaching_passages, {"question": q.question})
    messages = _chat_messages(q, teaching_passages, [], None, None)

    stream_iter = course_preparation.measure({}, "pedagogy", lambda: core.stream_chat(messages, prompt))
    source_revision = hashlib.sha256(json.dumps(
        [q.document_id, doc.get("pages"), q.chapter.model_dump() if q.chapter else None, q.language],
        sort_keys=True).encode()).hexdigest()[:16]
    evidence_text_all = " ".join(str(p.get("text") or "") for p in passages)
    evidence_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)?", evidence_text_all))

    def validate_stream_segment(text):
        cleaned = re.sub(r"\[(?:Page|p\.)\s*\d+\]", "", text, flags=re.I)
        for number in re.findall(r"\b\d+(?:[.,]\d+)?", cleaned):
            if number not in evidence_numbers:
                return {"ok": False, "reason": "unsupported_number"}
        return {"ok": True}

    def progressive_events():
        collected = ""
        fed_length = 0
        seq_index = 0
        first_seq_ms = None
        sources = sorted({p["page"] for p in passages})
        cancelled = lambda: bool(q.request_id and _request_cancelled(q.request_id))
        delivery = progressive_delivery.ProgressiveDelivery(
            language=q.language, request_id=q.request_id or "", revision=source_revision,
            is_current=lambda: not cancelled(), cancel_check=cancelled,
            validator=validate_stream_segment)
        try:
            def sequence_event(seq_text):
                nonlocal seq_index, first_seq_ms
                if first_seq_ms is None:
                    first_seq_ms = round((perf_counter() - started) * 1000)
                    timings["first_sequence_ms"] = first_seq_ms
                preview_visual = agents.repair_visual_from_context(
                    None, seq_text, passages, q.language, domain=domain)
                packet = json.dumps({
                    "type": "sequence", "index": seq_index, "text": seq_text,
                    "domain": domain, "validated": True, "request_id": q.request_id or "",
                    "revision": source_revision,
                    "visual_hint": (preview_visual or {}).get("items", [{}])[0] if preview_visual else None,
                    "elapsed_ms": round((perf_counter() - started) * 1000),
                }, ensure_ascii=False) + "\n"
                seq_index += 1
                return packet

            for piece in stream_iter:
                collected += piece
                safe_prefix = collected.partition("[[EXERCICE]]")[0]
                if len(safe_prefix) > fed_length:
                    new_text = safe_prefix[fed_length:]
                    fed_length = len(safe_prefix)
                    for segment in delivery.feed(new_text, final=False):
                        yield sequence_event(segment)
                if "[[EXERCICE]]" in collected:
                    break
            for segment in delivery.finish():
                yield sequence_event(segment)

            if delivery.stopped:
                yield json.dumps({"type": "error", "value": "Réponse annulée ou remplacée.",
                                  "request_id": q.request_id or ""}, ensure_ascii=False) + "\n"
                return
            validated_answer = " ".join(delivery.segments).strip()
            if not validated_answer:
                recovered = recover_lesson(q, recovery_passages or passages)
                recovered_text = recovered[0] if isinstance(recovered, tuple) else str(recovered)
                validated_answer = agents.strip_internal_pedagogy_markers(recovered_text)
            answer = validated_answer
            if not answer or lesson_source_refusal(answer):
                recovered = recover_lesson(q, recovery_passages or passages)
                answer = agents.strip_internal_pedagogy_markers(
                    recovered[0] if isinstance(recovered, tuple) else str(recovered))
            timings["pedagogy"] = round((perf_counter() - started) * 1000)
            orchestrator.record_trace(agents.AgentRole.PEDAGOGY, agents.AgentStatus.RAN,
                                      duration_ms=timings["pedagogy"], model=model.model_choice.get() or "")

            visual = course_preparation.measure(timings, "illustration", lambda: lesson_visual(q, passages, answer))
            orchestrator.record_trace(agents.AgentRole.ILLUSTRATION,
                                      agents.AgentStatus.RAN if visual else agents.AgentStatus.FALLBACK,
                                      duration_ms=timings.get("illustration", 0), model=model.model_choice.get() or "")

            final_visual, composition_plan, quality_report = orchestrator.finalize_scene_and_quality(
                answer=answer,
                passages=passages,
                visual=visual,
                language=q.language,
                preparation=preparation,
                figures=figure_references,
            )

            turn = {
                "question": q.question,
                "mode": q.mode,
                "answer": answer,
                "language": q.language,
                "sources": sources,
                "visual": final_visual,
                "composition": composition_plan,
                "quality": quality_report.to_dict(),
                "orchestration": timings.get("agents", []),
            }
            if preparation is not None:
                turn["source_preparation"] = preparation

            if chapter_plan_id:
                plan = {"turn": turn, "source_preparation": preparation, "quiz": None,
                        "orchestration": timings.get("agents", [])}
                tok = store.profile.set(profile_key)
                try:
                    with store.connect() as db:
                        db.execute(
                            "INSERT OR IGNORE INTO study_items VALUES (?,?,?,?,?)",
                            (chapter_plan_id, q.document_id, "prepared_lesson",
                             json.dumps(plan, ensure_ascii=False), store.timestamp()),
                        )
                finally:
                    store.profile.reset(tok)

            session_key = q.session or uuid.uuid4().hex
            learner_unit = _learner_unit_id(q, doc)
            _attach_initial_learner_state(turn, q, _passage_evidence(passages), learner_unit,
                                          session_key, profile_key=profile_key)
            session_key = _persist_turn(q.document_id, q.session, turn,
                                        profile_key=profile_key, new_key=session_key)
            timings["total"] = round((perf_counter() - started) * 1000)
            yield json.dumps({
                "type": "complete",
                "prepared_lesson_id": chapter_plan_id,
                "quiz_ready": False,
                "turn": {**turn, "session": session_key},
                "quality": quality_report.to_dict(),
                "orchestration": timings.get("agents", []),
                "timings_ms": timings,
            }, ensure_ascii=False) + "\n"
        except HTTPException as exc:
            yield json.dumps({"type": "error", "value": exc.detail}, ensure_ascii=False) + "\n"
        except model.GenerationCancelled:
            yield json.dumps({"type": "error", "value": "Réponse annulée ou remplacée."},
                             ensure_ascii=False) + "\n"

    return StreamingResponse(progressive_events(), media_type="application/x-ndjson")


class ContextualImageRequest(StudyRequest):
    prompt: str = Field(default="", max_length=1200)
    page: int | None = Field(default=None, ge=1)
    pages: list[int] = Field(default_factory=list, max_length=10)
    style: Literal["editorial", "photo"] = "editorial"
    force_refresh: bool = False
    session: str | None = Field(default=None, max_length=32)


@router.get("/images/{image_id}")
def get_generated_image(image_id: str):
    found = image_gen.get_cached_image(image_id)
    if not found:
        raise HTTPException(404, "Image introuvable")
    data, mime = found
    headers = {"Cache-Control": "private, max-age=3600"}
    if "svg" in mime:
        headers["Content-Security-Policy"] = "default-src 'none'; img-src 'none'; script-src 'none'; object-src 'none'"
    return Response(content=data, media_type=mime, headers=headers)


@router.post("/images/generate")
def generate_study_image(req: ContextualImageRequest):
    doc = core.document_or_404(req.document_id)
    target_pages = list(req.pages)
    if req.page and req.page not in target_pages:
        target_pages.insert(0, req.page)
    if target_pages:
        passages = [c for c in doc["chunks"] if c["page"] in target_pages][:4]
    elif req.prompt.strip():
        passages = _select_conversational_passages(req.document_id, doc, req.prompt, [], [], limit=4)
    else:
        passages = materials(doc["chunks"], 3)
    if not passages:
        passages = materials(doc["chunks"], 3)

    page_num = target_pages[0] if target_pages else (passages[0]["page"] if passages else 1)
    units = _course_units(req.document_id)
    unit_title = ""
    if units and 1 <= page_num <= len(units):
        unit_title = (units[page_num - 1].get("title") or "").strip()
    title = (req.prompt.strip()[:96] if req.prompt.strip() else unit_title) or doc.get("name", "Illustration du cours")[:96]
    ctx_text = "\n\n".join(p["text"][:900] for p in passages[:3])

    base_visual = excerpt_visual(passages, page_num, req.language) or {
        "kind": "diagram",
        "title": title[:100],
        "page": page_num,
        "items": [
            {"label": title[:65], "detail": (ctx_text[:200] or title)},
        ],
    }
    rich_items = image_gen.extract_interactive_items(
        title, ctx_text, (base_visual or {}).get("items"), req.language, max_items=4
    )
    base_visual["items"] = rich_items
    base_visual["title"] = title[:100]
    img_meta = image_gen.generate_contextual_image(
        title=title,
        context_text=ctx_text,
        question=req.prompt or (f"Illustre {title}" if req.language == "fr" else f"Illustrate {title}"),
        items=rich_items,
        language=req.language,
        style=req.style,
        allow_remote=True,
        force_refresh=req.force_refresh,
    )
    base_visual.update(img_meta)
    if img_meta.get("items"):
        base_visual["items"] = img_meta["items"]
    caption = (
        f"Voici une illustration contextuelle pour « {title} » (page {page_num})."
        if req.language == "fr" else
        f"Here is a contextual illustration for \"{title}\" (page {page_num})."
    )
    return {
        **img_meta,
        "title": title,
        "page": page_num,
        "caption": caption,
        "visual": base_visual,
    }


_QUIZ_TRAILING_FRAGMENT = re.compile(
    r"(?:\.\.\.|…|\b(?:qui|que|dont|où|de|du|des|pour|avec|dans|sur|par|et|ou|à|au|aux|un|une|le|la|les|"
    r"which|that|who|with|for|from|into|the|a|an|and|or|to|of|in))$",
    re.IGNORECASE,
)


def _looks_truncated_text(text: str) -> bool:
    value = str(text or "").strip()
    if not value:
        return False
    if value.endswith(("...", "…")):
        return True
    if _QUIZ_TRAILING_FRAGMENT.search(value):
        return True
    # A single dangling Latin letter after a space (e.g. "pour gérer l") is a cut.
    return bool(re.search(r"(?:^|\s)[A-Za-zÀ-ÿ]$", value)) and len(value) >= 12


def _quiz_grammar_schema(schema: dict) -> dict:
    """Strip Pydantic maxLength from the Ollama JSON grammar.

    Character bounds stay enforced by Pydantic validation; grammar-level
    maxLength can cut strings mid-word/mid-character instead of rejecting them.
    """
    def clean(node):
        if isinstance(node, dict):
            return {key: clean(value) for key, value in node.items() if key not in {"maxLength"}}
        if isinstance(node, list):
            return [clean(value) for value in node]
        return node
    return clean(schema)


def structured(q, schema, task, *, source_chunks=None):
    doc = core.document_or_404(q.document_id)
    if source_chunks is not None:
        chunks = source_chunks
    elif getattr(q, "pages", None):
        wanted = {int(p) for p in q.pages if isinstance(p, int) or str(p).isdigit()}
        chunks = [c for c in doc["chunks"] if c["page"] in wanted] or doc["chunks"]
    elif q.chapter:
        chunks = chapter_chunks(doc["chunks"], q.chapter)
    else:
        chunks = doc["chunks"]
    passages = materials(chunks)
    pages = {p["page"] for p in passages}
    item_schema = schema.model_json_schema()
    item_schema["properties"]["page"]["enum"] = sorted(pages)
    grammar_item_schema = _quiz_grammar_schema(item_schema)
    accepted = {}
    attempts = 0
    while len(accepted) < q.count and attempts < 2 + (q.count - 1) // 3:
        amount = min(4, q.count - len(accepted))
        output_schema = {
            "type": "object", "required": ["items"], "additionalProperties": False,
            "properties": {"items": {"type": "array", "minItems": amount, "maxItems": amount, "items": grammar_item_schema}},
        }
        instructions = (
            f"Produis exactement {amount} éléments distincts dans items. page est le numéro de la source. "
            f"Essai {attempts + 1}. Choisis des faits différents des questions déjà acceptées."
        )
        if schema == Choice:
            instructions += (" Copie dans correct_answer une réponse courte de six mots au plus, présente mot pour mot "
                             "dans le texte de la page citée. "
                             "Donne deux distractors distincts et plausibles mais faux. "
                             "Cite textuellement correct_answer dans explanation, en expliquant pourquoi elle est juste.")
        prompt = prompt_for(q, task + " " + instructions, passages,
                            {"questions_déjà_acceptées": [row["question"] for row in accepted.values()]})
        allowance = model.max_tokens.set(max(640, 400 * amount))
        try:
            raw = core.generate_json(prompt, output_schema)
        except HTTPException as exc:
            if schema == Choice and exc.status_code in (429, 500, 502, 503, 504):
                diagnostics.log_event("QUIZ_FALLBACK", "Model unavailable for quiz; using extractive course questions", level="WARNING", status=exc.status_code)
                break
            raise
        finally:
            model.max_tokens.reset(allowance)
        attempts += 1
        try:
            rows = json.loads(raw)["items"]
        except (KeyError, TypeError, ValueError):
            diagnostics.log_event("QUIZ_ATTEMPT", "Quiz JSON unusable", attempt=attempts, amount=amount,
                                  chars=len(raw))
            continue
        if not isinstance(rows, list) or len(rows) != amount:
            diagnostics.log_event("QUIZ_ATTEMPT", "Quiz item count mismatch", attempt=attempts,
                                  amount=amount, rows=len(rows) if isinstance(rows, list) else "liste absente")
            continue
        rejected = {"invalid": 0, "page": 0, "answer_missing": 0, "answer_not_on_page": 0,
                    "answer_not_quoted": 0, "answer_in_distractors": 0, "duplicate": 0,
                    "ambiguous": 0, "truncated": 0, "missing_explanation": 0}
        sample = {}
        for candidate in rows:
            try:
                row = schema.model_validate(candidate)
            except ValidationError:
                rejected["invalid"] += 1
                continue
            if row.page not in pages or not row.question.strip():
                rejected["page"] += 1
                continue
            if schema == Choice:
                answer = normalized_words(row.correct_answer)
                present = any(p["page"] == row.page and _grounded_answer(row.correct_answer, p["text"])
                              for p in passages)
                if not answer.strip():
                    rejected["answer_missing"] += 1
                    continue
                if len(row.question.strip()) < 12 or not re.search(r"[?？]|\b(?:quel|quelle|quels|quelles|comment|pourquoi|combien|que|qui|what|which|how|why)\b", row.question, re.I):
                    rejected["ambiguous"] += 1
                    continue
                if _looks_truncated_text(row.correct_answer) or any(_looks_truncated_text(option) for option in row.distractors):
                    rejected["truncated"] += 1
                    sample.setdefault("truncated", row.correct_answer[:120])
                    continue
                if len(row.explanation.strip()) < 12 or _looks_truncated_text(row.explanation):
                    rejected["missing_explanation"] += 1
                    continue
                if not present:
                    rejected["answer_not_on_page"] += 1
                    sample.setdefault("not_on_page", row.correct_answer[:120])
                    continue
                if not _quoted_answer(row.correct_answer, row.explanation):
                    rejected["answer_not_quoted"] += 1
                    sample.setdefault("not_quoted", row.correct_answer[:120])
                    continue
                if any(answer == normalized_words(option) for option in row.distractors):
                    rejected["answer_in_distractors"] += 1
                    continue
            key = normalized_words(row.question)
            if key in accepted:
                rejected["duplicate"] += 1
                continue
            accepted[key] = row.model_dump()
        diagnostics.log_event("QUIZ_ATTEMPT", "Quiz attempt scored", attempt=attempts, amount=amount,
                              accepted=len(accepted), rejected=rejected, sample=sample or None)
    if schema == Choice and len(accepted) < q.count:
        model_rows = len(accepted)
        for row in extractive_questions(passages, q.language):
            accepted.setdefault(normalized_words(row["question"]), row)
            if len(accepted) == q.count:
                break
        if len(accepted) < q.count and source_chunks is None and chunks is not doc["chunks"]:
            for row in extractive_questions(materials(doc["chunks"]), q.language):
                accepted.setdefault(normalized_words(row["question"]), row)
                if len(accepted) == q.count:
                    break
        diagnostics.log_event("QUIZ_FALLBACK", "Extractive questions completed the quiz",
                              model_rows=model_rows, total=len(accepted), asked=q.count)
    if schema == Choice and accepted:
        return list(accepted.values())[:q.count]
    if len(accepted) != q.count:
        raise HTTPException(502, "Le modèle ne fournit pas assez de questions valides. Réessayez avec un support plus détaillé.")
    return list(accepted.values())

def _content_words(text):
    return [word for word in re.findall(r"[a-zà-ÿ]{3,}", text.casefold()) if word not in core.STOP]


def _grounded_answer(answer, page_text):
    """Accepte une réponse recopiée ou portée par les mots de la page citée."""
    exact = normalized_words(answer)
    page = normalized_words(page_text)
    if exact.strip() and exact in page:
        return True
    words = _content_words(answer)
    if not words:
        return False
    return 2 * sum(1 for word in words if word in page) >= len(words)


def _quoted_answer(answer, explanation):
    """The correction must quote the right answer word for word, as the prompt requires.

    A looser word-overlap test accepted an 18-word composite answer that the explanation
    only paraphrased; the learner then saw a correction that never states the expected
    answer (R8C-NEW-25). Case, accents kept, and punctuation are normalised.
    """
    exact = normalized_words(answer)
    return bool(exact.strip()) and exact in normalized_words(explanation)


def normalized_words(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def extractive_questions(passages, language):
    """Build fill-in questions whose answers can be checked against a verbatim sentence."""
    candidates = []
    vocabulary = {}
    seen_sentences = set()
    for passage in passages:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", passage["text"]):
            sentence = sentence.strip()
            key = normalized_words(sentence)
            # a heading (« # Unité 2 — … ? ») or a question is not a sentence to complete
            if key in seen_sentences or not 32 <= len(sentence) <= 220 or sentence[-1] not in ".!" \
                    or sentence.startswith("#"):
                continue
            seen_sentences.add(key)
            words = [match for match in re.finditer(r"\b[\w-]{4,}\b", sentence)
                     if match[0].casefold() not in core.STOP and not match[0].isdigit()]
            if len(words) < 3:
                continue
            for word in words:
                vocabulary.setdefault(word[0].casefold(), word[0])
            number = re.search(r"\b\d+\s+[a-zA-ZÀ-ÿ]+\b", sentence)
            selected = number or max(words, key=lambda word: len(word[0]))
            candidates.append((passage["page"], sentence, selected))
    if len(candidates) < 3:
        return []
    question_label = "Quel élément complète la phrase du cours ?" if language == "fr" else "Which option completes this sentence from the source?"
    explanation_label = "Le support indique" if language == "fr" else "The source states"
    for page, sentence, selected in candidates:
        answer = selected[0]
        if answer[0].isdigit():
            number, unit = answer.split(maxsplit=1)
            distractors = [f"{int(number) + offset} {unit}" for offset in (1, 3)]
        else:
            distractors = [word for key, word in vocabulary.items()
                           if f" {key} " not in normalized_words(sentence) and key != answer.casefold()]
            distractors.sort(key=lambda word: abs(len(word) - len(answer)))
        if len(distractors) < 2:
            continue
        gap = sentence[:selected.start()] + "____" + sentence[selected.end():]
        yield {"question": f"{question_label}\n{gap}", "correct_answer": answer, "distractors": distractors[:2],
               "explanation": f"{explanation_label} « {sentence} »", "page": page, "kind": "extractive"}

class InteractiveQuizRequest(StudyRequest):
    page: int = Field(ge=1)


def _fetch_mslearn_quiz_html(url: str) -> str:
    import urllib.request
    from urllib.parse import urlsplit

    parts = urlsplit(str(url or "").strip())
    if parts.scheme != "https" or parts.hostname != learn_import.HOST:
        return ""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ProfesseurIA/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=14) as resp:
            return resp.read(2_500_000).decode("utf-8", errors="replace")
    except Exception as exc:
        diagnostics.log_event("QUIZ_INTERACTIVE", "Failed to fetch MS Learn quiz page", level="WARNING", error=str(exc))
        return ""


def _fallback_grade_official_question(question: str, options: list[str], passages: list[dict], default_page: int, language: str) -> tuple[int, str, int]:
    """Deterministic lexical overlap grader when LLM is offline or rate-limited."""
    q_words = set(re.findall(r"[a-zA-ZÀ-ÿ0-9]{4,}", question.casefold())) - core.STOP
    # Prefer actual content pages (> 1) over Page 1 Introduction when available
    content_passages = [p for p in passages if p.get("page", 1) > 1] or passages
    corpus = [(p["page"], p["text"].casefold(), set(re.findall(r"[a-zA-ZÀ-ÿ0-9]{4,}", p["text"].casefold()))) for p in content_passages]
    fallback_page = content_passages[-1]["page"] if content_passages else default_page
    best_idx = 0
    best_score = -1.0
    best_page = fallback_page
    for idx, opt in enumerate(options):
        o_words = set(re.findall(r"[a-zA-ZÀ-ÿ0-9]{4,}", opt.casefold())) - core.STOP
        score = 0.0
        opt_page = fallback_page
        best_p_score = -1.0
        for pg, p_txt, p_set in corpus:
            overlap_o = len(o_words & p_set)
            overlap_q = len(q_words & p_set)
            ps = overlap_o * 2.5 + (overlap_q * 0.6 if overlap_o else 0.0)
            if opt.casefold() in p_txt:
                ps += 6.0
            if ps > best_p_score:
                best_p_score = ps
                opt_page = pg
            score += ps
        if score > best_score:
            best_score = score
            best_idx = idx
            best_page = opt_page
    exp = (
        f"Selon le contenu du module (p. {best_page}), la réponse la plus cohérente est « {options[best_idx]} »."
        if language == "fr" else
        f"Based on the module content (p. {best_page}), the best supported answer is \"{options[best_idx]}\"."
    )
    return best_idx, exp, best_page


@router.post("/quizzes/interactive")
def create_interactive_quiz(q: InteractiveQuizRequest):
    """Extract real official Knowledge Check questions (e.g. Microsoft Learn) and build an interactive graded quiz."""
    doc = core.document_or_404(q.document_id)
    units = _course_units(q.document_id)
    unit = units[q.page - 1] if 1 <= q.page <= len(units) else None
    unit_url = (unit or {}).get("url") or ""
    unit_title = (unit or {}).get("title") or f"Page {q.page}"

    # Context pages from the preceding module lessons (e.g., pages 1..6 for Knowledge Check on page 7)
    start_pg = max(1, q.page - 6)
    end_pg = max(1, q.page - 1) if q.page > 1 else q.page
    mod_chunks = [c for c in doc["chunks"] if start_pg <= c["page"] <= end_pg] or doc["chunks"]
    passages = materials(mod_chunks, limit=6)
    valid_pages = sorted({p["page"] for p in passages}) or [1]

    official_qs = []
    if unit_url:
        raw_html = _fetch_mslearn_quiz_html(unit_url)
        official_qs = learn_import.extract_official_quiz_from_html(raw_html)

    if not official_qs:
        # Fallback for non-MS-Learn or offline knowledge checks: build a focused module review quiz from preceding pages
        fallback_req = ActivityRequest(
            document_id=q.document_id,
            language=q.language,
            level=q.level,
            count=4,
            exam=False,
            chapter=ChapterRange(start=start_pg, end=end_pg, title=unit_title),
        )
        is_it_kc = pedagogy.is_it_or_code_context(passages, unit_title)
        kc_task = pedagogy.build_quiz_task(q.language, exam=False, chapter=fallback_req.chapter, is_it=is_it_kc)
        rows = structured(fallback_req, Choice, f"{kc_task} Couvre les leçons précédant « {unit_title} ».")
        for row in rows:
            correct = row.pop("correct_answer")
            row["options"] = [correct, *row.pop("distractors")]
            random.SystemRandom().shuffle(row["options"])
            row["answer"] = row["options"].index(correct)
        item = {"questions": rows, "exam": False, "official_knowledge_check": False, "unit_url": unit_url, "result": None}
        return {"id": store.save(q.document_id, "quiz", item), "questions": public_quiz(item), "official": False}

    # Grade all official Microsoft Learn questions using the course module passages + LLM (with deterministic fallback)
    graded_map: dict[int, dict] = {}
    grade_schema = {
        "type": "object",
        "required": ["items"],
        "additionalProperties": False,
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["index", "answer", "explanation", "page"],
                    "additionalProperties": False,
                    "properties": {
                        "index": {"type": "integer"},
                        "answer": {"type": "integer"},
                        "explanation": {"type": "string"},
                        "page": {"type": "integer"},
                    },
                },
            }
        },
    }
    q_payload = [
        {"index": i, "question": row["question"], "options": [{"idx": oi, "text": opt} for oi, opt in enumerate(row["options"])]}
        for i, row in enumerate(official_qs)
    ]
    task = (
        f"Voici {len(official_qs)} questions officielles de vérification des connaissances. "
        "Pour CHAQUE question (index 0 à N-1), indique l'index entier exact 'answer' de la bonne option parmi options, "
        "une explication pédagogique constructive en français précisant ce qui rend cette réponse juste et la confusion classique à éviter, et le numéro de page source 'page'."
        if q.language == "fr" else
        f"Here are {len(official_qs)} official knowledge check questions. "
        "For EACH question (index 0 to N-1), return the exact integer 'answer' option index, "
        "a clear constructive pedagogical explanation in English stating why it is right and which common confusion to avoid, and the source 'page' number."
    )
    prompt = prompt_for(q, task, passages, {"questions_officielles": q_payload})
    try:
        raw_grade = core.generate_json(prompt, grade_schema)
        parsed_items = json.loads(raw_grade).get("items") or []
        for entry in parsed_items:
            idx = int(entry.get("index", -1))
            if 0 <= idx < len(official_qs):
                ans = int(entry.get("answer", -1))
                if 0 <= ans < len(official_qs[idx]["options"]):
                    pg = int(entry.get("page", valid_pages[-1]))
                    if pg not in valid_pages:
                        pg = valid_pages[-1]
                    graded_map[idx] = {
                        "answer": ans,
                        "explanation": str(entry.get("explanation") or "").strip()[:1200],
                        "page": pg,
                    }
    except Exception as exc:
        diagnostics.log_event("QUIZ_INTERACTIVE", "LLM grading fallback used for official quiz", level="WARNING", error=str(exc))

    rows = []
    for idx, oq in enumerate(official_qs):
        g = graded_map.get(idx)
        if g and g.get("explanation"):
            ans, exp, pg = g["answer"], g["explanation"], g["page"]
        else:
            ans, exp, pg = _fallback_grade_official_question(oq["question"], oq["options"], passages, valid_pages[-1], q.language)
        rows.append({
            "question": oq["question"],
            "options": oq["options"],
            "answer": ans,
            "explanation": exp,
            "page": pg,
            "kind": "official_mslearn",
        })

    item = {
        "questions": rows,
        "exam": False,
        "official_knowledge_check": True,
        "unit_url": unit_url,
        "result": None,
    }
    diagnostics.log_event("QUIZ_INTERACTIVE", "Official interactive quiz ready", page=q.page, count=len(rows), llm_graded=len(graded_map))
    return {"id": store.save(q.document_id, "quiz", item), "questions": public_quiz(item), "official": True}


def _prepare_quiz_item(q: ActivityRequest, *, source_chunks=None):
    doc = core.document_or_404(q.document_id)
    quiz_chunks = source_chunks if source_chunks is not None else (
        chapter_chunks(doc["chunks"], q.chapter) if q.chapter else doc["chunks"])
    sample_passages = materials(quiz_chunks, limit=3)
    is_it = pedagogy.is_it_or_code_context(sample_passages, doc.get("name", ""))
    task = pedagogy.build_quiz_task(q.language, exam=q.exam, chapter=q.chapter, is_it=is_it)
    quiz_model = "" if course_preparation.agent_model.get() or model.remote_consent.get() else _quiz_model_override()
    token = model.model_choice.set(quiz_model) if quiz_model else None
    try:
        rows = structured(q, Choice, task, source_chunks=source_chunks)
    finally:
        if token is not None:
            model.model_choice.reset(token)
    for row in rows:
        correct = row.pop("correct_answer")
        row["options"] = [correct, *row.pop("distractors")]
        random.SystemRandom().shuffle(row["options"])
        row["answer"] = row["options"].index(correct)
    # Agent 5: the professor varies the question types with what this chapter's text offers
    from . import evaluation_agent
    chapter_text = quiz_chunks if len(quiz_chunks) <= 40 else materials(quiz_chunks, limit=12)
    rows = evaluation_agent.compose(rows, chapter_text, q.count, q.language)
    course_language = evaluation_agent.course_language_of(chapter_text)
    translated = False
    if course_language and course_language != q.language and rows:
        from . import translation_agent
        rows, translated = translation_agent.translate_quiz(rows, q.language, course_language)
        diagnostics.log_event("AGENT7_TRANSLATION", "Quiz translated" if translated else "Quiz left untranslated",
                              level="INFO" if translated else "WARNING", source=course_language, target=q.language,
                              questions=len(rows))
    model_rows = sum(1 for row in rows if row.get("kind") != "extractive" and not row.get("source"))
    return {"questions": rows, "exam": q.exam, "result": None,
            "origin": {"model": model_rows, "extractive": len(rows) - model_rows,
                       **({"types": types} if (types := sorted({row.get("type") or "single" for row in rows})) != ["single"] else {}),
                       **({"translated_from": course_language} if translated else {}),
                       "model_name": quiz_model or model.model_choice.get() or model._default_local_model()}}


def attach_and_complete_quiz(quiz, dossier, language, target=3):
    """Attach documentary evidence to a prepared quiz and keep it complete (R8C-NEW-06).

    Agent 1's quiz validator accepts an answer carried by the page words, but Agent 2 only
    keeps a row whose answer appears verbatim in one evidence item of that page. Rows that
    Agent 2 drops are replaced by extractive rows built from the dossier evidence itself
    (verbatim by construction), which go through the same attachment check. Every delivered
    row stays traceable to evidence; a documented chapter no longer loses its quiz because
    the two validators disagree. Returns None when no traceable row exists.
    """
    from . import documentary_integration as bridge

    bridge.attach_quiz_evidence(quiz, dossier)
    rows = quiz.get("questions") or []
    if len(rows) < target:
        passages = [{"page": item["locator"]["page"], "text": item["text"]}
                    for item in dossier.get("evidence", []) if item.get("text")]
        seen = {normalized_words(row["question"]) for row in rows}
        extra = []
        for row in extractive_questions(passages, language):
            key = normalized_words(row["question"])
            if key in seen:
                continue
            seen.add(key)
            correct = row.pop("correct_answer")
            row["options"] = [correct, *row.pop("distractors")]
            random.SystemRandom().shuffle(row["options"])
            row["answer"] = row["options"].index(correct)
            extra.append(row)
            if len(rows) + len(extra) >= 3 * target:
                break
        if extra:
            candidate = {"questions": extra}
            bridge.attach_quiz_evidence(candidate, dossier)
            added = candidate["questions"][:max(0, target - len(rows))]
            rows = rows + added
            quiz["questions"] = rows
            origin = quiz.setdefault("origin", {})
            if isinstance(origin, dict):
                origin["extractive"] = int(origin.get("extractive", 0) or 0) + len(added)
                origin["documentary_top_up"] = len(added)
            diagnostics.log_event("QUIZ_FALLBACK", "Documentary attachment completed with extractive rows",
                                  kept=len(rows) - len(added), added=len(added), target=target)
    return quiz if quiz.get("questions") else None


def _quiz_model_override():
    """Modèle dédié aux quiz (`PROFESSEUR_QUIZ_MODEL`), s'il est valide et installé."""
    choice = os.getenv("PROFESSEUR_QUIZ_MODEL", "").strip()
    if not choice or not model.local_model(choice):
        return ""
    if choice == (model.model_choice.get() or model._default_local_model()):
        return ""
    try:
        available = model.installed(choice)
    except HTTPException:
        available = False
    if not available:
        diagnostics.log_event("QUIZ_MODEL", "Quiz model not installed", level="WARNING", model=choice)
        return ""
    return choice


# Owner 27 Dec 2026 (mockups): a quick question during the podcast and "Il manque peut-être"
# in the notes. Both are built only from the course's own sentences, with no model call, so
# the answer key and every remark carry a verbatim quote and its page. When the course text
# supports nothing, they say so instead of inventing (accuracy first).
_QUICK_KINDS = ("truefalse", "cloze", "case", "match", "multi", "order")
# A quick question must make sense alone, out of its paragraph: no « cette valeur », no
# sentence that starts with a pronoun, no heading line such as « Domaine 2 (22 %) — … ».
_NEEDS_CONTEXT = re.compile(
    r"(?i)^(?:il|elle|ils|elles|cela|ceci|ce|cet|cette|ces|celui|celle|it|this|these|they|those|that)\b"
    r"|\b(?:cette|ces|cet|ce|this|these|that)\s+(?:valeur|option|page|étape|section|fonctionnalité|paramètre|"
    r"méthode|liste|commande|configuration|value|setting|step|feature|method|list|command)s?\b"
    r"|\b(?:ces|cette|cet|these|those)\s|\b(?:supposons|imaginez|imaginons|suppose|imagine)\b|^[^\w«“\"]"
    r"|ci-dessus|ci-dessous|\babove\b|\bbelow\b|\bsuivant(?:e|s|es)?\s*:|\s[—–]\s|\(\d+\s?%\)")


_META_SENTENCE = re.compile(r"(?i)\b(?:dans ce module|dans cette unité|vous avez appris|vous allez apprendre|"
                            r"in this module|you learned|you will learn|consultez|see also)\b")
_NAMED_NUMBER = re.compile(r"\b[A-Z][\w+-]*\s+(\d{1,4})\b")


def _standalone(row):
    sources = [str(text).strip() for text in row.get("source") or [""]]
    if any(_NEEDS_CONTEXT.search(text) or _META_SENTENCE.search(text) or re.match(r"^[^(]*\)", text)
           for text in sources):
        return False
    # « Windows 365 » turned into « Windows 375 » is not a fair false statement: a number that is
    # part of a product name is never changed.
    if any(_NAMED_NUMBER.search(text) for text in sources) and row["type"] in {"truefalse", "multi"}:
        return False
    if row["type"] in {"cloze", "case"}:
        term = row["options"][row["answer"]]
        if "(" in term or (len(term.split()) < 2 and sum(ch.isupper() for ch in term) < 2):
            return False  # a heading (« Status utilisateur (…) ») or a plain word (« Disponible »)
    return True


def _scope_chunks(doc, pages=None, chapter=None):
    if pages:
        wanted = set(pages)
        return [chunk for chunk in doc["chunks"] if chunk["page"] in wanted]
    if chapter:
        return [chunk for chunk in doc["chunks"] if chapter.start <= chunk["page"] <= chapter.end]
    return []


@router.get("/features")
def study_features():
    return {"quick_question": True, "note_gaps": True}


@router.post("/quick-question")
def quick_question(q: ActivityRequest):
    from . import evaluation_agent
    doc = core.document_or_404(q.document_id)
    chunks = _scope_chunks(doc, q.pages, q.chapter) or doc["chunks"]
    passages = chunks if len(chunks) <= 40 else materials(chunks, limit=12)
    course_language = evaluation_agent.course_language_of(passages) or q.language
    rng = random.SystemRandom()
    pool = evaluation_agent.build(passages, course_language, rng, labels=q.language)
    rows = [row for kind in _QUICK_KINDS for row in pool.get(kind, []) if _standalone(row)]
    if not rows:
        return {"id": None, "questions": [], "reason": "no_grounded_question"}
    row = rng.choice(rows)
    item = {"questions": [row], "exam": False, "result": None,
            "origin": {"model": 0, "extractive": 1, "types": [row["type"]], "quick": True}}
    return {"id": store.save(q.document_id, "quiz", item), "questions": public_quiz(item), "origin": item["origin"]}


class NoteGapRequest(BaseModel):
    document_id: str
    language: Literal["fr", "en"] = "fr"
    note: str = Field(min_length=1, max_length=8000)
    pages: list[int] = Field(default_factory=list, max_length=30)
    chapter: ChapterRange | None = None


def _note_covers(term, note_folded, note_words):
    from . import evaluation_agent
    if " " + evaluation_agent.fold(term["term"]) + " " in note_folded:
        return True
    if " " + evaluation_agent.fold(term["expansion"]) + " " in note_folded:
        return True
    words = [w for w in evaluation_agent._content(term["expansion"]) if len(w) > 4]
    if term["acronym"] or len(words) < 3:
        return False  # GAM and GPM share most words: only the acronym or its whole name counts
    return sum(w in note_words for w in words) * 3 >= len(words) * 2


def _clean_meaning(term):
    """The acronym's own words only (« Infrastructure as Code », not « PaaS SaaS Infrastructure as Code »)."""
    if not term["acronym"]:
        return term["expansion"]
    words = term["expansion"].split()
    letters = term["term"].casefold()
    for start, word in enumerate(words):
        if word[:1].casefold() == letters[:1]:
            initials = "".join(w[:1].casefold() for w in words[start:])
            pos = 0
            for ch in initials:
                if pos < len(letters) and ch == letters[pos]:
                    pos += 1
            if pos == len(letters) and initials[:1] == letters[:1]:
                return " ".join(words[start:])
    # French names rarely match the English letters (« demande de signature de certificat » for
    # CSR): keep the course's words, minus leading codes picked up from a list (« PaaS SaaS … »).
    while words and any(ch.isupper() for ch in words[0][1:]):
        words = words[1:]
    return " ".join(words) if len(words) >= 2 else ""


@router.post("/note-gaps")
def note_gaps(q: NoteGapRequest):
    from . import evaluation_agent
    doc = core.document_or_404(q.document_id)
    chunks = _scope_chunks(doc, q.pages, q.chapter)
    if not chunks:
        return {"status": "need_pages", "missing": [], "checked": 0}
    passages = chunks if len(chunks) <= 40 else materials(chunks, limit=12)
    sentences = evaluation_agent._sentences(passages)
    terms = evaluation_agent._acronyms(sentences)
    terms += evaluation_agent._definitions(passages, {evaluation_agent.fold(t["term"]) for t in terms})
    if not terms:
        return {"status": "no_terms", "missing": [], "checked": 0,
                "pages": sorted({c["page"] for c in chunks})}
    note_folded = " " + evaluation_agent.fold(q.note) + " "
    note_words = set(note_folded.split())
    missing = [t for t in terms if not _note_covers(t, note_folded, note_words)]
    missing.sort(key=lambda t: t["page"])
    return {"status": "ok", "checked": len(terms), "pages": sorted({c["page"] for c in chunks}),
            "missing": [{"term": t["term"], "meaning": _clean_meaning(t), "page": t["page"], "quote": t["sentence"]}
                        for t in missing[:3]],
            "more": max(0, len(missing) - 3)}


@router.post("/quizzes")
def create_quiz(q: ActivityRequest):
    item = course_preparation.measure({}, "evaluation", lambda: _prepare_quiz_item(q))
    return {"id": store.save(q.document_id, "quiz", item), "questions": public_quiz(item),
            "origin": item["origin"]}


@router.post("/{document_id}/quizzes/{key}/submit")
def submit_quiz(document_id: str, key: str, submission: Submission):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        item = store.read_item(db, document_id, "quiz", key)
        if item is None:
            raise HTTPException(404, "Quiz introuvable")
        if item["result"] is not None:
            if item["result"]["answers"] != submission.answers:
                raise HTTPException(409, "Quiz déjà remis")
            return item["result"]
        rows = item["questions"]
        from . import evaluation_agent
        if len(rows) != len(submission.answers) or any(
            not evaluation_agent.valid_answer(row, answer) for answer, row in zip(submission.answers, rows)
        ):
            raise HTTPException(422, "Une réponse valide est requise pour chaque question")
        details = []
        for answer, row in zip(submission.answers, rows):
            ok, chosen, expected = evaluation_agent.grade(row, answer)
            details.append({**row, "correct": ok, "chosen_text": chosen, "expected_text": expected})
        result = {"correct": sum(r["correct"] for r in details), "total": len(details), "details": details,
                  "answers": submission.answers, "grading": "deterministic",
                  "key": "mixed_sources" if any(r.get("kind") == "extractive" or r.get("source") for r in rows) else "model_generated"}
        item["result"] = result
        store.update_item(db, key, item)
        return result


@router.post("/cards")
def create_cards(q: ActivityRequest):
    rows = structured(q, Card, "Crée des cartes courtes portant sur des concepts distincts.")
    result = []
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            payload = {**row, "due": store.timestamp(), "interval": 0, "reviews": 0}
            key = store.save_item(db, q.document_id, "card", payload)
            result.append({"id": key, **payload})
    return result


@router.post("/cards/manual")
def create_manual_card(q: ManualCardRequest):
    doc = core.document_or_404(q.document_id)
    page = min(doc["pages"], max(1, q.page))
    payload = {
        "question": q.question.strip(),
        "answer": q.answer.strip(),
        "page": page,
        "deck": q.deck.strip() or ("Cartes à masques" if q.masks else "Mes fiches"),
        "due": store.timestamp(),
        "interval": 0,
        "reviews": 0,
    }
    if q.figure_index is not None:
        payload["figure_index"] = q.figure_index
    if q.masks:
        payload["masks"] = [m.model_dump() for m in q.masks]
    key = store.save(q.document_id, "card", payload)
    return {"id": key, **payload}


@router.delete("/{document_id}/cards/{key}", status_code=204)
def delete_card(document_id: str, key: str):
    core.document_or_404(document_id)
    with store.connect() as db:
        found = store.read_item(db, document_id, "card", key)
        if found is None:
            raise HTTPException(404, "Carte introuvable")
        db.execute("DELETE FROM study_items WHERE id=? AND document_id=? AND kind='card'", (key, document_id))
    return None


@router.post("/notes")
def save_note(q: NoteRequest):
    core.document_or_404(q.document_id)
    title = q.title.strip() or "Note sans titre"
    payload = {
        "title": title,
        "content": q.content,
        "template": q.template.strip(),
        "updated": store.timestamp(),
    }
    if q.id:
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = store.read_item(db, q.document_id, "note", q.id)
            if existing is None:
                raise HTTPException(404, "Note introuvable")
            store.update_item(db, q.id, payload)
        return {"id": q.id, **payload}
    key = store.save(q.document_id, "note", payload)
    return {"id": key, **payload}


@router.delete("/{document_id}/notes/{key}", status_code=204)
def delete_note(document_id: str, key: str):
    core.document_or_404(document_id)
    with store.connect() as db:
        existing = store.read_item(db, document_id, "note", key)
        if existing is None:
            raise HTTPException(404, "Note introuvable")
        db.execute("DELETE FROM study_items WHERE id=? AND document_id=? AND kind='note'", (key, document_id))
    return None


@router.delete("/{document_id}/sessions/{session_id}/turns/{turn_index}", status_code=204)
def delete_session_turn(document_id: str, session_id: str, turn_index: int):
    core.document_or_404(document_id)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        turns = store.read_item(db, document_id, "session", session_id)
        if turns is None or turn_index < 0 or turn_index >= len(turns):
            raise HTTPException(404, "Élément introuvable")
        turns.pop(turn_index)
        if turns:
            store.update_item(db, session_id, turns)
        else:
            db.execute("DELETE FROM study_items WHERE id=? AND document_id=? AND kind='session'", (session_id, document_id))
    return None


def _extract_note_cards(title, content):
    cards = []
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    i = 0
    while i < len(lines):
        line = lines[i]
        # Pattern 1: Q: ... / R: ... (or A: ...)
        q_match = re.match(r"^(?:Q|Question)\s*[:：]\s*(.+)$", line, flags=re.IGNORECASE)
        if q_match and i + 1 < len(lines):
            a_match = re.match(r"^(?:R|A|R[eé]ponse|Answer)\s*[:：]\s*(.+)$", lines[i + 1], flags=re.IGNORECASE)
            if a_match:
                cards.append({"question": q_match.group(1).strip()[:800], "answer": a_match.group(1).strip()[:1200]})
                i += 2
                continue
        # Pattern 2: Term :: Definition or - **Term** : Definition
        pair = re.match(r"^(?:[-*•]\s*)?(?:\*\*)?([^:*\n]{3,140}?)(?:\*\*)?\s*(?:::|[:：])\s+(.{6,900})$", line)
        if pair and not line.startswith("#"):
            term, definition = pair.group(1).strip(), pair.group(2).strip()
            if term.lower() not in {"date", "cours", "sujet", "objectif", "titre", "résumé", "resume"}:
                q_text = term if term.endswith("?") else f"Qu’est-ce que « {term} » ?"
                cards.append({"question": q_text[:800], "answer": definition[:1200]})
        i += 1
    if not cards:
        # Fallback: turn markdown headings + following body into cards
        heading = ""
        body = []
        for line in lines:
            h = re.match(r"^#{1,4}\s+(.+)$", line)
            if h:
                if heading and body:
                    cards.append({"question": f"Que retenir sur « {heading} » ?", "answer": " ".join(body)[:1200]})
                heading = h.group(1).strip()
                body = []
            elif heading:
                body.append(line.lstrip("-*• "))
        if heading and body:
            cards.append({"question": f"Que retenir sur « {heading} » ?", "answer": " ".join(body)[:1200]})
    if not cards and len(" ".join(lines)) >= 12:
        cards.append({"question": f"Quel est l’essentiel de la note « {title} » ?", "answer": " ".join(lines)[:1200]})
    return cards[:12]


@router.post("/{document_id}/notes/{key}/to-cards")
def note_to_cards(document_id: str, key: str):
    core.document_or_404(document_id)
    with store.connect() as db:
        note = store.read_item(db, document_id, "note", key)
    if note is None:
        raise HTTPException(404, "Note introuvable")
    title = note.get("title") or "Note"
    content = (note.get("content") or "").strip()
    if len(content) < 10:
        raise HTTPException(422, "Écrivez au moins une idée dans votre note avant de créer des fiches.")
    extracted = _extract_note_cards(title, content)
    if not extracted:
        raise HTTPException(422, "Impossible d’extraire des fiches depuis cette note.")
    created = []
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in extracted:
            payload = {
                "question": row["question"],
                "answer": row["answer"],
                "page": 1,
                "deck": f"Note · {title}"[:120],
                "note_id": key,
                "due": store.timestamp(),
                "interval": 0,
                "reviews": 0,
            }
            card_id = store.save_item(db, document_id, "card", payload)
            created.append({"id": card_id, **payload})
    return {"cards": created, "count": len(created)}


@router.post("/{document_id}/cards/{key}/review")
def rate_card(document_id: str, key: str, review: Review):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        card = store.read_item(db, document_id, "card", key)
        if card is None:
            raise HTTPException(404, "Carte introuvable")
        now = datetime.now(timezone.utc)
        if datetime.fromisoformat(card["due"]) > now:
            raise HTTPException(409, "Carte déjà planifiée")
        interval = card["interval"]
        days = {"again": 0, "hard": max(1, interval), "good": max(1, interval * 2),
                "easy": max(3, interval * 3)}[review.rating]
        days = min(days, 365)
        card.update(interval=days, reviews=card["reviews"] + 1,
                    due=(now + (timedelta(days=days) if days else timedelta(minutes=10))).isoformat())
        store.update_item(db, key, card)
    return card


@router.get("/{document_id}")
def dashboard(document_id: str):
    core.document_or_404(document_id)
    values = {"sessions": [], "cards": [], "quizzes": [], "podcasts": [], "notes": []}
    for row in store.items(document_id, exclude_embeddings=True):
        key, payload = row["id"], row["payload"]
        if row["kind"] == "session":
            values["sessions"].append({"id": key, "turns": payload})
        elif row["kind"] == "card":
            values["cards"].append({"id": key, **payload})
        elif row["kind"] == "podcast":
            values["podcasts"].append({"id": key, **payload})
        elif row["kind"] == "note":
            values["notes"].append({"id": key, "updated": row["updated"], **payload})
        elif row["kind"] == "quiz":
            values["quizzes"].append({"id": key, "date": row["updated"], "exam": payload["exam"],
                                       "questions": public_quiz(payload), "result": payload["result"]})
    results = [q["result"] for q in values["quizzes"] if q["result"]]
    misses = {}
    for result in results:
        for row in result["details"]:
            if not row["correct"]:
                misses[row["page"]] = misses.get(row["page"], 0) + 1
    total_cards = len(values["cards"])
    reviewed_cards = sum(1 for c in values["cards"] if c.get("reviews", 0) > 0)
    coverage_pct = round(100 * reviewed_cards / total_cards) if total_cards else 0
    values["progress"] = {"graded_correct": sum(r["correct"] for r in results),
                          "graded_total": sum(r["total"] for r in results),
                          "self_assessed": storage.get_progress(document_id),
                          "review_pages": sorted(misses, key=lambda page: (-misses[page], page)),
                          "due_cards": sum(c["due"] <= store.timestamp() for c in values["cards"]),
                          "total_cards": total_cards,
                          "reviewed_cards": reviewed_cards,
                          "coverage_pct": coverage_pct}
    return values


class IllustrationRequest(BaseModel):
    document_id: str
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)


class IllustrationMatchRequest(BaseModel):
    document_id: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    sentences: list[str] = Field(max_length=60)


@router.get("/illustrations/status")
def illustrations_status(document_id: str = ""):
    from . import lesson_images
    if document_id:
        core.document_or_404(document_id)
    return lesson_images.status(document_id)


@router.post("/illustrations/prepare")
def prepare_illustrations(req: IllustrationRequest):
    """Prepare the pictures of a course, or of some of its pages, in the background."""
    from . import lesson_images
    pages = [int(c.get("page") or 1) for c in core.document_or_404(req.document_id).get("chunks") or []]
    if not pages:
        raise HTTPException(422, "Ce cours n'a pas de texte à illustrer.")
    added = lesson_images.prepare(req.document_id, req.start or min(pages), req.end or max(pages))
    return {"added": added, **lesson_images.status(req.document_id)}


@router.post("/illustrations/stop")
def stop_illustrations(req: IllustrationRequest):
    from . import lesson_images
    core.document_or_404(req.document_id)
    removed = lesson_images.cancel(req.document_id)
    return {"removed": removed, **lesson_images.status(req.document_id)}


@router.post("/illustrations/match")
def match_illustrations(req: IllustrationMatchRequest):
    """Pictures finished since the lesson segment was sent."""
    from . import lesson_images
    core.document_or_404(req.document_id)
    found = (lesson_images.match(req.document_id, req.start, req.end, req.sentences)
             if lesson_images.enabled() else [None] * len(req.sentences))
    return {"images": found}
