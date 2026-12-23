import pytest
from fastapi.testclient import TestClient

from app import core, model
from app.main import app


@pytest.mark.parametrize("provider,key_name", [("gemini", "GEMINI_API_KEY"), ("mistral", "MISTRAL_API_KEY")])
def test_online_provider_requires_explicit_consent(monkeypatch, provider, key_name):
    monkeypatch.setenv(key_name, "fixture")
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    calls = []

    def call(url, payload, token=None, timeout=120):
        calls.append((url, payload, token))
        if token:
            return {"choices": [{"message": {"content": "A direct reply."}}]}
        return {"response": "A local reply."}

    monkeypatch.setattr(model, "call", call)
    doc = core.save_extracted("Course", ["A course excerpt."], [])
    query = {"document_id": doc["id"], "question": "Explain this.", "conversational": True}
    with TestClient(app, base_url="http://localhost") as c:
        headers = {"X-Study-Provider": provider}
        assert c.post("/study/tutor", json=query, headers=headers).json()["answer"] == "A local reply."
        assert calls[-1][2] is None
        headers["X-Study-Remote-Consent"] = "yes"
        assert c.post("/study/tutor", json=query, headers=headers).json()["answer"] == "A local reply."
        assert calls[-1][2] is None
        assert c.post("/settings/ai-governance", json={"mode":"hybrid","remote_authorized":True,
            "agent_routing":{"pedagogy":provider}}).status_code == 200
        assert c.post("/study/tutor", json=query, headers={"X-Study-Provider":provider}).json()["answer"] == "A local reply."
        assert calls[-1][2] is None
        assert c.post("/study/tutor", json=query, headers=headers).json()["answer"] == "A direct reply."
        assert calls[-1][0] == model.CHAT_PROVIDERS[provider][0]
        assert calls[-1][2] == "fixture"
        response = c.get("/settings")
        assert response.json()["online"][provider] is True
        assert "fixture" not in response.text
        monkeypatch.delenv(key_name)
        assert c.post("/study/tutor", json=query, headers=headers).status_code == 503

def test_gemini_live_audio_requires_consent_and_persists_transcript(monkeypatch):
    import json

    from app import gemini_live

    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    calls = []

    class FakeSocket:
        async def send(self, packet):
            calls.append(json.loads(packet))

        async def recv(self):
            return json.dumps({"serverContent": {
                "inputTranscription": {"text": "Why?"},
                "outputTranscription": {"text": "Because."},
                "modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": "AAAAAA=="}}]},
                "turnComplete": True,
            }})

        async def close(self):
            return None

    async def connect(key, instruction):
        assert key == "fixture"
        assert "A course excerpt." in instruction
        return FakeSocket()

    monkeypatch.setattr(gemini_live, "open_session", connect)
    monkeypatch.setattr(gemini_live, "pcm_audio", lambda data: b"\0\0" * 320)
    doc = core.save_extracted("Course", ["A course excerpt."], [])
    with TestClient(app, base_url="http://localhost") as c:
        files = {"file": ("test.webm", b"mock", "audio/webm")}
        data = {"document_id": doc["id"], "language": "en"}
        assert c.post("/study/tutor/live", data=data, files=files).status_code == 403
        assert calls == []
        response = c.post("/study/tutor/live", data={**data, "consent": "true"}, files=files)
        assert response.status_code == 200
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [message["type"] for message in events] == ["question", "answer", "audio", "complete"]
        assert calls[0] == {"realtimeInput": {"activityStart": {}}}
        assert calls[1]["realtimeInput"]["audio"]["mimeType"] == "audio/pcm;rate=16000"
        assert calls[-1] == {"realtimeInput": {"activityEnd": {}}}
        assert c.get("/study/" + doc["id"]).json()["sessions"][0]["turns"][0]["answer"] == "Because."

def test_gemini_read_aloud_requires_consent_and_returns_wav(monkeypatch):
    import base64
    import io
    import wave

    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    calls = []

    def call(url, payload, token=None, timeout=120, *, google_key=None):
        calls.append(payload)
        assert url.endswith("/v1beta/interactions")
        assert google_key == "fixture" and token is None
        return {"steps": [{"type": "model_output", "content": [
            {"type": "audio", "mime_type": "audio/pcm;rate=24000",
             "data": base64.b64encode(bytes(120)).decode()}
        ]}]}

    monkeypatch.setattr(model, "call", call)
    with TestClient(app, base_url="http://localhost") as c:
        payload = {"text": "Le texte exact à lire.", "engine": "gemini"}
        assert c.post("/speech", json=payload).status_code == 403
        assert not calls
        generic_only = c.post("/speech", json=payload, headers={"X-Study-Remote-Consent": "yes"})
        assert generic_only.status_code == 403 and not calls
        granted = c.post("/settings/voice-consent", json={"consent": True, "providers": ["gemini"]})
        assert granted.status_code == 200 and granted.json()["granted"] is True
        response = c.post("/speech", json=payload, headers={"X-Study-Remote-Consent": "yes"})
        assert response.status_code == 200
        assert calls[0]["input"][0]["content"][0]["text"] == payload["text"]
        assert calls[0]["store"] is False
        with wave.open(io.BytesIO(response.content)) as result:
            assert result.getframerate() == 24000
            assert result.getnframes() == 60
