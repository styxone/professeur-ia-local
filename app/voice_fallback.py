"""Automatic online Edge Viviane -> offline Piper/local voice fallback with recovery.

The circuit breaker is independent from the teaching model provider and never
initiates an outbound voice request: callers must obtain explicit voice consent
before calling it. During cooldown, requests go straight to the local engine
without contacting Edge; after cooldown, one probe attempt is allowed. A
successful probe restores Edge at the next sentence/segment boundary (each
speech request is such a boundary), preventing rapid provider oscillation.
"""
from __future__ import annotations

import os
import threading
import time

_lock = threading.Lock()


def _new_state() -> dict:
    return {
        "consecutive_failures": 0,
        "cooldown_until": 0.0,
        "last_failure": "",
        "last_failure_at": 0.0,
        "last_success_at": 0.0,
        "recovery_successes": 0,
        "total_failures": 0,
        "total_fallbacks": 0,
        "total_cancels": 0,
        "last_voice": "",
        "last_fallback_reason": "",
    }


# Round 8 AUD-R8-02: one circuit per language. A slow English Edge handshake used
# to open the single global breaker and force French clips to the local voice too.
# The French state keeps the historical `_state` object (existing tooling and tests
# read it directly); English has its own independent breaker.
_state = _new_state()
_language_states: dict = {}


def _state_for(language: str = "") -> dict:
    code = str(language or "").strip().lower()[:2]
    if code in ("", "fr"):
        return _state
    return _language_states.setdefault(code, _new_state())


PREFERRED_ONLINE_VOICE = {"fr": "fr-FR-VivienneMultilingualNeural", "en": "en-US-EmmaMultilingualNeural"}


def _cooldown_s() -> float:
    try:
        return max(0.0, float(os.getenv("PROFESSEUR_EDGE_VOICE_COOLDOWN", "8")))
    except ValueError:
        return 30.0


def _hysteresis() -> int:
    try:
        return max(1, int(os.getenv("PROFESSEUR_EDGE_VOICE_HYSTERESIS", "1")))
    except ValueError:
        return 1


def edge_allowed(language: str = "") -> tuple[bool, str]:
    """True when an Edge attempt is allowed; False during failure cooldown."""
    now = time.monotonic()
    with _lock:
        if _state_for(language)["cooldown_until"] > now:
            return False, "edge_cooldown"
        return True, "ok"


def recent_success(language: str = "", window_s: float = 600.0) -> bool:
    """True when Edge answered for this language within the last window_s seconds."""
    with _lock:
        last = _state_for(language).get("last_success_at") or 0.0
    return bool(last) and time.time() - last <= window_s


def record_success(voice_id: str = "", language: str = "") -> None:
    with _lock:
        current = _state_for(language)
        current["consecutive_failures"] = 0
        current["cooldown_until"] = 0.0
        current["recovery_successes"] += 1
        current["last_success_at"] = time.time()
        current["last_voice"] = voice_id


def record_failure(reason: str = "", language: str = "") -> None:
    cooldown = _cooldown_s()
    now = time.monotonic()
    with _lock:
        current = _state_for(language)
        current["consecutive_failures"] += 1
        current["total_failures"] += 1
        current["last_failure"] = str(reason or "edge_error")[:160]
        current["last_failure_at"] = time.time()
        current["cooldown_until"] = now + cooldown
        current["recovery_successes"] = 0


def record_cancel(language: str = "") -> None:
    """A superseded Edge attempt was cancelled on purpose: never a provider failure."""
    with _lock:
        _state_for(language)["total_cancels"] += 1


def record_fallback(reason: str = "", language: str = "") -> None:
    with _lock:
        current = _state_for(language)
        current["total_fallbacks"] += 1
        current["last_fallback_reason"] = str(reason or "edge_error")[:160]


def should_retry_now() -> bool:
    return edge_allowed()[0]


def reset() -> None:
    with _lock:
        _state.update(_new_state())
        _language_states.clear()


def state(language: str = "") -> dict:
    now = time.monotonic()
    with _lock:
        copy = dict(_state_for(language))
    copy["cooldown_remaining_s"] = round(max(0.0, copy["cooldown_until"] - now), 3)
    copy["preferred_online_voice"] = PREFERRED_ONLINE_VOICE
    return copy


def all_states() -> dict:
    """Per-language breaker snapshot (fr, en, ...) for telemetry and audit."""
    now = time.monotonic()
    with _lock:
        codes = {"fr": _state, **{code: row for code, row in _language_states.items()}}
        payload = {code: dict(row) for code, row in codes.items()}
    for row in payload.values():
        row["cooldown_remaining_s"] = round(max(0.0, row["cooldown_until"] - now), 3)
    payload["preferred_online_voice"] = PREFERRED_ONLINE_VOICE
    return payload
