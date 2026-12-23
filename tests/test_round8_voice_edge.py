"""Round 8: local-only voice isolation, English fallback and repeated-failure stability."""
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import media, remote_tts, voice_fallback
from app.main import app


def _headers(profile=None, remote=None):
    headers = {}
    if profile:
        headers["X-Study-Profile"] = profile
    if remote is not None:
        headers["X-Study-Remote-Consent"] = remote
    return headers


def _grant(client, profile, consent=True, providers=None):
    return client.post("/settings/voice-consent",
                       json={"consent": consent, "providers": providers or ["edge"]},
                       headers=_headers(profile))


def test_local_only_never_contacts_edge_and_english_fallback_works(monkeypatch):
    calls = []

    def edge_should_not_run(*a, **k):
        calls.append("edge")
        raise AssertionError("local-only must not contact Edge")

    def local_synth(*args, **kwargs):
        return b"RIFF0000WAVEfmt " + b"\x00" * 40

    monkeypatch.setattr(remote_tts, "edge_read_aloud", edge_should_not_run)
    monkeypatch.setattr(media, "synthesize", local_synth)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.3]])
    client = TestClient(app, base_url="http://localhost")
    blocked = client.post("/speech", json={"text": "Bonjour.", "language": "fr",
                                           "engine": "edge", "local_only": True})
    assert blocked.status_code in {403, 503} and not calls
    profile = "b" * 32
    assert _grant(client, profile, True, ["edge"]).status_code == 200

    def failing_edge(*a, **k):
        calls.append("edge")
        raise HTTPException(502, "Edge unreachable")

    monkeypatch.setattr(remote_tts, "edge_read_aloud", failing_edge)
    response = client.post("/speech", json={"text": "The managed app protects data.",
                                            "language": "en", "engine": "edge"},
                           headers=_headers(profile, "yes"))
    assert response.status_code == 200
    assert response.headers["x-speech-engine"] == "local"
    assert response.headers["x-speech-fallback"] == "1"


def test_repeated_viviane_failures_remain_stable_and_do_not_oscillate(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_EDGE_VOICE_COOLDOWN", "40")
    attempts = []

    def failing_edge(*a, **k):
        attempts.append(1)
        raise HTTPException(503, "offline")

    monkeypatch.setattr(remote_tts, "edge_read_aloud", failing_edge)
    monkeypatch.setattr(media, "synthesize", lambda *a, **k: b"RIFF0000WAVEfmt " + b"\x00" * 20)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.2]])
    profile = "c" * 32
    payload = {"text": "Test de stabilité.", "language": "fr", "engine": "edge"}
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile, True, ["edge"]).status_code == 200
        for _ in range(4):
            response = client.post("/speech", json=payload, headers=_headers(profile, "yes"))
            assert response.status_code == 200
            assert response.headers["x-speech-engine"] == "local"
            assert response.headers["x-speech-fallback"] == "1"
    assert len(attempts) == 1
    state = voice_fallback.state()
    assert state["total_failures"] == 1 and state["total_fallbacks"] == 4
