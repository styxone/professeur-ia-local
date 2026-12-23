"""Round 8 Loop 1: the first validated sentence must stream before the answer ends."""
import json
import threading

from fastapi.testclient import TestClient

from app import core, model
from app.main import app

client = TestClient(app, base_url="http://localhost")


def _upload():
    response = client.post("/upload", files={"file": (
        "cours.md", "La GAM protège les données professionnelles. Elle sépare le travail du personnel."
        .encode("utf-8"), "text/markdown")})
    assert response.status_code == 200
    return response.json()["id"]


def test_first_sentence_streams_while_the_answer_is_still_generating(monkeypatch):
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    release = threading.Event()

    def slow_stream(prompt):
        yield "La GAM protège les données professionnelles. "
        release.wait(timeout=10)
        yield "Elle sépare les données de travail des données personnelles."

    monkeypatch.setattr(core, "stream_generate", lambda prompt: slow_stream(prompt))
    doc = _upload()
    seen = []
    first_sentence_before_release = False
    with client.stream("POST", "/study/tutor", json={
            "document_id": doc, "question": "Que protège la GAM ?",
            "conversational": True, "stream": True, "mode": "question",
            "language": "fr", "request_id": "r8-live-sentence"}) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if not line.strip():
                continue
            event = json.loads(line)
            seen.append(event)
            if event.get("type") == "sentence" and not release.is_set():
                # The sentence is delivered while the provider stream is still open.
                first_sentence_before_release = True
                release.set()
            if event.get("type") == "complete":
                break
    assert first_sentence_before_release
    assert release.is_set()
    sentences = [event for event in seen if event.get("type") == "sentence"]
    assert sentences and sentences[0].get("early") is True
    assert "protège" in sentences[0]["value"]
    assert seen[-1]["type"] == "complete"
    assert seen[-1]["turn"]["answer"].strip()
    texts = [event["value"] for event in sentences]
    assert len(texts) == len(set(texts)), texts  # no sentence is spoken twice
