"""Round 8 Group D/E/H: hedged Edge worker lifecycle, provider identity, P0 guard."""
import threading
import time

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import library, media, model, remote_tts, voice_fallback
from app.main import app


def _headers(profile=None, remote=None):
    headers = {}
    if profile:
        headers["X-Study-Profile"] = profile
    if remote is not None:
        headers["X-Study-Remote-Consent"] = remote
    return headers


def _grant(client, profile, providers=("edge",)):
    return client.post("/settings/voice-consent",
                       json={"consent": True, "providers": list(providers)},
                       headers=_headers(profile))


def _fake_local(action, language, text, voice, rate):
    return b"RIFF0000WAVEfmt " + b"\x00" * 40


def test_losing_edge_worker_is_cancelled_and_releases_its_slot(monkeypatch):
    """AUD-R8-01: once the local voice spoke, the Edge worker stops and is cleaned up."""
    started, finished = threading.Event(), threading.Event()

    def slow_edge(text, voice="", rate=1.0, language="fr"):
        started.set()
        deadline = time.monotonic() + 5.0
        try:
            while time.monotonic() < deadline:
                if remote_tts.synthesis_cancelled():
                    raise remote_tts.EdgeCancelled()
                time.sleep(0.02)
            return b"RIFF0000WAVEfmt " + b"\x01" * 40, "Edge · Vivienne", [[0.0, 0.4]]
        finally:
            finished.set()

    monkeypatch.setattr(remote_tts, "edge_read_aloud", slow_edge)
    monkeypatch.setattr(media, "synthesize", _fake_local)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.2]])
    profile = "d" * 32
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile).status_code == 200
        response = client.post("/speech", headers=_headers(profile, "yes"),
                               json={"text": "La GAM protège les données.", "language": "fr", "engine": "edge"})
    assert response.status_code == 200
    assert response.headers["x-speech-engine"] == "local"
    assert response.headers["x-speech-fallback-reason"] == "edge_slow"
    assert started.wait(1.0) and finished.wait(1.0), "the Edge worker must observe the cancellation"
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and library.hedged_edge_workers():
        time.sleep(0.02)
    assert library.hedged_edge_workers() == 0
    state = voice_fallback.state("fr")
    assert state["total_cancels"] == 1
    assert state["total_failures"] == 0
    assert voice_fallback.edge_allowed("fr")[0] is True


def test_concurrent_hedge_workers_are_bounded(monkeypatch):
    """AUD-R8-01: a burst of clips cannot spawn unbounded Edge hedge workers."""
    release = threading.Event()
    calls = []

    def slow_edge(text, voice="", rate=1.0, language="fr"):
        calls.append(language)
        release.wait(3.0)
        raise HTTPException(504, "delayed")

    monkeypatch.setattr(remote_tts, "edge_read_aloud", slow_edge)
    monkeypatch.setattr(media, "synthesize", _fake_local)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.2]])
    monkeypatch.setattr(library, "_EDGE_HEDGE_SLOTS", threading.BoundedSemaphore(1))
    profile = "e" * 32
    try:
        with TestClient(app, base_url="http://localhost") as client:
            assert _grant(client, profile).status_code == 200
            payload = {"text": "La GAM protège les données.", "language": "fr", "engine": "edge"}
            first = client.post("/speech", headers=_headers(profile, "yes"), json=payload)
            second = client.post("/speech", headers=_headers(profile, "yes"), json=payload)
    finally:
        release.set()
    assert first.status_code == 200 and second.status_code == 200
    assert len(calls) == 1
    assert second.headers["x-speech-engine"] == "local"
    assert second.headers["x-speech-fallback-reason"] == "edge_busy"


def test_fallback_labels_name_the_engine_that_really_spoke(monkeypatch):
    """AUD-R8-03: every fallback label names the engine that actually returned audio."""
    def offline(*a, **k):
        raise HTTPException(503, "offline")

    monkeypatch.setattr(remote_tts, "edge_read_aloud", offline)
    monkeypatch.setattr(media, "synthesize", _fake_local)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.2]])
    profile = "f" * 32
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile).status_code == 200
        french = client.post("/speech", headers=_headers(profile, "yes"),
                             json={"text": "La GPM encadre l'appareil.", "language": "fr", "engine": "edge"})
        english = client.post("/speech", headers=_headers(profile, "yes"),
                              json={"text": "MDM manages the whole device.", "language": "en", "engine": "edge"})
    for language, response in (("fr", french), ("en", english)):
        expected = media.local_engine_identity(language, library._local_fallback_voice(language))
        assert response.headers["x-speech-voice"] == expected["label"]
        assert response.headers["x-speech-engine-id"] == expected["engine"]
        assert expected["engine"] in {"piper", "windows_sapi"}
    french_identity = media.local_engine_identity("fr", library._local_fallback_voice("fr"))
    if french_identity["engine"] == "piper":
        assert french_identity["label"] == "Piper Siwis"
    else:
        assert french_identity["label"] == "SAPI Windows FR"


def test_emergency_sapi_is_reported_when_piper_cannot_speak(monkeypatch):
    """Piper failure falls back to Windows SAPI and must be labelled SAPI, never Piper."""
    def offline(*a, **k):
        raise HTTPException(503, "offline")

    def synth(action, language, text, voice, rate):
        if voice:
            raise HTTPException(503, "Piper indisponible")
        return b"RIFF0000WAVEfmt " + b"\x00" * 40

    monkeypatch.setattr(remote_tts, "edge_read_aloud", offline)
    monkeypatch.setattr(media, "synthesize", synth)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.2]])
    monkeypatch.setattr(library, "_local_fallback_voice", lambda language, requested="": "Piper Siwis")
    profile = "9" * 32
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile).status_code == 200
        response = client.post("/speech", headers=_headers(profile, "yes"),
                               json={"text": "La GPM encadre l'appareil.", "language": "fr", "engine": "edge"})
    assert response.status_code == 200
    assert response.headers["x-speech-engine"] == "local"
    assert response.headers["x-speech-engine-id"] == "windows_sapi"
    assert response.headers["x-speech-voice"] == "SAPI Windows FR"


def test_explicit_piper_voice_is_identified_as_piper():
    identity = media.local_engine_identity("fr", "Piper Siwis")
    assert identity["engine"] == "piper" and identity["model"] == "fr_FR-siwis-medium"
    assert identity["label"] == "Piper Siwis"


def test_breakers_are_isolated_per_language(monkeypatch):
    """AUD-R8-02: a slow English Edge attempt must not force French off Edge."""
    monkeypatch.setenv("PROFESSEUR_EDGE_VOICE_COOLDOWN", "30")
    voice_fallback.record_failure("edge:504:timeout", "en")
    assert voice_fallback.edge_allowed("en")[0] is False
    assert voice_fallback.edge_allowed("fr") == (True, "ok")
    assert voice_fallback.state("fr")["total_failures"] == 0
    assert voice_fallback.state("en")["total_failures"] == 1
    assert voice_fallback.state()["total_failures"] == 0  # historical French view
    voice_fallback.record_success("Edge · Emma", "en")
    assert voice_fallback.edge_allowed("en")[0] is True
    snapshot = voice_fallback.all_states()
    assert snapshot["en"]["consecutive_failures"] == 0 and snapshot["fr"]["total_failures"] == 0


def test_p0_immediate_turn_keeps_thinking_disabled(monkeypatch):
    """QWEN-R8-11: the P0 guard wins over an explicit provider enable switch."""
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING", "enabled")
    token = model.immediate_turn.set(True)
    try:
        assert model.deepseek_thinking_decision("Explique la GAM.", purpose="P0") == "disabled"
    finally:
        model.immediate_turn.reset(token)
    assert model.deepseek_thinking_decision("Explique la GAM.", purpose="P0") == "enabled"

