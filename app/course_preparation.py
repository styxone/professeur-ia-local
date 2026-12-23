"""Typed local orchestrator coordinating Professoria's 8 specialized agents.

Respects GTX 1070 8 GB VRAM constraints by serializing heavy local LLM calls
(default max_workers=1) while exposing per-agent execution traces, caching,
retry/repair hooks, and cancellation support.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar, copy_context
import os
from threading import Event
from time import perf_counter
from typing import Any, Callable

from fastapi import HTTPException

from . import agents, diagnostics


def _worker_limit() -> int:
    return 2 if os.getenv("PROFESSEUR_PREPARATION_WORKERS") == "2" else 1


_workers = _worker_limit()
_pool = ThreadPoolExecutor(max_workers=_workers, thread_name_prefix="course-preparation")

active_role = ContextVar("active_agent_role", default="")
agent_model = ContextVar("agent_model", default="")
_stage_calls: ContextVar[list[dict[str, Any]] | None] = ContextVar("preparation_stage_calls", default=None)

# Explicit dependency graph for the 8 specialized agents
AGENT_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    agents.AgentRole.DOCUMENT.value: (),
    agents.AgentRole.TRANSLATION.value: (agents.AgentRole.DOCUMENT.value,),
    agents.AgentRole.PEDAGOGY.value: (agents.AgentRole.TRANSLATION.value,),
    agents.AgentRole.ILLUSTRATION.value: (agents.AgentRole.PEDAGOGY.value,),
    agents.AgentRole.COMPOSITION.value: (agents.AgentRole.ILLUSTRATION.value,),
    agents.AgentRole.VOICE.value: (agents.AgentRole.COMPOSITION.value,),
    agents.AgentRole.EVALUATION.value: (agents.AgentRole.TRANSLATION.value,),
    agents.AgentRole.QUALITY.value: (
        agents.AgentRole.PEDAGOGY.value,
        agents.AgentRole.COMPOSITION.value,
    ),
}


def record_model_call(**fields: Any) -> None:
    """Attach one model call to the stage being measured, when a stage is running."""
    calls = _stage_calls.get()
    if calls is None:
        return
    calls.append({key: value for key, value in fields.items() if value is not None})


def measure(timings: dict[str, Any], stage: str, task: Callable[[], Any], *, provider: str | None = None) -> Any:
    calls: list[dict[str, Any]] = []
    token = _stage_calls.set(calls)
    from . import budget, model
    started = perf_counter()
    role_token = active_role.set(stage)
    consent_token = choice_token = name_token = provider_token = None
    try:
        if stage in budget.AGENT_ROLES:
            cfg = budget.load_config()
            requested = cfg["agent_routing"].get(stage, "ollama")
            if provider and provider != "ollama":
                # Explicit server-side routing (e.g. lesson_visual follows the active
                # cloud provider): still requires existing consent + authorized mode
                # + provider enabled; never enables remote use on its own.
                authorized = bool(
                    model.remote_consent.get()
                    and cfg.get("mode") != "local"
                    and cfg.get("remote_authorized")
                    and (cfg["providers"].get(provider) or {}).get("enabled")
                )
                name = cfg["agent_models"].get(stage, "") if authorized else ""
                if authorized:
                    provider_token = model.remote_provider.set(provider)
            else:
                authorized = (model.remote_consent.get() and requested != "ollama"
                              and model.remote_provider.get() == requested
                              and budget.resolve_provider_for_agent(stage) == requested)
                name = cfg["agent_models"].get(stage, "") if authorized or requested == "ollama" else ""
            consent_token = model.remote_consent.set(authorized)
            name_token = agent_model.set(name)
            if not authorized and name:
                choice_token = model.model_choice.set(name)
        return task()
    finally:
        if choice_token is not None:
            model.model_choice.reset(choice_token)
        if consent_token is not None:
            model.remote_consent.reset(consent_token)
        if name_token is not None:
            agent_model.reset(name_token)
        if provider_token is not None:
            model.remote_provider.reset(provider_token)
        active_role.reset(role_token)
        _stage_calls.reset(token)
        timings[stage] = round(1000 * (perf_counter() - started))
        if calls:
            timings[stage + "_calls"] = calls


def _prepare_evaluation(evaluation: Callable[[], Any]) -> Any:
    try:
        return evaluation()
    except HTTPException as exc:
        diagnostics.log_event("COURSE_PREPARATION", "Quiz preparation deferred", status=exc.status_code)
        return None


def prepare_document(prepare: Callable[[], Any]) -> Any:
    return _pool.submit(copy_context().run, prepare).result()


def prepare_chapter(pedagogy: Callable[[], Any], evaluation: Callable[[], Any], *, timings: dict[str, Any] | None = None, gate: Callable[[], bool] | None = None):
    """Prepare the narration and, independently, the evaluation before delivery."""
    timings = timings if timings is not None else {}

    def explain():
        return measure(timings, "pedagogy", pedagogy)

    def assess():
        if gate is not None and not gate():
            diagnostics.log_event("COURSE_PREPARATION", "Quiz preparation skipped", reason="lesson_quality_gate")
            return None
        return measure(timings, "evaluation", lambda: _prepare_evaluation(evaluation))

    if _workers == 1 or gate is not None:
        # With a quality gate, always evaluate pedagogy first so the gate sees the report.
        return _pool.submit(copy_context().run, lambda: (explain(), assess())).result()

    answer = _pool.submit(copy_context().run, explain)
    quiz = _pool.submit(copy_context().run, assess)
    try:
        return answer.result(), quiz.result()
    finally:
        if not answer.done():
            answer.cancel()
        if not quiz.done():
            quiz.cancel()


class ChapterOrchestrator:
    """Stateful orchestrator for a single chapter's 8-agent pipeline."""

    def __init__(self, timings: dict[str, Any] | None = None, cancel_event: Event | None = None):
        self.timings: dict[str, Any] = timings if timings is not None else {}
        self.cancel_event = cancel_event or Event()
        self.traces: list[agents.AgentTrace] = []

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise HTTPException(499, "Préparation annulée par l'utilisateur.")

    def record_trace(
        self,
        role: agents.AgentRole | str,
        status: agents.AgentStatus | str,
        *,
        duration_ms: int = 0,
        model: str = "",
        notes: str = "",
        quality_score: float | None = None,
        attempts: int = 1,
    ) -> agents.AgentTrace:
        role_val = role.value if isinstance(role, agents.AgentRole) else str(role)
        status_val = status.value if isinstance(status, agents.AgentStatus) else str(status)
        trace = agents.AgentTrace(
            role=role_val,
            status=status_val,
            duration_ms=duration_ms,
            model=model,
            notes=notes,
            quality_score=quality_score,
            attempts=attempts,
        )
        self.traces.append(trace)
        self.timings["agents"] = [t.to_dict() for t in self.traces]
        return trace

    def run_stage(
        self,
        role: agents.AgentRole,
        task: Callable[[], Any],
        *,
        model: str = "",
        retries: int = 0,
    ) -> Any:
        self.check_cancelled()
        attempts = 0
        last_exc: Exception | None = None
        started = perf_counter()
        while attempts <= retries:
            attempts += 1
            try:
                result = measure(self.timings, role.value, task)
                elapsed = round(1000 * (perf_counter() - started))
                status = agents.AgentStatus.RETRIED if attempts > 1 else agents.AgentStatus.RAN
                self.record_trace(role, status, duration_ms=elapsed, model=model, attempts=attempts)
                return result
            except Exception as exc:
                last_exc = exc
                if attempts > retries:
                    elapsed = round(1000 * (perf_counter() - started))
                    self.record_trace(role, agents.AgentStatus.FAILED, duration_ms=elapsed, model=model, notes=type(exc).__name__, attempts=attempts)
                    raise
        if last_exc:
            raise last_exc

    def finalize_scene_and_quality(
        self,
        *,
        answer: str,
        passages: list[dict[str, Any]],
        visual: dict[str, Any] | None,
        language: str = "fr",
        preparation: dict[str, Any] | None = None,
        quiz: dict[str, Any] | None = None,
        figures: list[dict[str, Any]] | None = None,
        tables: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, agents.QualityReport]:
        """Run Agent 5 (Composition) + Agent 8 (Quality Control) with automatic visual repair."""
        repairs: list[str] = []
        domain = agents.detect_subject_domain(
            (visual or {}).get("title") or "",
            answer or "",
            " ".join((p.get("text") or "")[:250] for p in (passages or [])[:3]),
        )

        # Agent 5 — Visual Composition
        comp_started = perf_counter()
        composition = agents.compose_scene_plan(
            visual,
            answer,
            passages,
            language,
            domain=domain,
            figures=figures,
            tables=tables,
        )
        scene_ok, scene_issues = agents.evaluate_scene_quality(visual, composition)
        comp_status = agents.AgentStatus.RAN

        # Agent 8 Repair Loop if visual is generic or overlapping (or missing when repair_missing=True)
        # A study map (owner, 23 Dec) is built from the whole course by agent 3 and is never
        # replaced by a 4-card repair built from a few passages.
        study_map = bool(visual and visual.get("layout") == "study_map")
        if not scene_ok and not study_map and (visual is not None or (preparation is not None and len((answer or "").strip()) >= 120)):
            repaired_visual = agents.repair_visual_from_context(visual, answer, passages, language, domain=domain)
            if repaired_visual:
                visual = repaired_visual
                composition = agents.compose_scene_plan(
                    visual,
                    answer,
                    passages,
                    language,
                    domain=domain,
                    figures=figures,
                    tables=tables,
                )
                repairs.append("visual_repaired:" + ",".join(scene_issues[:3]))
                comp_status = agents.AgentStatus.REPAIRED

        comp_ms = round(1000 * (perf_counter() - comp_started))
        self.timings["composition"] = comp_ms
        self.record_trace(
            agents.AgentRole.COMPOSITION,
            comp_status if composition else agents.AgentStatus.SKIPPED,
            duration_ms=comp_ms,
            notes=f"layout={(composition or {}).get('layout', 'none')},domain={domain}",
        )

        # Agent 8 — Quality Control
        qc_started = perf_counter()
        report = agents.evaluate_chapter_quality(
            answer=answer,
            passages=passages,
            visual=visual,
            composition=composition,
            preparation=preparation,
            quiz=quiz,
            repairs_applied=repairs,
        )
        qc_ms = round(1000 * (perf_counter() - qc_started))
        self.timings["quality"] = qc_ms
        self.record_trace(
            agents.AgentRole.QUALITY,
            agents.AgentStatus.REPAIRED if repairs else (agents.AgentStatus.RAN if report.passed else agents.AgentStatus.FALLBACK),
            duration_ms=qc_ms,
            quality_score=report.score,
            notes=",".join(report.issues[:4]) if report.issues else "ok",
        )

        diagnostics.log_event(
            "AGENT_QUALITY",
            "Chapter quality evaluated",
            passed=report.passed,
            score=report.score,
            domain=domain,
            layout=(composition or {}).get("layout"),
            issues=report.issues[:4],
            repairs=repairs,
        )
        return visual, composition, report
