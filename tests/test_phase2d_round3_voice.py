"""Phase 2D Round 3 regressions: AUD-CGPT-05 external voice privacy matrix."""
import threading

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import credentials, media, remote_tts
from app.main import app


def _headers(profile=None, remote=None):
    headers = {}
    if profile:
        headers["X-Study-Profile"] = profile
    if remote is not None:
        headers["X-Study-Remote-Consent"] = remote
    return headers


def _grant(client, profile, consent=True, providers=None, *, headers=None):
    body = {"consent": consent}
    if providers is not None:
        body["providers"] = providers
    return client.post("/settings/voice-consent", json=body, headers=headers or _headers(profile))


def _mock_voice(monkeypatch, *, local_ok=False):
    calls = {"edge": [], "openai": [], "elevenlabs": [], "local": []}

    def local_synth(*args, **kwargs):
        if local_ok:
            calls["local"].append(True)
            return b"RIFF0000WAVEfmt "
        raise HTTPException(503, "Voix Windows indisponible.")

    def edge_read(text, voice="", rate=1.0, language="fr"):
        calls["edge"].append(text)
        return b"RIFF0000WAVEfmt ", "Vivienne", [[0.0, 0.4]]

    def openai_read(*args, **kwargs):
        calls["openai"].append(args[1] if len(args) > 1 else "")
        return b"RIFF0000WAVEfmt ", "coral"

    def eleven_read(*args, **kwargs):
        calls["elevenlabs"].append(args[1] if len(args) > 1 else "")
        return b"RIFF0000WAVEfmt ", "Rachel"

    monkeypatch.setattr(media, "synthesize", local_synth)
    monkeypatch.setattr(media, "compute_word_timings", lambda *args, **kwargs: [])
    monkeypatch.setattr(remote_tts, "edge_available", lambda: True)
    monkeypatch.setattr(remote_tts, "edge_read_aloud", edge_read)
    monkeypatch.setattr(remote_tts, "openai_read_aloud", openai_read)
    monkeypatch.setattr(remote_tts, "elevenlabs_read_aloud", eleven_read)
    monkeypatch.setattr(credentials, "openai_key", lambda: "fixture")
    monkeypatch.setattr(credentials, "elevenlabs_key", lambda: "fixture")
    return calls


def test_voice_consent_matrix_denied_by_default_and_fallback_requires_trust(monkeypatch):
    calls = _mock_voice(monkeypatch)
    base = {"text": "Contenu pédagogique de test.", "language": "fr", "rate": 1.0,
            "engine": "local", "voice": "Voix locale (locale)"}
    with TestClient(app, base_url="http://localhost") as client:
        local_only = client.post("/speech", json={**base, "local_only": True}, headers=_headers("1" * 32))
        assert local_only.status_code == 503 and not calls["edge"]
        assert _grant(client, "2" * 32, True, ["edge"]).status_code == 200
        local_only_granted = client.post("/speech", json={**base, "local_only": True}, headers=_headers("2" * 32))
        assert local_only_granted.status_code == 503 and not calls["edge"]

        default_denied = client.post("/speech", json=base, headers=_headers("3" * 32))
        assert default_denied.status_code == 403 and not calls["edge"]
        explicit_denial = client.post("/speech", json=base, headers=_headers("3" * 32, remote="no"))
        assert explicit_denial.status_code == 403 and not calls["edge"]

        assert _grant(client, "4" * 32, True, ["edge"]).status_code == 200
        allowed = client.post("/speech", json=base, headers=_headers("4" * 32))
        assert allowed.status_code == 200 and allowed.headers["x-speech-engine"] == "edge"
        assert len(calls["edge"]) == 1
        blocked = client.post("/speech", json=base, headers=_headers("4" * 32, remote="no"))
        assert blocked.status_code == 403 and len(calls["edge"]) == 1

        edge_payload = {"text": "Texte à lire", "language": "fr", "rate": 1.0, "engine": "edge"}
        direct_denied = client.post("/speech", json=edge_payload, headers=_headers("5" * 32))
        assert direct_denied.status_code == 403 and len(calls["edge"]) == 1
        generic_only = client.post("/speech", json=edge_payload,
                                   headers=_headers("5" * 32, remote="yes"))
        assert generic_only.status_code == 403 and len(calls["edge"]) == 1
        assert _grant(client, "5" * 32, True, ["edge"]).status_code == 200
        direct_allowed = client.post("/speech", json=edge_payload, headers=_headers("5" * 32))
        assert direct_allowed.status_code == 200 and direct_allowed.headers["x-speech-engine"] == "edge"
        assert len(calls["edge"]) == 2
        revoked = _grant(client, "5" * 32, False)
        assert revoked.status_code == 200 and revoked.json()["granted"] is False
        after_revoke = client.post("/speech", json=edge_payload, headers=_headers("5" * 32))
        assert after_revoke.status_code == 403 and len(calls["edge"]) == 2

        spoof = client.post("/speech", json={**edge_payload, "consent": True, "remote_consent": True,
                                             "external_voice_consent": {"granted": True}, "local_only": False},
                            headers=_headers("6" * 32, remote="yes"))
        assert spoof.status_code == 403 and len(calls["edge"]) == 2

        for invalid in ({"consent": "yes"}, {"consent": True, "providers": ["unknown"]},
                        {"consent": True, "providers": []}, {}):
            response = client.post("/settings/voice-consent", json=invalid, headers=_headers("7" * 32))
            assert response.status_code == 422, (invalid, response.text)
        status = client.get("/settings/voice-consent", headers=_headers("7" * 32))
        assert status.status_code == 200 and status.json()["granted"] is False
        invalid_denied = client.post("/speech", json=edge_payload, headers=_headers("7" * 32))
        assert invalid_denied.status_code == 403 and len(calls["edge"]) == 2


def test_paid_providers_keep_existing_consent_and_voice_scope(monkeypatch):
    calls = _mock_voice(monkeypatch)
    profile = "8" * 32
    openai_payload = {"text": "Texte à lire", "language": "fr", "rate": 1.0, "engine": "openai", "voice": "coral"}
    eleven_payload = {**openai_payload, "engine": "elevenlabs"}
    with TestClient(app, base_url="http://localhost") as client:
        denied = client.post("/speech", json=openai_payload, headers=_headers(profile, remote="yes"))
        assert denied.status_code == 403 and not calls["openai"]
        assert _grant(client, profile, True, ["openai"]).status_code == 200
        no_generic = client.post("/speech", json=openai_payload, headers=_headers(profile))
        assert no_generic.status_code == 403 and not calls["openai"]
        allowed = client.post("/speech", json=openai_payload, headers=_headers(profile, remote="yes"))
        assert allowed.status_code == 200 and allowed.headers["x-speech-engine"] == "openai"
        assert len(calls["openai"]) == 1
        wrong_scope = client.post("/speech", json=eleven_payload, headers=_headers(profile, remote="yes"))
        assert wrong_scope.status_code == 403 and not calls["elevenlabs"]
        assert _grant(client, profile, True, ["openai", "elevenlabs"]).status_code == 200
        allowed_eleven = client.post("/speech", json=eleven_payload, headers=_headers(profile, remote="yes"))
        assert allowed_eleven.status_code == 200 and allowed_eleven.headers["x-speech-engine"] == "elevenlabs"
        assert len(calls["elevenlabs"]) == 1
        assert _grant(client, profile, False).status_code == 200
        after_revoke = client.post("/speech", json=openai_payload, headers=_headers(profile, remote="yes"))
        assert after_revoke.status_code == 403 and len(calls["openai"]) == 1


def test_voice_consent_profile_isolation_and_restart_persistence(monkeypatch):
    calls = _mock_voice(monkeypatch)
    profile_a, profile_b = "a" * 32, "b" * 32
    payload = {"text": "Texte à lire", "language": "fr", "rate": 1.0, "engine": "edge"}
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/settings/voice-consent", headers=_headers(profile_a)).json()["granted"] is False
        granted = _grant(client, profile_a, True, ["edge"])
        assert granted.status_code == 200 and granted.json()["providers"] == ["edge"]
        assert client.get("/settings/voice-consent", headers=_headers(profile_b)).json()["granted"] is False
        assert client.get("/settings/voice-consent", headers=_headers(profile_a)).json()["granted"] is True
        other_profile = client.post("/speech", json=payload, headers=_headers(profile_b))
        assert other_profile.status_code == 403 and not calls["edge"]
        own_profile = client.post("/speech", json=payload, headers=_headers(profile_a))
        assert own_profile.status_code == 200 and own_profile.headers["x-speech-engine"] == "edge"
        assert len(calls["edge"]) == 1
    with TestClient(app, base_url="http://localhost") as restarted:
        persisted = restarted.post("/speech", json=payload, headers=_headers(profile_a))
        assert persisted.status_code == 200 and len(calls["edge"]) == 2
        settings = restarted.get("/settings", headers=_headers(profile_a)).json()
        assert settings["external_voice_consent"]["granted"] is True


def test_consent_revocation_boundary_for_inflight_request(monkeypatch):
    calls = []
    started, release = threading.Event(), threading.Event()

    def edge_read(text, voice="", rate=1.0, language="fr"):
        calls.append(text)
        started.set()
        release.wait(5)
        return b"RIFF0000WAVEfmt ", "Vivienne", [[0.0, 0.4]]

    monkeypatch.setattr(media, "synthesize",
                        lambda *args, **kwargs: (_ for _ in ()).throw(HTTPException(503, "unavailable")))
    monkeypatch.setattr(media, "compute_word_timings", lambda *args, **kwargs: [])
    monkeypatch.setattr(remote_tts, "edge_available", lambda: True)
    monkeypatch.setattr(remote_tts, "edge_read_aloud", edge_read)
    profile = "c" * 32
    payload = {"text": "Texte à lire", "language": "fr", "rate": 1.0, "engine": "edge"}
    with TestClient(app, base_url="http://localhost") as writer:
        assert _grant(writer, profile, True, ["edge"]).status_code == 200
        result = {}

        def in_flight():
            with TestClient(app, base_url="http://localhost") as worker:
                response = worker.post("/speech", json=payload, headers=_headers(profile))
                result["status"] = response.status_code

        thread = threading.Thread(target=in_flight)
        thread.start()
        assert started.wait(5)
        revoked = _grant(writer, profile, False)
        assert revoked.status_code == 200 and revoked.json()["granted"] is False
        release.set()
        thread.join(5)
        # An already-authorized request may finish; revocation cannot retract transmitted bytes.
        assert result.get("status") == 200 and len(calls) == 1
        next_request = writer.post("/speech", json=payload, headers=_headers(profile))
        assert next_request.status_code == 403 and len(calls) == 1


def test_local_voice_success_needs_no_external_consent(monkeypatch):
    calls = _mock_voice(monkeypatch, local_ok=True)
    payload = {"text": "Bonjour tout le monde.", "language": "fr", "rate": 1.0,
               "engine": "local", "voice": "Voix locale (locale)"}
    with TestClient(app, base_url="http://localhost") as client:
        response = client.post("/speech", json=payload, headers=_headers("d" * 32))
        assert response.status_code == 200 and response.headers["x-speech-engine"] == "local"
    assert calls["local"] and not calls["edge"] and not calls["openai"] and not calls["elevenlabs"]


def test_authorized_provider_failure_stays_controlled(monkeypatch):
    calls = _mock_voice(monkeypatch)
    attempts = []

    def failing_edge(text, voice="", rate=1.0, language="fr"):
        attempts.append(text)
        raise HTTPException(503, "Edge indisponible.")

    monkeypatch.setattr(remote_tts, "edge_read_aloud", failing_edge)
    profile = "e" * 32
    payload = {"text": "Texte à lire", "language": "fr", "rate": 1.0, "engine": "edge"}
    with TestClient(app, base_url="http://localhost") as client:
        assert _grant(client, profile, True, ["edge"]).status_code == 200
        response = client.post("/speech", json=payload, headers=_headers(profile))
        assert response.status_code == 503 and len(attempts) == 1
        assert not calls["edge"] and not calls["openai"] and not calls["elevenlabs"]
        assert _grant(client, profile, False).status_code == 200
        blocked = client.post("/speech", json=payload, headers=_headers(profile))
        assert blocked.status_code == 403 and len(attempts) == 1
