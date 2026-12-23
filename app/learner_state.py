"""Persistent structured pedagogical learner state (Round 4, AUD-CGPT-03/04).

State is isolated by learner profile (separate profile SQLite + profile key),
course id, unit id and session id. Updates use optimistic revision checks so a
stale asynchronous turn can never overwrite newer pedagogical state.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field, replace
from enum import Enum

from . import study_store


class LearnerIntent(str, Enum):
    ANSWER_ATTEMPT = "answer_attempt"
    CLARIFICATION_REQUEST = "clarification_request"
    QUESTION = "question"
    UNCERTAINTY = "uncertainty"
    REPEAT_REQUEST = "repeat_request"
    INTERRUPTION = "interruption"
    RESUME_REQUEST = "resume_request"
    ACKNOWLEDGEMENT = "acknowledgement"
    OFF_TOPIC = "off_topic"
    AMBIGUOUS = "ambiguous"


class StaleLearnerStateError(RuntimeError):
    """Raised when a save would overwrite a newer revision of learner state."""


@dataclass
class AnswerEvaluation:
    outcome: str
    satisfied_criteria: list[str] = field(default_factory=list)
    missing_criteria: list[str] = field(default_factory=list)
    misconceptions: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LearnerState:
    profile_id: str
    course_id: str
    unit_id: str
    session_id: str
    current_objective_id: str = ""
    teaching_stage: str = "explain"
    pending_question_id: str | None = None
    pending_question: str | None = None
    expected_evidence_ids: list[str] = field(default_factory=list)
    expected_answer_criteria: list[str] = field(default_factory=list)
    demonstrated_concepts: list[str] = field(default_factory=list)
    unresolved_misconceptions: list[str] = field(default_factory=list)
    attempt_count: int = 0
    hint_level: int = 0
    resume_checkpoint: dict | None = None
    board_revision: str | None = None
    revision: int = 0
    # Additive, backward-compatible fields for adaptive progression.
    expected_answer: str = ""
    consecutive_correct: int = 0
    question_attempts: int = 0
    last_intent: str = ""
    last_action: str = ""
    last_outcome: str = ""
    # Round 10 forensic (D11): consecutive adaptive generation failures on this question.
    generation_failures: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "LearnerState":
        allowed = {f.name for f in cls.__dataclass_fields__.values()}
        clean = {key: value for key, value in payload.items() if key in allowed}
        defaults = cls(profile_id="", course_id="", unit_id="", session_id="")
        for name in allowed:
            clean.setdefault(name, getattr(defaults, name))
        return cls(**clean)

    def copy(self) -> "LearnerState":
        return replace(self,
                       expected_evidence_ids=list(self.expected_evidence_ids),
                       expected_answer_criteria=list(self.expected_answer_criteria),
                       demonstrated_concepts=list(self.demonstrated_concepts),
                       unresolved_misconceptions=list(self.unresolved_misconceptions),
                       resume_checkpoint=dict(self.resume_checkpoint) if self.resume_checkpoint else None)


def _ensure_table(db) -> None:
    db.execute(
        "CREATE TABLE IF NOT EXISTS learner_states ("
        "profile_key TEXT NOT NULL, course_id TEXT NOT NULL, unit_id TEXT NOT NULL, session_id TEXT NOT NULL, "
        "state_json TEXT NOT NULL, revision INTEGER NOT NULL, updated TEXT NOT NULL, "
        "PRIMARY KEY (profile_key, course_id, unit_id, session_id))"
    )
    db.execute("CREATE INDEX IF NOT EXISTS learner_states_by_profile "
               "ON learner_states(profile_key, course_id, session_id)")


def current_profile_id(profile_id: str | None = None) -> str:
    if profile_id is not None:
        return str(profile_id) or "default"
    return str(study_store.profile.get() or "") or "default"


def new_state(course_id: str, session_id: str, *, unit_id: str = "document",
              profile_id: str | None = None, objective_id: str = "",
              teaching_stage: str = "explain") -> LearnerState:
    return LearnerState(
        profile_id=current_profile_id(profile_id), course_id=str(course_id),
        unit_id=str(unit_id or "document"), session_id=str(session_id or uuid.uuid4().hex),
        current_objective_id=objective_id, teaching_stage=teaching_stage,
    )


def load_state(course_id: str, session_id: str, *, unit_id: str = "document",
               profile_id: str | None = None) -> LearnerState | None:
    if not course_id or not session_id:
        return None
    profile_key = current_profile_id(profile_id)
    try:
        with study_store.connect() as db:
            _ensure_table(db)
            row = db.execute(
                "SELECT state_json, revision FROM learner_states "
                "WHERE profile_key=? AND course_id=? AND unit_id=? AND session_id=?",
                (profile_key, str(course_id), str(unit_id or "document"), str(session_id)),
            ).fetchone()
        if not row:
            return None
        payload = json.loads(row["state_json"])
        if not isinstance(payload, dict):
            return None
        state = LearnerState.from_dict(payload)
        state.profile_id = profile_key
        state.course_id = str(course_id)
        state.unit_id = str(unit_id or "document")
        state.session_id = str(session_id)
        state.revision = int(row["revision"])
        for name in ("expected_answer_criteria", "expected_evidence_ids",
                     "demonstrated_concepts", "unresolved_misconceptions"):
            if not isinstance(getattr(state, name), list):
                setattr(state, name, [])
        return state
    except Exception:
        return None


def load_latest_state(course_id: str, session_id: str, *,
                      profile_id: str | None = None) -> LearnerState | None:
    """Load the most recently updated state for a course/session (active unit fallback)."""
    if not course_id or not session_id:
        return None
    profile_key = current_profile_id(profile_id)
    try:
        with study_store.connect() as db:
            _ensure_table(db)
            row = db.execute(
                "SELECT state_json, revision, unit_id FROM learner_states "
                "WHERE profile_key=? AND course_id=? AND session_id=? "
                "ORDER BY updated DESC, revision DESC LIMIT 1",
                (profile_key, str(course_id), str(session_id)),
            ).fetchone()
        if not row:
            return None
        state = LearnerState.from_dict(json.loads(row["state_json"]))
        state.profile_id = profile_key
        state.course_id = str(course_id)
        state.unit_id = str(row["unit_id"])
        state.session_id = str(session_id)
        state.revision = int(row["revision"])
        return state
    except Exception:
        return None


def save_state(state: LearnerState, *, expected_revision: int | None = None) -> LearnerState:
    """Atomic SQLite compare-and-swap save; no lost updates or duplicate revisions."""
    import sqlite3
    profile_key = current_profile_id(state.profile_id)
    state.profile_id = profile_key
    expected = int(state.revision if expected_revision is None else expected_revision)
    with study_store.connect() as db:
        _ensure_table(db)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT revision FROM learner_states "
                "WHERE profile_key=? AND course_id=? AND unit_id=? AND session_id=?",
                (profile_key, state.course_id, state.unit_id, state.session_id),
            ).fetchone()
            current = int(row["revision"]) if row else 0
            if current != expected:
                raise StaleLearnerStateError(
                    f"learner state revision conflict ({current=} != {expected=}) for {state.session_id}"
                )
            next_revision = current + 1
            saved = state.copy()
            saved.revision = next_revision
            payload = json.dumps(saved.to_dict(), ensure_ascii=False)
            updated = study_store.timestamp()
            if row is None:
                try:
                    cursor = db.execute(
                        "INSERT INTO learner_states "
                        "(profile_key, course_id, unit_id, session_id, state_json, revision, updated) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (profile_key, saved.course_id, saved.unit_id, saved.session_id,
                         payload, next_revision, updated),
                    )
                except sqlite3.IntegrityError as exc:
                    raise StaleLearnerStateError(
                        f"learner state revision conflict (concurrent insert) for {state.session_id}"
                    ) from exc
            else:
                cursor = db.execute(
                    "UPDATE learner_states SET state_json=?, revision=?, updated=? "
                    "WHERE profile_key=? AND course_id=? AND unit_id=? AND session_id=? AND revision=?",
                    (payload, next_revision, updated, profile_key, saved.course_id,
                     saved.unit_id, saved.session_id, expected),
                )
            if cursor.rowcount != 1:
                raise StaleLearnerStateError(
                    f"learner state revision conflict (CAS rejected) for {state.session_id}"
                )
        except Exception:
            db.rollback()
            raise
    return saved


def public_state(state: LearnerState) -> dict:
    """Sanitized structured state returned to callers/tests."""
    return {
        "profile_id": state.profile_id, "course_id": state.course_id,
        "unit_id": state.unit_id, "session_id": state.session_id,
        "current_objective_id": state.current_objective_id,
        "teaching_stage": state.teaching_stage,
        "pending_question_id": state.pending_question_id,
        "pending_question": state.pending_question,
        "expected_evidence_ids": list(state.expected_evidence_ids),
        "expected_answer_criteria": list(state.expected_answer_criteria),
        "demonstrated_concepts": list(state.demonstrated_concepts),
        "unresolved_misconceptions": list(state.unresolved_misconceptions),
        "attempt_count": state.attempt_count, "question_attempts": state.question_attempts,
        "hint_level": state.hint_level, "consecutive_correct": state.consecutive_correct,
        "resume_checkpoint": dict(state.resume_checkpoint) if state.resume_checkpoint else None,
        "board_revision": state.board_revision, "revision": state.revision,
        "last_intent": state.last_intent, "last_action": state.last_action,
        "last_outcome": state.last_outcome,
    }


def update_checkpoint(state: LearnerState) -> LearnerState:
    state.resume_checkpoint = {
        "teaching_stage": state.teaching_stage,
        "objective_id": state.current_objective_id,
        "pending_question_id": state.pending_question_id,
        "pending_question": state.pending_question,
        "expected_answer_criteria": list(state.expected_answer_criteria),
        "expected_evidence_ids": list(state.expected_evidence_ids),
        "attempt_count": state.attempt_count,
        "question_attempts": state.question_attempts,
        "hint_level": state.hint_level,
        "board_revision": state.board_revision,
    }
    return state

