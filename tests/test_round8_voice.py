"""Round 8: automatic Viviane -> local Piper fallback, cooldown and recovery."""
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


def test_viviane_failure_auto_piper_fallback_cooldown_and_recovery(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_EDGE_VOICE_COOLDOWN", "60")
    monkeypatch.setenv("PROFESSEUR_EDGE_VOICE_HYSTERESIS", "1")
    calls = {"edge": [], "local": []}

    def failing_edge(text, voice="", rate=1.0, language="fr"):
        calls["edge"].append((voice, language))
        raise HTTPException(503, "Vivienne indisponible.")

    def local_synth(action, language, text, voice, rate):
        calls["local"].append((language, text, voice))
        return b"RIFF0000WAVEfmt " + b"\x00" * 40

    monkeypatch.setattr(remote_tts, "edge_available", lambda: True)
    monkeypatch.setattr(remote_tts, "edge_read_aloud", failing_edge)
    monkeypatch.setattr(media, "synthesize", local_synth)
    monkeypatch.setattr(media, "compute_word_timings", lambda *a, **k: [[0.0, 0.4]])
    profile = "a" * 32
    payload = {"text": "Bonjour, les données sont protégées.", "language": "fr",
               "voice": "fr-FR-VivienneMultilingualNeural", "engine": "edge"}
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile, True, ["edge"]).status_code == 200
        first = client.post("/speech", json=payload, headers=_headers(profile, "yes"))
        assert first.status_code == 200
        assert first.headers["x-speech-engine"] == "local"
        assert first.headers["x-speech-fallback"] == "1"
        assert first.headers["x-speech-requested-engine"] == "edge"
        assert len(calls["edge"]) == 1 and len(calls["local"]) == 1
        second = client.post("/speech", json=payload, headers=_headers(profile, "yes"))
        assert second.status_code == 200 and second.headers["x-speech-engine"] == "local"
        assert second.headers["x-speech-fallback-reason"] == "edge_cooldown"
        assert len(calls["edge"]) == 1
        monkeypatch.setenv("PROFESSEUR_EDGE_VOICE_COOLDOWN", "0")

        def working_edge(text, voice="", rate=1.0, language="fr"):
            calls["edge"].append((voice, language))
            return b"RIFF0000WAVEfmt ", "Edge · Vivienne", [[0.0, 0.4]]

        monkeypatch.setattr(remote_tts, "edge_read_aloud", working_edge)
        voice_fallback._state["cooldown_until"] = 0.0
        recovered = client.post("/speech", json=payload, headers=_headers(profile, "yes"))
        assert recovered.status_code == 200 and recovered.headers["x-speech-engine"] == "edge"
        assert recovered.headers["x-speech-fallback"] == "0"
        assert voice_fallback.state()["consecutive_failures"] == 0
