"""Interactive learning routes. Answer keys remain in SQLite until submission."""
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

from . import credentials, core, diagnostics, gemini_live, image_gen, learn_import, media, model, pedagogy, storage, study_store as store, web_study

router = APIRouter(prefix="/study")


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


class TutorRequest(StudyRequest):
    session: str | None = Field(default=None, max_length=32)
    question: str = Field(min_length=1, max_length=4000)
    mode: Literal["question", "lesson", "next", "summary", "mindmap"] = "question"
    source_mode: Literal["source", "ai"] = "source"
    visual: bool = False
    illustration: bool = False
    generate_image: bool = False
    conversational: bool = False
    stream: bool = False
    web_fallback: bool = False
    chapter: ChapterRange | None = None
    pages: list[int] = Field(default_factory=list, max_length=15)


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
    answers: list[int] = Field(min_length=1, max_length=15)


class Review(BaseModel):
    rating: Literal["again", "hard", "good", "easy"]


def materials(chunks, limit=5):
    return [chunks[i * len(chunks) // min(limit, len(chunks))]
            for i in range(min(limit, len(chunks)))]


def prompt_for(request, task, passages, learner=None, course_outline=None):
    header = pedagogy.core_teacher_header(request.language, request.level)
    payload = {"extraits": passages, "échange": learner}
    if course_outline:
        payload["plan_complet_du_cours"] = course_outline
    return (
        f"{header} {task}\n"
        "Appuie-toi sur le plan du cours et les extraits ci-dessous pour expliquer clairement, et cite les références [Page N].\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def public_quiz(item):
    return [{key: row[key] for key in ("question", "options")} for row in item["questions"]]


def direct_spoken_answer(raw):
    answer = raw.partition("[[EXERCICE]]")[0].strip()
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


def tutor_text(q, passages, recent, course_outline=None):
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
    )
    raw = core.generate(prompt_for(q, task, passages, {"historique": recent, "question": q.question}, course_outline=course_outline))
    explanation, _, practice = raw.partition("[[EXERCICE]]")
    explanation = explanation.strip()[:4200] or raw[:4200]
    if q.mode == "summary" or q.chapter:
        return explanation
    label, fallback = (
        ("Question de vérification", "Peux-tu expliquer l’idée principale avec tes propres mots")
        if q.language == "fr" else
        ("Check your understanding", "Can you explain the main idea in your own words")
    )
    question = practice.strip().partition("?")[0].strip()[:180] if "?" in practice else fallback
    return f"{explanation}\n\n{label}\n{question or fallback}?"


def _summary_sections(answer, passages, language="fr"):
    """Split a generated summary into accordion-ready sections with page citations."""
    allowed_pages = sorted({p["page"] for p in passages})
    default_pages = allowed_pages[:2] if allowed_pages else [1]
    sections = []
    current_title = ""
    current_lines = []

    def flush():
        nonlocal current_title, current_lines
        body = "\n".join(line for line in current_lines if line.strip()).strip()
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


def lesson_visual(q, passages, explanation):
    task = (
        "Crée un seul visuel simple qui répond à la question. Utilise la page indiquée comme source unique. "
        "Retourne un objet JSON avec kind, title, page et items (2 à 5 objets avec label et detail). "
        "kind vaut diagram pour des étapes reliées ou des éléments associés, timeline pour une chronologie, "
        "bars pour des valeurs positives réellement comparables dans une même unité. Pour bars uniquement, "
        "detail contient le nombre exact du support, sans unité, et title précise l’unité. "
        "Pour timeline, label commence par la date et detail explique l’événement. "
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


def _persist_turn(document_id, session, turn, *, profile_key=None):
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
        return store.save(document_id, "session", [turn])
    finally:
        if token is not None:
            store.profile.reset(token)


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


@router.post("/tutor")
def tutor(q: TutorRequest):
    doc = core.document_or_404(q.document_id)
    history = []
    if q.session:
        with store.connect() as db:
            history = store.read_item(db, q.document_id, "session", q.session)
        if history is None:
            raise HTTPException(404, "Session introuvable")
    query = " ".join([turn["question"] for turn in history[-2:]] + [q.question])
    course_outline = None
    if q.chapter:
        passages = materials(chapter_chunks(doc["chunks"], q.chapter))
    elif q.conversational and q.mode == "question":
        passages = _select_conversational_passages(q.document_id, doc, q.question, history, q.pages, limit=5)
        course_outline = _course_outline(q.document_id, doc, q.question)
    elif q.pages:
        passages = materials([chunk for chunk in doc["chunks"] if chunk["page"] in q.pages])
    elif q.mode in {"summary", "mindmap"} or (q.mode == "lesson" and not history):
        passages = materials(doc["chunks"])
    else:
        passages = _select_conversational_passages(q.document_id, doc, q.question, history, [], limit=5)
        course_outline = _course_outline(q.document_id, doc, q.question)
    if not passages:
        passages = materials(doc["chunks"])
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

    if q.stream and q.conversational and q.mode == "question":
        prompt = prompt_for(q, CONVERSATIONAL_TASK, passages, {"historique": recent, "question": q.question,
                                                              **({"web": web_rows} if web_rows else {})},
                            course_outline=course_outline)
        messages = _chat_messages(q, passages, recent, web_rows, course_outline=course_outline)
        sources = sorted({p["page"] for p in passages})
        profile_key = store.profile.get()
        f_tok = model.fast_mode.set(True)
        try:
            stream_iter = core.stream_chat(messages, prompt)
        finally:
            model.fast_mode.reset(f_tok)

        def event_stream():
            collected = ""
            pending = ""
            emitted_any = False
            try:
                for piece in stream_iter:
                    collected += piece
                    if "[[EXERCICE]]" in collected:
                        before = collected.partition("[[EXERCICE]]")[0]
                        delta = before[len(collected) - len(piece):]
                        if delta:
                            pending += delta
                            yield json.dumps({"type": "delta", "value": delta}, ensure_ascii=False) + "\n"
                        break
                    pending += piece
                    yield json.dumps({"type": "delta", "value": piece}, ensure_ascii=False) + "\n"
                    # Emit clip 1 once we have a real opening phrase (>= 55 chars or sentence end >= 24 chars),
                    # then bundle the rest into 1 smooth continuous clip (flush only >= 700 chars) to avoid choppy audio cuts.
                    if not emitted_any and len(pending) >= 45:
                        ready, pending = _extract_ready_sentences(pending)
                        if ready:
                            first = direct_spoken_answer(" ".join(ready))
                            if first:
                                emitted_any = True
                                yield json.dumps({"type": "sentence", "value": first}, ensure_ascii=False) + "\n"
                    elif emitted_any and len(pending) >= 700:
                        ready, pending = _extract_ready_sentences(pending)
                        if ready:
                            block = " ".join(ready).strip()
                            if block:
                                yield json.dumps({"type": "sentence", "value": block}, ensure_ascii=False) + "\n"
                tail = pending.strip()
                answer = direct_spoken_answer(collected)
                turn = {"question": q.question, "mode": q.mode, "answer": answer,
                        "language": q.language, "sources": sources, "conversational": True}
                if web_sources:
                    turn["web_sources"] = web_sources
                if re.search(
                    r"\b(?:cr[eé]\w*|g[eé]n[eè]r\w*|dessin\w*|fais|montre|produis)\b.{0,40}\b(?:image\w*|illustration\w*|infographi\w*|visuel\w*|dessin\w*|sch[eé]ma\w*)\b|\bimage\s+contextuelle\b",
                    q.question,
                    re.IGNORECASE,
                ):
                    try:
                        p_num = sources[0] if sources else 1
                        ctx_txt = "\n\n".join(p["text"][:800] for p in passages[:3])
                        vis_title = q.question[:90]
                        img_meta = image_gen.generate_contextual_image(
                            title=vis_title,
                            context_text=ctx_txt or answer,
                            question=q.question,
                            language=q.language,
                            style="editorial",
                            allow_remote=True,
                        )
                        base_vis = excerpt_visual(passages, p_num, q.language) or {
                            "kind": "diagram",
                            "title": vis_title,
                            "page": p_num,
                            "items": [{"label": vis_title[:65], "detail": (answer or ctx_txt)[:200]}],
                        }
                        base_vis["title"] = vis_title[:100]
                        base_vis.update(img_meta)
                        turn["visual"] = base_vis
                        turn["illustration"] = True
                    except Exception:
                        pass
                key = _persist_turn(q.document_id, q.session, turn, profile_key=profile_key)
                final_events = ""
                if tail:
                    cleaned = direct_spoken_answer(tail) if not emitted_any else tail
                    if cleaned:
                        final_events += json.dumps({"type": "sentence", "value": cleaned}, ensure_ascii=False) + "\n"
                final_events += json.dumps({"type": "complete", "turn": {**turn, "session": key}}, ensure_ascii=False) + "\n"
                yield final_events
            except HTTPException as exc:
                yield json.dumps({"type": "error", "value": exc.detail}, ensure_ascii=False) + "\n"

        return StreamingResponse(event_stream(), media_type="application/x-ndjson")

    if web_rows and q.mode in {"lesson", "question", "next"}:
        web_passages = [
            *passages,
            *[{"page": 0, "text": f"[Ressource Web officielle : {r['title']} ({r.get('url', '')})] {r['snippet']}"} for r in web_rows[:3]],
        ]
        answer = tutor_text(q, web_passages, recent, course_outline=course_outline)
    else:
        answer = tutor_text(q, passages, recent, course_outline=course_outline) if q.mode != "mindmap" else ""
    turn = {"question": q.question, "mode": q.mode, "answer": answer, "language": q.language, "sources": sorted({p["page"] for p in passages})}
    if q.source_mode == "ai":
        turn["source_mode"] = "ai"
    if q.mode == "summary":
        turn["sections"] = _summary_sections(answer, passages, q.language)
    if web_sources:
        turn["web_sources"] = web_sources
    if q.conversational:
        turn["conversational"] = True
    visual_keywords = r"\b(schéma\w*|diagram\w*|frise\w*|chronolog\w*|graphique\w*|chart\w*|timeline\w*|dessin\w*|image\w*|illustrat\w*|carte\w*|map|infographi\w*|visuel\w*)\b"
    draw_keywords = r"\b(dessin\w*|image\w*|illustrat\w*|carte\w*|map|infographi\w*)\b"
    explicit_image_keywords = r"\b(?:cr[eé]\w*|g[eé]n[eè]r\w*|dessin\w*|fais|montre|produis)\b.{0,40}\b(?:image\w*|illustration\w*|infographi\w*|visuel\w*|dessin\w*)\b|\bimage\s+contextuelle\b"
    want_draw = bool(q.illustration or q.generate_image or re.search(draw_keywords, q.question, re.IGNORECASE))
    want_ai_image = bool(
        q.generate_image
        or re.search(explicit_image_keywords, q.question, re.IGNORECASE)
        or (q.mode == "lesson" and model.remote_provider.get() != "ollama")
    )
    if q.visual or want_draw or q.mode in {"lesson", "mindmap"} or re.search(visual_keywords, q.question, re.IGNORECASE):
        if want_draw and not q.illustration:
            q = q.model_copy(update={"illustration": True})
        turn["visual"] = lesson_visual(q, passages, answer)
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
                    model.remote_provider.get() != "ollama"
                    or q.generate_image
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
    key = _persist_turn(q.document_id, q.session, turn)
    return {**turn, "session": key}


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


def structured(q, schema, task):
    doc = core.document_or_404(q.document_id)
    if getattr(q, "pages", None):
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
    accepted = {}
    attempts = 0
    while len(accepted) < q.count and attempts < 2 + (q.count - 1) // 3:
        amount = min(4, q.count - len(accepted))
        output_schema = {
            "type": "object", "required": ["items"], "additionalProperties": False,
            "properties": {"items": {"type": "array", "minItems": amount, "maxItems": amount, "items": item_schema}},
        }
        instructions = (
            f"Produis exactement {amount} éléments distincts dans items. page est le numéro de la source. "
            f"Essai {attempts + 1}. Choisis des faits différents des questions déjà acceptées."
        )
        if schema == Choice:
            instructions += (" Copie dans correct_answer une réponse courte, mot pour mot depuis la page citée. "
                             "Donne deux distractors distincts et plausibles mais faux. "
                             "Cite textuellement correct_answer dans explanation, en expliquant pourquoi elle est juste.")
        prompt = prompt_for(q, task + " " + instructions, passages,
                            {"questions_déjà_acceptées": [row["question"] for row in accepted.values()]})
        try:
            raw = core.generate_json(prompt, output_schema)
        except HTTPException as exc:
            if schema == Choice and exc.status_code in (429, 500, 502, 503, 504):
                diagnostics.log_event("QUIZ_FALLBACK", "Model unavailable for quiz; using extractive course questions", level="WARNING", status=exc.status_code)
                break
            raise
        attempts += 1
        try:
            rows = json.loads(raw)["items"]
        except (KeyError, TypeError, ValueError):
            continue
        if not isinstance(rows, list) or len(rows) != amount:
            continue
        for candidate in rows:
            try:
                row = schema.model_validate(candidate)
            except ValidationError:
                continue
            if row.page not in pages or not row.question.strip():
                continue
            if schema == Choice:
                answer = normalized_words(row.correct_answer)
                present = any(p["page"] == row.page and answer in normalized_words(p["text"]) for p in passages)
                if (not answer.strip() or not present or answer not in normalized_words(row.explanation) or
                        any(answer == normalized_words(option) for option in row.distractors)):
                    continue
            accepted.setdefault(normalized_words(row.question), row.model_dump())
    if schema == Choice and len(accepted) < q.count:
        for row in extractive_questions(passages, q.language):
            accepted.setdefault(normalized_words(row["question"]), row)
            if len(accepted) == q.count:
                break
        if len(accepted) < q.count and chunks is not doc["chunks"]:
            for row in extractive_questions(materials(doc["chunks"]), q.language):
                accepted.setdefault(normalized_words(row["question"]), row)
                if len(accepted) == q.count:
                    break
    if schema == Choice and accepted:
        return list(accepted.values())[:q.count]
    if len(accepted) != q.count:
        raise HTTPException(502, "Le modèle ne fournit pas assez de questions valides. Réessayez avec un support plus détaillé.")
    return list(accepted.values())

def normalized_words(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def extractive_questions(passages, language):
    """Build fill-in questions whose answers can be checked against a verbatim sentence."""
    candidates = []
    vocabulary = {}
    seen_sentences = set()
    for passage in passages:
        for sentence in re.split(r"(?<=[.!?])\s+", passage["text"]):
            sentence = sentence.strip()
            key = normalized_words(sentence)
            if key in seen_sentences or not 32 <= len(sentence) <= 220 or sentence[-1] not in ".!?":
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
        return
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


@router.post("/quizzes")
def create_quiz(q: ActivityRequest):
    doc = core.document_or_404(q.document_id)
    sample_passages = materials(chapter_chunks(doc["chunks"], q.chapter) if q.chapter else doc["chunks"], limit=3)
    is_it = pedagogy.is_it_or_code_context(sample_passages, doc.get("name", ""))
    task = pedagogy.build_quiz_task(q.language, exam=q.exam, chapter=q.chapter, is_it=is_it)
    rows = structured(q, Choice, task)
    for row in rows:
        correct = row.pop("correct_answer")
        row["options"] = [correct, *row.pop("distractors")]
        random.SystemRandom().shuffle(row["options"])
        row["answer"] = row["options"].index(correct)
    item = {"questions": rows, "exam": q.exam, "result": None}
    return {"id": store.save(q.document_id, "quiz", item), "questions": public_quiz(item)}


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
        if len(rows) != len(submission.answers) or any(
            not 0 <= answer < len(row["options"]) for answer, row in zip(submission.answers, rows)
        ):
            raise HTTPException(422, "Une réponse valide est requise pour chaque question")
        details = [{**row, "correct": answer == row["answer"]} for answer, row in zip(submission.answers, rows)]
        result = {"correct": sum(r["correct"] for r in details), "total": len(details), "details": details,
                  "answers": submission.answers, "grading": "deterministic",
                  "key": "mixed_sources" if any(r.get("kind") == "extractive" for r in rows) else "model_generated"}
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

