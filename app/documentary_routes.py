"""Compatibility entry point for the opt-in documentary workflow."""
from contextlib import nullcontext
from hashlib import sha256
from io import BytesIO
import os
from subprocess import SubprocessError

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .documentary_contracts import DocumentaryTask, ResourceAdapter
from . import core, course_tables, documentary, documentary_store, library, media, resource_manager, storage, study_store

router = APIRouter()


class DocumentaryRequest(BaseModel):
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    title: str = Field(default="", max_length=200)


def _enabled():
    if os.getenv("PROFESSEUR_DOCUMENTARY_V1") != "1":
        raise HTTPException(404, "Dossier documentaire expérimental indisponible.")


def source_pages(doc, start, end, pdf=None, units=(), *, check_cancelled=lambda: None):
    pages = {}
    rebuilt = core.page_texts([chunk for chunk in doc["chunks"] if start <= chunk["page"] <= end])
    for number in range(start, end + 1):
        check_cancelled()
        pages[number] = {"text": rebuilt.get(number, ""), "method": "legacy_text"}
        if 0 < number <= len(units):
            unit = units[number - 1]
            pages[number].update(url=unit.get("url"), language=unit.get("language"))
    if pdf:
        try:
            reader = PdfReader(BytesIO(pdf))
            for number in range(start, end + 1):
                check_cancelled()
                page = reader.pages[number - 1]
                text = page.extract_text(extraction_mode="layout") or ""
                if text.strip():
                    pages[number].update(text=text, method="pdf_text_layout")
                resources = page.get("/Resources")
                image_objects = resources.get_object().get("/XObject") if resources else None
                if not text.strip() or image_objects:
                    pages[number]["visual_review"] = True
        except (IndexError, ValueError, OSError, PdfReadError):
            pass
    if pdf and os.getenv("PROFESSEUR_DOCUMENTARY_OCR") == "1":
        candidates = [number - 1 for number, page in pages.items()
                      if page.get("visual_review") and len(page["text"].split()) < 45][:8]
        if candidates:
            try:
                def pending_pages():
                    for candidate in candidates:
                        check_cancelled()
                        yield candidate

                for index, recognized in media.ocr_pages(pdf, pending_pages()):
                    check_cancelled()
                    page = pages[index + 1]
                    if recognized.strip():
                        page["ocr_text"] = recognized.strip()
            except resource_manager.TaskCancelledError:
                raise
            except (ImportError, RuntimeError, ValueError, OSError, SubprocessError):
                pass
    return pages


def compatibility_passages(dossier):
    return [{"page": item["locator"]["page"], "text": item["text"],
             "evidence_id": item["id"], "source_kind": item["kind"]}
            for item in dossier["evidence"] if item["kind"] in {"text", "table_cell"}]


@router.post("/documents/{document_id}/documentary-dossier")
def build_documentary_dossier(document_id: str, request: DocumentaryRequest):
    _enabled()
    return get_documentary_dossier(document_id, request)


def documentary_adapter():
    if os.getenv("PROFESSEUR_RESOURCE_MANAGER") != "1":
        return None
    if resource_manager.RESOURCE_MANAGER_CONTRACT_VERSION.split(".")[0] != "1":
        raise HTTPException(503, "Gestionnaire de ressources incompatible.")
    return ResourceAdapter(resource_manager.get_resource_manager(), resource_manager.ResourceRequest,
                           resource_manager.Priority, resource_manager.WorkloadType)


def get_documentary_dossier(document_id: str, request: DocumentaryRequest, *, priority='P1'):
    chapter = request.model_dump()
    key = documentary.fingerprint(chapter)
    page_count, revision, cached = documentary_store.source_identity(document_id, key)
    if page_count is None:
        raise HTTPException(404, "Document introuvable.")
    if request.end < request.start or request.end > page_count:
        raise HTTPException(422, "Pages du chapitre invalides.")
    if cached:
        return {"cached": True, "dossier": cached}
    task = DocumentaryTask(task_id=documentary.fingerprint([document_id, revision, key]),
                           role="document", priority=priority, document_id=document_id, revision=revision)
    lease = documentary_store.reserve(task)
    if not lease:
        raise HTTPException(409, detail={"status": "running", "task_id": task.task_id})
    try:
        adapter = documentary_adapter()
        physical_task = task.model_copy(update={"task_id": documentary.fingerprint([task.task_id, lease])})
        if not documentary_store.active(task, lease):
            raise resource_manager.TaskCancelledError(task.task_id)
        admission = adapter.acquire(physical_task, "OCR_DOC", metadata={"revision": revision, "dependencies": physical_task.dependencies}) if adapter else nullcontext()
        with admission as resource:
            def check_cancelled():
                if resource and resource.allocation.cancel_event.is_set():
                    raise resource_manager.TaskCancelledError(task.task_id)

            if not documentary_store.active(task, lease):
                raise resource_manager.TaskCancelledError(task.task_id)
            check_cancelled()
            doc = core.document_or_404(document_id)
            pdf = storage.get_pdf(document_id)
            sources = study_store.items(document_id, "source")
            units = sources[0]["payload"].get("units", []) if sources else []
            pages = source_pages(doc, request.start, request.end, pdf, units, check_cancelled=check_cancelled)
            check_cancelled()
            tables = course_tables.extract_tables(document_id, start=request.start, end=request.end) if pdf else []
            check_cancelled()
            figures = library._extract_pdf_figures(document_id, doc) if pdf else []
            check_cancelled()
            figures = [figure for figure in figures if request.start <= figure["page"] <= request.end]
            visual_revision = sha256(pdf).hexdigest() if pdf and (figures or any(
                page.get("visual_review") for page in pages.values())) else None
            content_key = documentary.fingerprint([documentary.SCHEMA_VERSION, pages, tables, figures, visual_revision])
            dossier = documentary_store.reuse_chapter(document_id, key, content_key, revision)
            reused = dossier is not None
            if dossier is None:
                dossier = documentary.compile_dossier(document_id, revision, chapter, pages, tables=tables, figures=figures)
                dossier["missing"].extend({"page": page, "reason": "visual_content_requires_review"}
                                          for page, data in pages.items() if data.get("visual_review"))
                dossier["content_fingerprint"] = content_key
            status = "partial" if dossier["missing"] else "ready"
            check_cancelled()
        if not documentary_store.release(task, lease, status, publish=(key, dossier), require_current=True):
            documentary_store.release(task, lease, "stale")
            raise HTTPException(409, detail={"status": "cancelled_or_superseded", "task_id": task.task_id})
        return {"cached": False, "dossier": dossier, "task_id": task.task_id, "status": status, "chapter_reused": reused}
    except resource_manager.TaskCancelledError as error:
        documentary_store.release(task, lease, "cancelled")
        raise HTTPException(409, detail={"status": "cancelled_or_superseded", "task_id": task.task_id}) from error
    except (resource_manager.BackpressureError, TimeoutError) as error:
        documentary_store.release(task, lease, "failed")
        raise HTTPException(503, "Préparation documentaire temporairement indisponible.") from error
    except Exception:
        documentary_store.release(task, lease, "failed")
        raise


@router.delete("/documents/{document_id}/documentary-tasks/{task_id}")
def cancel_documentary_task(document_id: str, task_id: str):
    _enabled()
    core.document_or_404(document_id)
    lease = documentary_store.cancel(document_id, task_id, return_lease=True)
    if lease and (adapter := documentary_adapter()):
        adapter.cancel(documentary.fingerprint([task_id, lease]))
    return {"cancelled": bool(lease)}
