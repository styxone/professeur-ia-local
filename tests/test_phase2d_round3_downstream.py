"""Phase 2D Round 3 regressions: AUD-CGPT-02 downstream quality gate."""
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import core, course_preparation, documentary_integration as bridge, learning, media, model
from app import study_store as store
from app.documentary import evidence_record
from app.main import app


def test_prepare_chapter_gate_blocks_dependent_quiz():
    events = []

    def pedagogy():
        events.append("pedagogy")
        return "safe lesson"

    def evaluation():
        events.append("evaluation")
        return {"questions": [{"question": "Q?", "options": ["a", "b"], "answer": 0}]}

    answer, quiz = course_preparation.prepare_chapter(pedagogy, evaluation, gate=lambda: False)
    assert answer == "safe lesson"
    assert quiz is None
    assert events == ["pedagogy"]

    answer, quiz = course_preparation.prepare_chapter(pedagogy, evaluation, gate=lambda: False)
    events.clear()
    answer, quiz = course_preparation.prepare_chapter(pedagogy, evaluation, gate=lambda: True)
    assert answer == "safe lesson" and quiz is not None
    assert events == ["pedagogy", "evaluation"]


def test_invalid_cached_lesson_never_generates_dependent_quiz(monkeypatch):
    doc = core.save_extracted("Course", ["Page one text with useful content."], [])
    key = "b" * 32
    plan = {"turn": {"question": "Explain", "answer": "Partial", "mode": "lesson", "language": "fr",
                     "documentary": {"limited": True,
                                     "context_budget": {"limited": True, "critical_unresolved": 1}}},
            "source_preparation": None, "quiz": None, "documentary_valid": False}
    with store.connect() as db:
        db.execute("INSERT OR REPLACE INTO study_items VALUES (?,?,?,?,?)",
                   (key, doc["id"], "prepared_lesson", json.dumps(plan, ensure_ascii=False), store.timestamp()))

    def forbidden(*args, **kwargs):
        raise AssertionError("dependent quiz generation must be blocked for an invalid lesson")

    monkeypatch.setattr(learning, "_prepare_quiz_item", forbidden)
    q = SimpleNamespace(document_id=doc["id"], language="fr", level="intermediate",
                        chapter=SimpleNamespace(start=1, end=1))
    result = learning._complete_prepared_quiz(q, doc, key, {}, 0)
    assert result["quiz_blocked"] == "documentary_incomplete"
    assert result["documentary_valid"] is False and result["quiz_ready"] is False
    delivered = learning._deliver_prepared_chapter(SimpleNamespace(document_id=doc["id"], session=None), plan)
    assert delivered["documentary_valid"] is False


def test_invalid_documentary_lesson_skips_dependent_illustration(monkeypatch):
    doc = core.save_extracted("Course", ["La GAM fonctionne sans inscription de l’appareil."], [])
    row = evidence_record("doc", "r", 1, "La GAM fonctionne sans inscription de l’appareil.")
    dossier = {"revision": "r", "evidence": [row], "retrieval": "lexical",
               "source_evidence": [row], "relations": [], "chapters": []}
    report = {"limited": True, "grounded_ok": False, "fallback_used": False,
              "critical_total": 1, "critical_unresolved": 1, "critical_covered": 0,
              "critical_omitted": 1, "critical_contradicted": 0, "critical_unverified": 0,
              "condition_extraction_failed": False, "repair_failed": False,
              "language": "ok", "forbidden": True}
    claim = {"id": "k", "revision": "r", "text": "Réponse sûre sur la GAM.",
             "category": "documented_fact", "evidence_ids": [row["id"]],
             "confidence": "aligned", "validation_status": "validated"}
    visual_calls = []
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_INTEGRATION", "1")
    monkeypatch.setattr(bridge, "dossier_for", lambda *args, **kwargs: dossier)
    monkeypatch.setattr(bridge, "passages", lambda dossier_arg: [
        {"page": 1, "text": row["text"], "evidence_id": row["id"], "source_kind": "text"}])
    monkeypatch.setattr(bridge, "teach_with_budget",
                        lambda *args, **kwargs: ("Réponse sûre sur la GAM.", [claim], report))
    monkeypatch.setattr(bridge.documentary_routes.documentary_store, "source_identity",
                        lambda document_id: (None, "r"))
    monkeypatch.setattr(learning, "lesson_visual", lambda *args, **kwargs: visual_calls.append("lesson_visual"))
    monkeypatch.setattr(learning.image_gen, "generate_contextual_image",
                        lambda *args, **kwargs: visual_calls.append("contextual_image"))
    client = TestClient(app, base_url="http://localhost")
    response = client.post("/study/tutor", json={
        "document_id": doc["id"], "question": "Explique la GAM.", "mode": "lesson", "visual": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["documentary"]["limited"] is True
    assert body["documentary"]["speech_allowed"] is False
    assert "visual" not in body
    assert visual_calls == []
