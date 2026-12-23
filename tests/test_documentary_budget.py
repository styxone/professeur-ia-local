import json
from types import SimpleNamespace

from app import core, documentary_budget, documentary_integration as bridge, model
from app.documentary import evidence_record


def _approve_all_generate_json(monkeypatch):
    """Simulate a verifier that approves every substantive sentence of the window."""
    def fake(prompt, schema):
        payload = json.loads(prompt[prompt.find("{"):])
        claims = []
        for index, sentence in payload["sentences"]:
            if len([w for w in sentence.split() if any(c.isalpha() for c in w)]) < 4:
                continue
            claims.append({"index": index, "category": "documented_fact",
                           "evidence_ids": [item["id"] for item in payload["evidence"]],
                           "supported": True, "reason": "aligned with the cited evidence"})
        return json.dumps({"claims": claims})
    monkeypatch.setattr(core, "generate_json", fake)


def test_long_evidence_uses_ordered_windows_and_keeps_exceptions(monkeypatch):
    rows = [
        evidence_record("doc", "v1", index, f"Article {index}. " + "A separate definition applies to this device. " * 3
                        + f"Activation requires approval {index} except on personal devices.")
        for index in range(1, 60)
    ]
    request = SimpleNamespace(mode="lesson", language="en", question="Explain the requirements.")
    calls = []

    def answer(prompt):
        content = json.loads(prompt.split("\n", 1)[1])
        budget = model.documentary_context.get()
        assert budget.fits(prompt)
        # The lesson opening is deliberately token-bounded (R8C-NEW-12); every other window
        # keeps a full explanation budget.
        assert budget.output >= 280 or (not calls and budget.output == bridge.OPENING_OUTPUT_TOKENS)
        calls.append(content)
        return " ".join(
            f"Approval gate {item['page']} applies here, except on personal devices. [Page {item['page']}]"
            for item in content["evidence"])

    monkeypatch.setattr(bridge.core, "generate", answer)
    _approve_all_generate_json(monkeypatch)
    dossier = {"evidence": rows[:2], "source_evidence": rows, "revision": "v1", "relations": []}
    history = [{"question": "What applies here?", "answer": "Approval applies.",
                "documentary": {"evidence": "redundant cached data " * 300}}]
    output, claims, status = bridge.teach_with_budget(request, dossier, history)
    assert calls[0]["prior_dialogue"] == [{"question": "What applies here?", "answer": "Approval applies."}]
    assert status["windows"] > 1 and not status["limited"]
    assert status["repairs"] == 0
    assert "Approval gate 1" in output and "Approval gate 59" in output
    assert "Extraits du support" not in output and "Source excerpts" not in output
    assert calls[0]["continues_previous_section"] is False
    assert all(call["continues_previous_section"] for call in calls[1:])
    assert {proof for claim in claims for proof in claim["evidence_ids"]} <= {row["id"] for row in rows}
    assert model.documentary_context.get() is None


def test_length_limit_splits_then_marks_source_fallback(monkeypatch):
    rows = [evidence_record("doc", "r", 1, "La source impose une autorisation. Sans cette autorisation, l'accès est bloqué.")]
    req = SimpleNamespace(mode="lesson", language="fr", question="Explique l'accès.")

    def capped(prompt):
        model.generation_limited.set(True)
        return "Début incomplet"

    monkeypatch.setattr(bridge.core, "generate", capped)
    output, claims, report = bridge.teach_with_budget(req, {"evidence": rows, "revision": "r"}, [])
    assert report["windows"] == 2 and report["limited"]
    assert "Sans cette autorisation" in output and "Début incomplet" not in output
    assert len(claims) == 2


def test_oversized_proofs_are_explicit_and_not_sliced():
    rows = [{"text": "one"}, {"text": "second"}, {"text": "large" * 600}, {"text": "last"}]
    windows, oversized = documentary_budget.batches(rows, lambda xs: sum(len(x["text"]) for x in xs) <= 10)
    assert windows == [rows[:2], rows[-1:]]
    assert oversized == rows[2:3]


def test_synchronous_local_lesson_keeps_opening_evidence(monkeypatch):
    rows = [
        evidence_record("doc", "r", page, f"The heat pump in installation {page} transfers thermal energy between two reservoirs with an insulated circuit {page}.")
        for page in range(1, 9)
    ]
    req = SimpleNamespace(mode="lesson", language="en", question="Explain the heat pump.")
    monkeypatch.setattr(bridge, "_first_window_rows", lambda: 2)
    monkeypatch.setattr(bridge, "_first_window_min_rows", lambda: 4)
    _approve_all_generate_json(monkeypatch)
    budgets = []

    def generate(prompt):
        budgets.append(model.documentary_context.get().output)
        return "The heat pump moves thermal energy between the reservoirs."

    monkeypatch.setattr(core, "generate", generate)
    dossier = {"evidence": rows, "revision": "r", "relations": []}
    bridge.teach_with_budget(req, dossier, [])
    assert budgets[0] > bridge.OPENING_OUTPUT_TOKENS
