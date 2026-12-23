"""Round 8: progressive main-tutor/chapter endpoints emit validated segments early."""
import json

from fastapi.testclient import TestClient

from app import core, documentary_integration as bridge
from app.main import app


def _approved_json(prompt, schema):
    try:
        start = prompt.find('{"')
        payload = json.loads(prompt[start:]) if start >= 0 else {}
    except ValueError:
        payload = {}
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if "conditions" in props:
        return json.dumps({"conditions": [{"c": c.get("id"), "s": "covered", "k": ["K1"], "r": "fixture"}
                                          for c in payload.get("conditions", []) or []]})
    if "claims" in props or "sentences" in payload:
        claims = []
        for index, sentence in payload.get("sentences", []) or []:
            if len([w for w in sentence.split() if any(ch.isalpha() for ch in w)]) < 4:
                continue
            claims.append({"index": index, "category": "documented_fact",
                           "evidence_ids": [item["id"] for item in payload.get("evidence", [])[:2]],
                           "supported": True, "reason": "fixture"})
        return json.dumps({"claims": claims})
    return json.dumps({"items": []})


def test_progressive_chapter_and_main_tutor_emit_validated_segments(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_V1", "1")
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_INTEGRATION", "1")
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "0")
    monkeypatch.setattr(core, "generate", lambda prompt: (
        "La GAM protège les données professionnelles sans inscription de l’appareil. "
        "Elle sépare les données de travail des données personnelles. [Page 1]"))
    monkeypatch.setattr(core, "generate_json", _approved_json)
    bridge.clear_documentary_caches()
    client = TestClient(app, base_url="http://localhost")
    upload = client.post("/upload", files={
        "file": ("progress.md", b"La GAM protege les donnees professionnelles sans inscription de l'appareil. "
                                b"Elle separe les donnees de travail des donnees personnelles.", "text/markdown")})
    assert upload.status_code == 200
    doc_id = upload.json()["id"]
    payload = {"document_id": doc_id, "question": "Explique la GAM.", "mode": "lesson",
               "language": "fr", "level": "intermediate", "source_mode": "source",
               "chapter": {"start": 1, "end": 1}, "request_id": "r8-progressive-chapter"}
    chapter = client.post("/study/tutor/stream-chapter", json=payload)
    assert chapter.status_code == 200, chapter.text
    events = [json.loads(line) for line in chapter.text.splitlines() if line.strip()]
    seq = [e for e in events if e.get("type") == "sequence"]
    complete = [e for e in events if e.get("type") == "complete"]
    assert seq and complete, events
    assert seq[0]["index"] == 0 and seq[0]["validated"] is True and seq[0]["text"].strip()
    assert complete[0]["turn"]["answer"].strip()
    assert seq[0]["first_validated_segment_ms"] is not None

    lesson = client.post("/study/tutor/stream-lesson",
                         json={**payload, "request_id": "r8-progressive-lesson"})
    assert lesson.status_code == 200, lesson.text
    lesson_events = [json.loads(line) for line in lesson.text.splitlines() if line.strip()]
    segments = [e for e in lesson_events if e.get("type") == "segment"]
    lesson_complete = [e for e in lesson_events if e.get("type") == "complete"]
    assert segments and lesson_complete, lesson_events
    assert segments[0]["validated"] is True and segments[0]["text"].strip()
    bridge.clear_documentary_caches()


def test_progressive_worker_preserves_remote_consent_and_provider(monkeypatch):
    """Regression: the worker thread must inherit request consent/provider context."""
    from app import learning, model as model_mod

    seen = {}

    def fake_tutor(q):
        seen["consent"] = model_mod.remote_consent.get()
        seen["provider"] = model_mod.remote_provider.get()
        return {"answer": "", "language": q.language, "provider": "deepseek"}

    monkeypatch.setattr(learning, "tutor", fake_tutor)
    client = TestClient(app, base_url="http://localhost")
    response = client.post("/study/tutor/stream-lesson", headers={
        "X-Study-Remote-Consent": "yes", "X-Study-Provider": "deepseek"},
        json={"document_id": "00000000000000000000000000000000", "question": "Test",
              "mode": "lesson", "language": "fr", "level": "intermediate",
              "chapter": {"start": 1, "end": 1}, "request_id": "r8-context-test"})
    # tutor() is stubbed before document lookup, so the endpoint reaches complete.
    assert response.status_code == 200, response.text
    assert seen == {"consent": True, "provider": "deepseek"}
