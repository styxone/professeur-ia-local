"""Round 8: an explicitly authorized online provider may prepare the first chapter.

Regression for the provider-routing defect: `prepare_only` used to reject any
request carrying a per-request online consent with HTTP 422, so the first
chapter of a guided course could only ever be prepared locally.
"""
import json

from fastapi.testclient import TestClient

from app import core, model
from app.main import app


def _generic_json(prompt, schema):
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if "items" in properties:
        return json.dumps({"items": []})
    return json.dumps({})


def test_remote_consent_allows_prepare_only(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_V1", "0")
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_INTEGRATION", "0")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    calls = []

    def fake_call(url, payload, token=None, timeout=120):
        calls.append((url, token))
        if token:
            return {"choices": [{"message": {"content": "La GAM protège les données professionnelles."}}]}
        return {"response": "La GAM protège les données professionnelles."}

    monkeypatch.setattr(model, "call", fake_call)
    monkeypatch.setattr(core, "generate", lambda prompt: "La GAM protège les données professionnelles.")
    monkeypatch.setattr(core, "generate_json", _generic_json)
    doc = core.save_extracted("Cours", ["La GAM protège les données professionnelles."], [])
    request = {"document_id": doc["id"], "language": "fr", "level": "beginner", "mode": "lesson",
               "source_mode": "source", "chapter": {"start": 1, "end": 1},
               "prepared_source_id": "0" * 31 + "1", "question": "Explique uniquement ce chapitre.",
               "prepare_only": True, "prepare_quiz": False}
    with TestClient(app, base_url="http://localhost") as client:
        assert client.post("/settings/ai-governance", json={
            "mode": "hybrid", "remote_authorized": True,
            "agent_routing": {"pedagogy": "deepseek", "quality": "deepseek"}}).status_code == 200
        headers = {"X-Study-Remote-Consent": "yes", "X-Study-Provider": "deepseek"}
        prepared = client.post("/study/tutor", json=request, headers=headers)
        assert prepared.status_code != 422, prepared.text
        assert prepared.status_code == 200, prepared.text
        assert prepared.json()["prepared_lesson_id"]
