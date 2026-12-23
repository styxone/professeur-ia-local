"""Round 8: DeepSeek think-mode policy and cross-language condition verification."""
import json

from app import condition_verification, model


def test_deepseek_think_modes_disabled_enabled_adaptive(monkeypatch):
    monkeypatch.delenv("PROFESSEUR_DEEPSEEK_THINKING", raising=False)
    assert "thinking" in model._cloud_chat_payload("deepseek", "deepseek-flash", "Court", None)
    assert model.deepseek_thinking_decision("Court") == "disabled"
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING", "0")
    assert "thinking" in model._cloud_chat_payload("deepseek", "deepseek-flash", "Court", None)
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING", "1")
    enabled_payload = model._cloud_chat_payload("deepseek", "deepseek-flash", "Court", None)
    assert "thinking" not in enabled_payload
    assert enabled_payload["max_tokens"] >= 3072
    assert model.deepseek_thinking_decision("Court") == "enabled"
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING", "adaptive")
    assert model.deepseek_thinking_decision("Bonjour") == "disabled"
    assert "thinking" in model._cloud_chat_payload("deepseek", "deepseek-flash", "Bonjour", None)
    assert model.deepseek_thinking_decision("Compare these architectures and prove why.") == "enabled"
    assert "thinking" not in model._cloud_chat_payload(
        "deepseek", "deepseek-flash", "Compare these architectures and prove why.", None)
    monkeypatch.delenv("PROFESSEUR_DEEPSEEK_THINKING", raising=False)
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING_POLICY", "tiered")
    assert model.deepseek_thinking_decision("Compare these architectures and prove why.", purpose="P0") == "disabled"
    assert model.deepseek_thinking_decision("Bonjour", purpose="P1") == "disabled"
    assert model.deepseek_thinking_decision("Compare these architectures and prove why.", purpose="P1") == "enabled"
    assert model.deepseek_thinking_decision("Explain risks " + "x" * 1500, purpose="P2") == "enabled"


def test_condition_cross_language_semantic_verification():
    condition = {
        "condition_id": "cond-cross-1", "id": "e1", "revision": "rev1",
        "text": "Utiliser la biométrie uniquement pour ouvrir l’application gérée.",
        "language": "fr", "critical": True, "critical_kind": "exception",
    }
    claim = {"id": "c1", "text": "Biometrics are used only to open the managed application.",
             "revision": "rev1"}
    calls = []

    def fake_json(prompt, schema):
        calls.append(prompt)
        return json.dumps({"conditions": [{"c": "C1", "s": "covered", "k": ["K1"],
                                           "r": "accurate cross-language paraphrase"}]})

    result = condition_verification.verify_conditions(
        [condition], [claim], "rev1", language="en", allow_model=True,
        cache={}, usage={"model_calls": 0}, generate_json=fake_json)
    assert result and result[0]["status"] == "covered", result
    assert calls and "different source/teaching languages" in calls[0]


def test_same_language_condition_still_rejects_missing_claim():
    condition = {
        "condition_id": "cond-same-1", "id": "e2", "revision": "rev2",
        "text": "Utiliser la biométrie uniquement pour ouvrir l’application gérée.",
        "language": "fr", "critical": True, "critical_kind": "exception",
    }
    claim = {"id": "c2", "text": "Les applications mobiles protègent les données.", "revision": "rev2"}
    result = condition_verification.verify_conditions(
        [condition], [claim], "rev2", language="fr", allow_model=False,
        cache={}, usage={"model_calls": 0}, generate_json=lambda *a: "{}")
    assert result and result[0]["status"] == "omitted", result
