"""Phase 2D Round 3 regressions: AUD-CGPT-01 condition granularity and AUD-CGPT-02 fail-closed."""
import json
from types import SimpleNamespace

import pytest

from app import core, documentary_budget, documentary_integration as bridge, documentary_conditions as C
from app.documentary import evidence_record

COND_SCOPE = "La GAM fonctionne sans inscription de l’appareil."
COND_EXCEPTION = "L’accès est autorisé sauf sur les appareils personnels."
COND_THRESHOLD = "La période de grâce est de 30 jours."
PARAPHRASE_SCOPE = "La GAM fonctionne même lorsque l’appareil n’est pas inscrit."
PARAPHRASE_EXCEPTION = "L’accès demeure autorisé, sauf sur les appareils personnels."
PARAPHRASE_THRESHOLD = "La période de grâce demeure fixée à 30 jours."
GENERIC = "La gestion des applications mobiles protège les données professionnelles."
ON_TOPIC_GENERIC = "Ces règles encadrent l’accès des appareils gérés."


def _request(mode="lesson", language="fr", question="Explique la notion."):
    return SimpleNamespace(mode=mode, language=language, question=question,
                           level="intermediate", chapter=None)


def _dossier(rows, revision="r"):
    return {"evidence": rows, "source_evidence": rows, "revision": revision, "relations": []}


def _approve(monkeypatch, ids_for=None):
    def fake(prompt, schema):
        payload = json.loads(prompt[prompt.find("{"):])
        if "conditions" in payload and "sentences" not in payload:
            return json.dumps({"conditions": []})
        claims = []
        for index, sentence in payload["sentences"]:
            refs = ids_for(payload) if ids_for else [item["id"] for item in payload["evidence"]]
            claims.append({"index": index, "category": "documented_fact", "evidence_ids": refs,
                           "supported": True, "reason": "aligned"})
        return json.dumps({"claims": claims})
    monkeypatch.setattr(core, "generate_json", fake)


def _teach(monkeypatch, rows, answer, *, language="fr", ids_for=None):
    monkeypatch.setattr(bridge.core, "generate", answer if callable(answer) else (lambda prompt: answer))
    _approve(monkeypatch, ids_for=ids_for)
    return bridge.teach_with_budget(_request(language=language), _dossier(rows), [])


def test_condition_identifiers_are_stable_traceable_and_preserve_supporting_refs():
    source = f"{COND_SCOPE} {COND_EXCEPTION} {COND_THRESHOLD}"
    row = evidence_record("doc", "r", 1, source)
    rows = list(documentary_budget.units([row]))
    conditions = [condition for unit in rows for condition in unit["conditions"]]
    assert len(rows) == 3 and len(conditions) == 3
    assert len({condition["condition_id"] for condition in conditions}) == 3
    assert all(condition["id"] == row["id"] and condition["parent_evidence_id"] == row["id"]
               and condition["revision"] == "r" and condition["condition_id"].startswith("cond_")
               for condition in conditions)
    assert [condition["critical_kind"] for condition in conditions] == ["scope_negation", "exception", "threshold"]
    assert all(condition["source_text"] and condition["locator"]["page"] == 1 for condition in conditions)
    reversed_rows = list(documentary_budget.units([evidence_record("doc", "r", 1, source)]))
    assert {condition["condition_id"] for unit in reversed_rows for condition in unit["conditions"]} == {
        condition["condition_id"] for condition in conditions}
    assert documentary_budget.make_condition_id("doc", "r", "La   GAM\nfonctionne") == \
        documentary_budget.make_condition_id("doc", "r", "La GAM fonctionne")
    duplicate_a = evidence_record("doc", "r", 1, COND_THRESHOLD)
    duplicate_b = evidence_record("doc", "r", 2, COND_THRESHOLD)
    merged = list(documentary_budget.units([duplicate_a, duplicate_b]))
    assert len(merged) == 1
    assert merged[0]["supporting_evidence_ids"] == [duplicate_a["id"], duplicate_b["id"]]
    assert merged[0]["conditions"][0]["supporting_evidence_ids"] == [duplicate_a["id"], duplicate_b["id"]]


def test_multiple_conditions_in_one_sentence_are_atomic():
    row = evidence_record("doc", "r", 1,
                          "La GAM fonctionne sans inscription; l’accès reste autorisé sauf sur les appareils "
                          "personnels; la période de grâce est de 30 jours.")
    rows = list(documentary_budget.units([row]))
    assert len(rows) == 1
    conditions = rows[0]["conditions"]
    assert len(conditions) == 3
    assert len({condition["condition_id"] for condition in conditions}) == 3
    assert all(condition["parent_evidence_id"] == row["id"] for condition in conditions)
    assert {"scope_negation", "exception", "threshold"} <= {condition["critical_kind"] for condition in conditions}
    assert any("inscription" in condition["text"] for condition in conditions)
    assert any("sauf" in condition["text"] for condition in conditions)
    assert any("30 jours" in condition["text"] for condition in conditions)


@pytest.mark.parametrize("taught,expected_ratio", [(0, 0.0), (1, 0.3333), (2, 0.6667), (3, 1.0)])
def test_three_condition_granularity_matrix(monkeypatch, taught, expected_ratio):
    source = f"{COND_SCOPE} {COND_EXCEPTION} {COND_THRESHOLD}"
    row = evidence_record("doc", "r", 1, source, method="ocr_page")
    paraphrases = [PARAPHRASE_SCOPE, PARAPHRASE_EXCEPTION, PARAPHRASE_THRESHOLD]
    answer = " ".join(paraphrases[:taught]) if taught else GENERIC
    output, claims, report = _teach(monkeypatch, [row], answer)
    assert report["critical_total"] == 3
    assert report["critical_covered"] == taught
    assert report["critical_omitted"] == 3 - taught
    assert len(report["critical_omitted_ids"]) == 3 - taught
    assert report["critical_coverage_ratio"] == expected_ratio
    assert report["condition_verification_model_calls"] == 0
    assert report["limited"] is (taught < 3)
    assert report["grounded_ok"] is (taught == 3)
    if taught < 3:
        assert report["critical_unresolved"] == 3 - taught
        assert "unresolved_critical_conditions" in report["fallback_reason"]
        assert "critical_omission" in report["fallback_reason"]
    else:
        assert report["critical_unresolved"] == 0 and report["fallback_reason"] == ""


def test_reordered_conditions_keep_granularity_and_counts(monkeypatch):
    source = f"{COND_SCOPE} {COND_EXCEPTION} {COND_THRESHOLD}"
    original_ids = {condition["condition_id"]
                    for row in documentary_budget.units([evidence_record("doc", "r", 1, source)])
                    for condition in row["conditions"]}
    reordered_ids = {condition["condition_id"]
                     for row in documentary_budget.units([evidence_record("doc", "r", 1,
                         f"{COND_THRESHOLD} {COND_SCOPE} {COND_EXCEPTION}")])
                     for condition in row["conditions"]}
    assert len(original_ids) == len(reordered_ids) == 3
    row = evidence_record("doc", "r", 1, f"{COND_THRESHOLD} {COND_SCOPE} {COND_EXCEPTION}", method="ocr_page")
    _, _, report = _teach(monkeypatch, [row], PARAPHRASE_SCOPE)
    assert report["critical_total"] == 3 and report["critical_covered"] == 1
    assert report["critical_omitted"] == 2 and report["limited"] is True
    covered = [result for result in report["condition_results"] if result["status"] == "covered"]
    assert len(covered) == 1
    conditions = documentary_budget.conditions_from_rows(list(documentary_budget.units([row])))
    assert "inscription" in next(condition["text"] for condition in conditions
                                if condition["condition_id"] == covered[0]["condition_id"])


def test_multiple_conditions_in_one_sentence_end_to_end(monkeypatch):
    row = evidence_record("doc", "r", 1,
                          "La GAM fonctionne sans inscription; l’accès reste autorisé sauf sur les appareils "
                          "personnels; la période de grâce est de 30 jours.", method="ocr_page")
    _, _, report = _teach(monkeypatch, [row], PARAPHRASE_SCOPE)
    assert report["critical_total"] == 3
    assert report["critical_covered"] == 1 and report["critical_taught"] == 1
    assert report["critical_omitted"] == 2 and report["limited"] is True
    assert report["critical_unresolved"] == 2


def _single_condition(text, page=1, method="legacy_text"):
    row = evidence_record("doc", "r", page, text, method=method)
    return row, documentary_budget.conditions_from_rows(list(documentary_budget.units([row])))[0]


def _claim(identifier, text):
    return {"id": identifier, "text": text, "revision": "r"}


def test_verify_conditions_detects_threshold_negation_exception_and_scope_errors():
    _, scope_condition = _single_condition(COND_SCOPE)
    _, exception_condition = _single_condition(COND_EXCEPTION, page=2)
    _, threshold_condition = _single_condition(COND_THRESHOLD, page=3)
    _, english_scope = _single_condition("Devices must be enrolled before access.", page=4)

    def classify(condition, claim):
        return bridge.verify_conditions([condition], [_claim("k", claim)], "r", allow_model=False)[0]

    covered_scope = classify(scope_condition, PARAPHRASE_SCOPE)
    assert covered_scope["status"] == C.COVERED and covered_scope["supporting_claim_ids"] == ["k"]
    reversed_scope = classify(scope_condition, "La GAM exige un appareil inscrit.")
    assert reversed_scope["status"] == C.CONTRADICTED and reversed_scope["supporting_claim_ids"] == ["k"]
    assert reversed_scope["reason"] == "negation_scope_reversed"
    assert classify(scope_condition, "La GAM protège les données.")["status"] == C.OMITTED

    covered_exception = classify(exception_condition, PARAPHRASE_EXCEPTION)
    assert covered_exception["status"] == C.COVERED
    reversed_exception = classify(exception_condition,
                                  "L’accès est autorisé sur tous les appareils, y compris les appareils personnels.")
    assert reversed_exception["status"] == C.CONTRADICTED
    assert classify(exception_condition, "L’accès exige une approbation pour les comptes professionnels.")[
        "status"] == C.OMITTED

    assert classify(threshold_condition, PARAPHRASE_THRESHOLD)["status"] == C.COVERED
    changed_threshold = classify(threshold_condition, "La période de grâce est de 45 jours.")
    assert changed_threshold["status"] == C.CONTRADICTED and changed_threshold["reason"] == "threshold_changed"
    assert classify(threshold_condition, GENERIC)["status"] == C.OMITTED

    assert classify(english_scope, "Access requires the device to be enrolled.")["status"] == C.COVERED
    reversed_enrollment = classify(english_scope, "Access does not require the device to be enrolled.")
    assert reversed_enrollment["status"] == C.CONTRADICTED
    assert reversed_enrollment["reason"] == "negation_scope_reversed"


def test_batched_model_verifier_validates_responses_and_rejects_untrusted_flags():
    _, threshold_condition = _single_condition(COND_THRESHOLD)
    _, exception_condition = _single_condition(COND_EXCEPTION, page=2)
    claims = [_claim("k1", "La période de grâce est d’un mois."),
              _claim("k2", "L’accès est autorisé sauf sur les appareils privés.")]
    calls = []

    def valid(prompt, schema):
        payload = json.loads(prompt[prompt.find("{"):])
        calls.append(payload)
        return json.dumps({"conditions": [
            {"c": item["id"], "s": "covered",
             "k": [payload["claims"][index]["id"] if index < len(payload["claims"]) else payload["claims"][0]["id"]]}
            for index, item in enumerate(payload["conditions"])]})

    results = bridge.verify_conditions([threshold_condition, exception_condition], claims, "r", generate_json=valid)
    assert len(calls) == 1
    assert {result["status"] for result in results} == {C.COVERED}
    assert all(result["reason"].startswith("model_") for result in results)
    assert all(result["supporting_claim_ids"] for result in results)

    bad_responses = {
        "malformed_json": "not json",
        "missing_conditions": json.dumps({"conditions": []}),
        "unsupported_flag": json.dumps({"conditions": [{"c": "C1", "s": "approved", "k": ["K1"]}]}),
        "no_supporting_claim": json.dumps({"conditions": [{"c": "C1", "s": "covered"}]}),
        "unknown_condition": json.dumps({"conditions": [{"c": "C99", "s": "covered", "k": ["K1"]}]}),
        "unknown_claim": json.dumps({"conditions": [{"c": "C1", "s": "covered", "k": ["K99"]}]}),
    }
    for name, response in bad_responses.items():
        result = bridge.verify_conditions([threshold_condition], claims, "r",
                                          generate_json=lambda prompt, schema, response=response: response)[0]
        assert result["status"] == C.UNVERIFIED, (name, result)
        assert result["supporting_claim_ids"] == [], (name, result)

    def timeout(prompt, schema):
        raise RuntimeError("verifier timeout")

    timed_out = bridge.verify_conditions([threshold_condition], claims, "r", generate_json=timeout)[0]
    assert timed_out["status"] == C.UNVERIFIED and timed_out["reason"] == "verification_unavailable"


def test_verification_timeout_fails_closed_in_lesson(monkeypatch):
    row = evidence_record("doc", "r", 1, COND_THRESHOLD, method="ocr_page")

    def fake(prompt, schema):
        payload = json.loads(prompt[prompt.find("{"):])
        if "conditions" in payload and "sentences" not in payload:
            raise RuntimeError("timeout")
        claims = [{"index": index, "category": "documented_fact",
                   "evidence_ids": [item["id"] for item in payload["evidence"]],
                   "supported": True, "reason": "aligned"} for index, _ in payload["sentences"]]
        return json.dumps({"claims": claims})

    monkeypatch.setattr(bridge.core, "generate", lambda prompt: "La période de grâce est d’un mois.")
    monkeypatch.setattr(core, "generate_json", fake)
    _, _, report = bridge.teach_with_budget(_request(), _dossier([row]), [])
    assert report["critical_total"] == 1
    assert report["critical_covered"] == 0 and report["critical_unverified"] == 1
    assert report["critical_unresolved"] == 1 and report["limited"] is True
    assert report["condition_results"][0]["status"] != C.COVERED
    assert "critical_verification_incomplete" in report["fallback_reason"]
    assert "unresolved_critical_conditions" in report["fallback_reason"]
    assert report["grounded_ok"] is False


def test_verify_addendum_is_individual_and_not_automatic():
    row, condition = _single_condition(COND_THRESHOLD)
    good = {"id": "add-good", "text": "Extrait essentiel du support : " + COND_THRESHOLD,
            "revision": "r", "evidence_ids": [row["id"]], "addendum": True}
    assert bridge.verify_addendum(condition, good, "r", allow_model=False)["status"] == C.COVERED
    wrong = {**good, "id": "add-wrong", "text": "Extrait essentiel du support : La période de grâce est de 90 jours."}
    assert bridge.verify_addendum(condition, wrong, "r", allow_model=False)["status"] == C.CONTRADICTED
    no_provenance = {**good, "id": "add-other", "evidence_ids": ["missing"]}
    assert bridge.verify_addendum(condition, no_provenance, "r", allow_model=False)["reason"] == "provenance_mismatch"
    no_flag = {key: value for key, value in good.items() if key != "addendum"}
    assert bridge.verify_addendum(condition, no_flag, "r", allow_model=False)["reason"] == "addendum_flag_missing"


def test_failed_addendum_verification_never_increases_coverage(monkeypatch):
    row = evidence_record("doc", "r", 1, COND_SCOPE)
    monkeypatch.setattr(bridge, "verify_addendum",
                        lambda condition, addendum, revision, **kwargs: {
                            "condition_id": condition["condition_id"], "status": C.UNVERIFIED,
                            "supporting_claim_ids": [], "reason": "forced_addendum_failure"})
    _, claims, report = _teach(monkeypatch, [row], GENERIC)
    assert report["critical_total"] == 1 and report["critical_covered"] == 0
    assert report["critical_omitted"] == 1 and report["critical_unresolved"] == 1
    assert report["addendum_used"] is False and report["addenda_count"] == 0
    assert report["limited"] is True and report["grounded_ok"] is False
    assert not any(claim.get("addendum") for claim in claims)
    assert "Extrait essentiel du support" not in _teach(monkeypatch, [row], GENERIC)[0]


def test_four_distinct_conditions_omission_is_never_valid(monkeypatch):
    rows = [evidence_record("doc", "r", 1, COND_SCOPE),
            evidence_record("doc", "r", 2, COND_EXCEPTION),
            evidence_record("doc", "r", 3, COND_THRESHOLD),
            evidence_record("doc", "r", 4, "Le délai maximal est de 90 jours.")]
    # Round 10 forensic: the non-covering teaching sentence must stay on the topic of the
    # cited evidence (the off-topic gate now rejects a sentence sharing no content with it).
    output, claims, report = _teach(monkeypatch, rows, PARAPHRASE_SCOPE + " " + ON_TOPIC_GENERIC)
    assert report["critical_total"] == 4
    assert report["critical_covered"] == 3 and report["critical_taught"] == 1
    assert report["critical_addressed_by_addendum"] == 2
    assert report["critical_omitted"] == 1 and report["critical_unresolved"] == 1
    assert report["critical_coverage_ratio"] == 0.75
    assert report["limited"] is True and report["grounded_ok"] is False
    assert "unresolved_critical_conditions" in report["fallback_reason"]
    assert "critical_addenda_truncated" in report["fallback_reason"]
    assert "Extrait essentiel du support" in output
    assert any(claim.get("addendum") for claim in claims)
    assert report["critical_addendum_condition_ids"]


def test_two_unresolved_conditions_after_addenda_are_reported(monkeypatch):
    rows = [evidence_record("doc", "r", 1, COND_SCOPE),
            evidence_record("doc", "r", 2, COND_EXCEPTION),
            evidence_record("doc", "r", 3, COND_THRESHOLD),
            evidence_record("doc", "r", 4, "Le délai maximal est de 90 jours.")]
    _, _, report = _teach(monkeypatch, rows, GENERIC)
    assert report["critical_total"] == 4
    assert report["critical_covered"] == 2 and report["critical_omitted"] == 2
    assert report["critical_coverage_ratio"] == 0.5
    assert report["critical_unresolved"] == 2 and report["limited"] is True
    assert "unresolved_critical_conditions" in report["fallback_reason"]


def test_contradicted_content_is_removed_and_lesson_is_limited(monkeypatch):
    row = evidence_record("doc", "r", 1, COND_SCOPE, method="ocr_page")
    wrong = "La GAM exige un appareil inscrit."
    output, claims, report = _teach(monkeypatch, [row], wrong)
    assert wrong not in output
    assert report["critical_total"] == 1
    assert report["critical_contradicted"] == 1 and report["critical_covered"] == 0
    assert report["critical_unresolved"] == 1 and report["limited"] is True
    assert report["critical_coverage_ratio"] == 0.0
    assert "critical_contradiction" in report["fallback_reason"]
    assert report["contradiction_removed_claim_ids"]
    assert report["grounded_ok"] is False
    assert not any(claim["text"] == wrong for claim in claims)
    assert "Certains passages" in output


def test_condition_removed_during_postprocessing_is_no_longer_covered(monkeypatch):
    row = evidence_record("doc", "r", 1, COND_SCOPE, method="ocr_page")

    def gate(q, result, claims, dossier, **kwargs):
        replacement = "La gestion des applications mobiles est expliquée autrement."
        claim = {"id": "gate-generic", "revision": "r", "text": replacement,
                 "category": "documented_fact", "evidence_ids": [row["id"]],
                 "confidence": "aligned", "validation_status": "validated"}
        return replacement, [claim], "repaired", False

    monkeypatch.setattr(bridge, "apply_language_gate", gate)
    output, claims, report = _teach(monkeypatch, [row], PARAPHRASE_SCOPE)
    assert report["critical_total"] == 1 and report["critical_covered"] == 0
    assert report["critical_taught"] == 0 and report["critical_omitted"] == 1
    assert report["critical_unresolved"] == 1 and report["limited"] is True
    assert report["repairs"] == 1
    assert "unresolved_critical_conditions" in report["fallback_reason"]
    assert report["condition_results"][0]["status"] != C.COVERED


def test_empty_condition_set_and_failed_extraction_are_distinct(monkeypatch):
    empty_row = evidence_record("doc", "r", 1, "La chaleur provoque l’évaporation de l’eau.")
    # Round 10 forensic: teaching MDM on a heat passage is now rejected as off topic.
    _, _, empty_report = _teach(monkeypatch, [empty_row], "La chaleur fait passer l’eau à l’état de vapeur.")
    assert empty_report["critical_total"] == 0
    assert empty_report["critical_coverage_status"] == "empty"
    assert empty_report["critical_coverage_ratio"] == 1.0
    assert empty_report["condition_extraction_failed"] is False
    assert empty_report["limited"] is False

    def broken_extract(*args, **kwargs):
        raise RuntimeError("extractor failure")

    monkeypatch.setattr(documentary_budget, "extract_conditions", broken_extract)
    row = evidence_record("doc", "r", 1, COND_THRESHOLD, method="ocr_page")
    output, _, report = _teach(monkeypatch, [row], PARAPHRASE_THRESHOLD)
    assert report["critical_total"] == 1
    assert report["condition_extraction_failed"] is True
    assert report["critical_covered"] == 0 and report["critical_unverified"] == 1
    assert report["critical_unresolved"] == 1 and report["limited"] is True
    assert "condition_extraction_failed" in report["fallback_reason"]
    assert "unresolved_critical_conditions" in report["fallback_reason"]
    assert report["grounded_ok"] is False
    assert "Certains passages" in output


def test_english_condition_granularity_matrix(monkeypatch):
    conditions = ["The GAM works without device enrollment.",
                  "Access is allowed except on personal devices.",
                  "The grace period is 30 days."]
    paraphrases = ["The GAM works even when the device is not enrolled.",
                   "Access remains allowed except on personal devices.",
                   "The grace period remains 30 days."]
    row = evidence_record("doc", "r", 1, " ".join(conditions), method="ocr_page")
    for taught, expected in ((0, 0.0), (1, 0.3333), (2, 0.6667), (3, 1.0)):
        answer = " ".join(paraphrases[:taught]) if taught else \
            "Mobile application management protects business data."
        _, _, report = _teach(monkeypatch, [row], answer, language="en")
        assert report["critical_total"] == 3
        assert report["critical_covered"] == taught
        assert report["critical_omitted"] == 3 - taught
        assert report["critical_coverage_ratio"] == expected
        assert report["limited"] is (taught < 3)
        assert report["grounded_ok"] is (taught == 3)


def test_insufficient_evidence_defaults_to_uncovered():
    _, condition = _single_condition(COND_SCOPE)
    result = bridge.verify_conditions([condition], [], "r", allow_model=False)[0]
    assert result["status"] == C.OMITTED
    assert result["supporting_claim_ids"] == []
    assert result["status"] != C.COVERED
