import json

from app import documentary as doclib
from app import documentary_integration as bridge


def test_reference_validation_rejects_scope_numbers_and_bad_references():
    row = doclib.evidence_record(
        "course", "current", 2,
        "Les stratégies GAM fonctionnent même sur les appareils qui ne sont pas inscrits."
    )
    claim = {"text": "La GAM exige toujours une inscription.", "revision": "current",
             "evidence_ids": [row["id"]]}
    assert bridge.validate_reference(claim, [row], "current") == (False, "enrollment_scope_contradiction")
    assert bridge.validate_reference({**claim, "text": "La GAM prend 20 Go."}, [row], "current")[1] == "unsubstantiated_number_or_unit"
    assert bridge.validate_reference({**claim, "revision": "old"}, [row], "current")[1] == "stale_evidence"
    assert bridge.validate_reference({**claim, "evidence_ids": ["missing"]}, [row], "current")[1] == "invalid_evidence"


def test_reversed_connector_is_removed():
    relation = {"from": "La chaleur", "verb": "provoque", "to": "L'évaporation",
                "direction": "from_to", "evidence_ids": ["e"], "claim_id": "c"}
    reverse = {**relation, "from": relation["to"], "to": relation["from"]}
    assert not bridge.validate_relation(reverse, relation)
    turn = {"documentary": {"evidence": [{"id": "e", "text": "La chaleur provoque l'évaporation."}],
                            "source_relations": [relation]},
            "composition": {"elements": [{"id": "a", "label": relation["from"]},
                                         {"id": "b", "label": relation["to"]}],
                            "connectors": [{"from_id": "b", "to_id": "a", "label": "provoque"},
                                           {"from_id": "a", "to_id": "b", "label": "provoque"}]}}
    bridge.trace_visual(turn)
    assert [edge["from_id"] for edge in turn["composition"]["connectors"]] == ["a"]
    assert turn["composition"]["connectors"][0]["evidence_ids"] == ["e"]


def test_verbatim_lesson_fallback_keeps_both_management_concepts(monkeypatch):
    text = ("La gestion des appareils mobiles applique des stratégies aux appareils. "
            "La gestion des applications mobiles fonctionne même sur les appareils qui ne sont pas inscrits. "
            "Elle protège les données professionnelles dans les applications.")
    row = doclib.evidence_record("course", "current", 1, text)
    monkeypatch.setattr(bridge.core, "generate_json", lambda *args: json.dumps({"claims": []}))
    dossier = {"revision": "current", "evidence": [row], "relations": [], "retrieval": "lexical"}
    answer, claims = bridge.ground_answer("Réponse non étayée.", dossier, "fr", "Explique la gestion.", lesson=True)
    assert "appareils mobiles" in answer and "ne sont pas inscrits" in answer
    # Bounded degraded mode: at most two labelled quotes, never an entire verbatim lesson.
    assert len(claims) == 2
    assert all(claim["confidence"] == "verbatim_fallback" for claim in claims)
    trace = {}
    bridge.attach_trace(trace, dossier, claims)
    assert len(trace["lesson_segments"]) == 2
    assert all(segment["evidence_ids"] == [row["id"]] for segment in trace["lesson_segments"])
