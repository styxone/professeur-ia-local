"""Bounded, validated progressive teaching segments (Round 7).

Raw model tokens are never exposed: only segments that pass deterministic
language/format validation (and an optional verifier callback) and the active
request/revision/cancellation checks become eligible for text/audio delivery.
"""
from __future__ import annotations

import re
import time

from . import agents, language_quality

BOUNDARY = re.compile(r"(?<=[.!?…])\s+|\n+")
MAX_SEGMENT_CHARS = 360


# Owner video 7: the documentary limitation notice was spoken as the first sentence of a
# chapter and drawn as a board card. It stays in the turn text (UI/trace) but is not
# narration.
_INTERNAL_NOTICE = re.compile(
    r"^(?:Certains passages sont présentés sous forme d.extraits ou restent à vérifier|"
    r"Some passages are quoted directly or still require verification)\.?$", re.I)


def split_segments(text: str, max_chars: int = MAX_SEGMENT_CHARS) -> list[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    sentences = [part.strip() for part in BOUNDARY.split(raw) if part and part.strip()
                 and not _INTERNAL_NOTICE.match(part.strip())]
    segments: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                segments.append(current)
                current = ""
            # Owner video 11: a long sentence cut by words left "applications." alone in its
            # own segment and frame. Cut at clause marks first (; : ,), never leave a short tail.
            clauses = [c for c in re.split(r"(?<=[;:,])\s+", sentence) if c]
            pieces, piece = [], ""
            for clause in clauses:
                for word_group in ([clause] if len(clause) <= max_chars else clause.split()):
                    candidate = f"{piece} {word_group}".strip()
                    if piece and len(candidate) > max_chars:
                        pieces.append(piece)
                        piece = word_group
                    else:
                        piece = candidate
            if piece:
                pieces.append(piece)
            if len(pieces) > 1 and len(pieces[-1]) < 80:
                tail = pieces.pop()
                pieces[-1] = f"{pieces[-1]} {tail}"
            segments.extend(pieces)
            continue
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            segments.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        segments.append(current)
    return segments


def validate_segment(segment: str, *, language: str = "fr", validator=None) -> tuple[bool, str, str]:
    cleaned = agents.strip_internal_pedagogy_markers(str(segment or "")).strip()
    if not cleaned or len(cleaned) > 2000:
        return False, "", "empty_or_oversized"
    if any(marker in cleaned for marker in ("[[", "]]", "system:", "assistant:")):
        return False, "", "internal_marker"
    ok, _foreign = language_quality.validate_narration_language(cleaned, language)
    if not ok:
        return False, "", "language_mismatch"
    if validator is not None:
        try:
            verdict = validator(cleaned)
        except Exception:
            return False, "", "validator_error"
        if isinstance(verdict, dict):
            if not verdict.get("ok", verdict.get("valid", False)):
                return False, "", str(verdict.get("reason") or "rejected")
        elif not verdict:
            return False, "", "rejected"
    return True, cleaned, "ok"


def split_validated_segments(text: str, *, language: str = "fr", validator=None,
                             max_chars: int = MAX_SEGMENT_CHARS) -> tuple[list[str], list[dict]]:
    """Return validated segments and one audit record per candidate segment."""
    accepted, audit = [], []
    for index, candidate in enumerate(split_segments(text, max_chars=max_chars)):
        ok, cleaned, reason = validate_segment(candidate, language=language, validator=validator)
        audit.append({"index": index, "chars": len(candidate), "accepted": ok, "reason": reason})
        if ok:
            accepted.append(cleaned)
    return accepted, audit


class ProgressiveDelivery:
    """Bounded validated-segment buffer with cancellation/revision gating."""

    def __init__(self, *, language: str = "fr", request_id: str = "", revision: str = "",
                 is_current=None, cancel_check=None, validator=None,
                 max_chars: int = MAX_SEGMENT_CHARS, on_segment=None, clock=time.perf_counter):
        self.language = language
        self.request_id = request_id
        self.revision = revision
        self.is_current = is_current or (lambda: True)
        self.cancel_check = cancel_check or (lambda: False)
        self.validator = validator
        self.max_chars = max_chars
        self.on_segment = on_segment
        self.clock = clock
        self.started = clock()
        self.first_validated_segment_ms: float | None = None
        self.segments: list[str] = []
        self.audit: list[dict] = []
        self.rejected = 0
        self.stopped = False
        self.stop_reason = ""
        self._pending = ""

    def _is_active(self) -> bool:
        if self.stopped:
            return False
        try:
            if self.cancel_check() or not self.is_current():
                self.stopped = True
                self.stop_reason = "cancelled_or_stale"
                return False
        except Exception:
            self.stopped = True
            self.stop_reason = "cancellation_check_error"
            return False
        return True

    def feed(self, text: str, *, final: bool = False) -> list[str]:
        if not self._is_active():
            return []
        self._pending = (self._pending + " " + str(text or "")).strip() if self._pending else str(text or "")
        emitted: list[str] = []
        chunks: list[str] = []
        if final:
            if self._pending.strip():
                chunks = split_segments(self._pending, max_chars=self.max_chars)
            self._pending = ""
        else:
            matches = list(BOUNDARY.finditer(self._pending))
            if matches:
                last = matches[-1].end()
                chunks = split_segments(self._pending[:last], max_chars=self.max_chars)
                self._pending = self._pending[last:].strip()
        for chunk in chunks:
            if not self._is_active():
                break
            ok, cleaned, reason = validate_segment(chunk, language=self.language, validator=self.validator)
            self.audit.append({"index": len(self.audit), "chars": len(chunk), "accepted": ok, "reason": reason})
            if not ok:
                self.rejected += 1
                continue
            self.segments.append(cleaned)
            if self.first_validated_segment_ms is None:
                self.first_validated_segment_ms = round((self.clock() - self.started) * 1000, 1)
            emitted.append(cleaned)
            if self.on_segment is not None:
                try:
                    self.on_segment(cleaned, len(self.segments) - 1, {"request_id": self.request_id,
                                                                     "revision": self.revision})
                except Exception:
                    pass
        return emitted

    def finish(self) -> list[str]:
        return self.feed("", final=True)

    def metrics(self) -> dict:
        return {
            "request_id": self.request_id, "revision": self.revision,
            "segments_validated": len(self.segments), "segments_rejected": self.rejected,
            "first_validated_segment_ms": self.first_validated_segment_ms,
            "stopped": self.stopped, "stop_reason": self.stop_reason,
            "audit": list(self.audit),
        }
