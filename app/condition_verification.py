"""Per-condition verification orchestration (deterministic guards + batched model)."""
from __future__ import annotations

import re

from . import condition_model_verifier
from . import documentary_conditions as C
from . import language_quality

_DIGITS = re.compile(r"\d+")
# "Un mois" may state "30 jours": a quantity in words is left to the model's judgement.
_QUANTITY_IN_WORDS = re.compile(
    r"\b(?:un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|douze|quinze|vingt|trente|cent|mille|an?|one|two|three|"
    r"four|five|seven|eight|nine|ten|twelve|thirty|hundred|thousand)[\s-]+(?:\w+[\s-]+)?"
    r"(?:ans?|ann[ée]es?|mois|semaines?|jours?|heures?|minutes?|secondes?|years?|months?|weeks?|days?|hours?|seconds?|"
    r"pour\s?cent|percent)\b", re.I)


def _condition_source_language(condition, target_language):
    declared = str(condition.get("language") or "").strip().lower()
    if declared in {"fr", "en"}:
        return declared
    try:
        detected = language_quality.sentence_language(str(condition.get("text") or ""))
    except Exception:
        detected = "unknown"
    return detected if detected in {"fr", "en"} else target_language


def _is_cross_language(condition, target_language):
    return _condition_source_language(condition, target_language) != target_language


def _missing_numbers(condition, claims):
    """Digits of the condition that none of the supporting claims states."""
    stated = " ".join(str(claim.get("text") or "") for claim in claims)
    if _QUANTITY_IN_WORDS.search(stated):
        return set()
    return set(_DIGITS.findall(str(condition.get("text") or ""))) - set(_DIGITS.findall(stated))


def _result(condition_id, status, reason, claim_ids=None):
    return {"condition_id": condition_id, "status": status,
            "supporting_claim_ids": list(dict.fromkeys(claim_ids or [])), "reason": reason}


def verify_conditions(conditions, claims, revision, *, language="fr", name=None, context=None,
                      preparing=False, allow_model=True, cache=None, usage=None, generate_json=None,
                      namespace=None):
    if cache is None:
        cache = {}
    ordered_ids, cond_by_id, extras = [], {}, []
    for condition in conditions or []:
        if (not isinstance(condition, dict) or not condition.get("condition_id")
                or not str(condition.get("text") or "").strip()):
            extras.append(_result(condition.get("condition_id", "") if isinstance(condition, dict) else "",
                                  C.UNVERIFIED, "malformed_condition"))
            continue
        cid = condition["condition_id"]
        if cid in cond_by_id:
            continue
        ordered_ids.append(cid)
        cond_by_id[cid] = condition
    # A question asked to the learner states nothing: the 3B verifier accepted "Qu'est-ce qui se
    # passe lorsque la Terre effectue une révolution ?" as teaching the 24-hour rotation.
    valid_claims = [claim for claim in (claims or [])
                    if isinstance(claim, dict) and claim.get("id") and str(claim.get("text") or "").strip()
                    and not str(claim["text"]).rstrip(" »\"'”").endswith("?")]
    claim_by_id = {claim["id"]: claim for claim in valid_claims}
    results, pending = {}, {}
    classifications, covered_elsewhere, cross_language = {}, {}, {}
    for condition in cond_by_id.values():
        cid = condition["condition_id"]
        if condition.get("revision") and revision and str(condition.get("revision")) != str(revision):
            results[cid] = _result(cid, C.UNVERIFIED, "stale_condition")
            continue
        if condition.get("extraction_failed"):
            results[cid] = _result(cid, C.UNVERIFIED, "condition_extraction_failed")
            continue
        cross = _is_cross_language(condition, language)
        cross_language[cid] = cross
        row = {}
        for claim in valid_claims:
            classification = C.classify_condition(condition, claim)
            if cross and classification["status"] in (C.OMITTED, C.UNVERIFIED):
                classification = {**classification, "status": C.AMBIGUOUS,
                                  "reason": "cross_language_semantic_check"}
            row[claim["id"]] = classification
            if classification["status"] == C.COVERED:
                covered_elsewhere.setdefault(claim["id"], set()).add(cid)
        classifications[cid] = row
    for condition in cond_by_id.values():
        cid = condition["condition_id"]
        if cid in results:
            continue
        buckets = {C.COVERED: [], C.CONTRADICTED: [], C.OMITTED: [], C.UNVERIFIED: [], C.AMBIGUOUS: []}
        reasons = {}
        for claim in valid_claims:
            classification = dict(classifications[cid][claim["id"]])
            status = classification["status"]
            if status == C.CONTRADICTED and (covered_elsewhere.get(claim["id"], set()) - {cid}):
                # The claim teaches another condition in the same lesson; it is not a
                # contradiction of a different condition sharing a similar template.
                status = C.OMITTED
                classification["reason"] = "belongs_to_other_condition"
            if status in buckets:
                buckets[status].append(claim["id"])
                reasons.setdefault(status, classification["reason"])
        if buckets[C.CONTRADICTED]:
            results[cid] = _result(cid, C.CONTRADICTED, reasons.get(C.CONTRADICTED, "condition_contradicted"),
                                  buckets[C.CONTRADICTED])
        elif buckets[C.COVERED]:
            results[cid] = _result(cid, C.COVERED, reasons.get(C.COVERED, "condition_covered"), buckets[C.COVERED])
        elif buckets[C.AMBIGUOUS]:
            pending[cid] = condition
        elif valid_claims and buckets[C.UNVERIFIED] and not buckets[C.OMITTED]:
            results[cid] = _result(cid, C.UNVERIFIED, reasons.get(C.UNVERIFIED, "verification_failed"))
        else:
            results[cid] = _result(cid, C.OMITTED, reasons.get(C.OMITTED, "condition_not_expressed"))
    if pending:
        model_results = {}
        if allow_model and valid_claims:
            to_call = []
            for cid, condition in pending.items():
                key = (namespace, cid, str(revision), language,
                       tuple((claim["id"], str(claim.get("text"))[:400]) for claim in valid_claims))
                cached = cache.get(key) if isinstance(cache, dict) else None
                if cached is not None:
                    model_results[cid] = cached
                else:
                    to_call.append((cid, condition, key))
            if to_call:
                responses = condition_model_verifier.verify_batch(
                    [item[1] for item in to_call], valid_claims, language, name=name, context=context,
                    preparing=preparing, usage=usage, generate_json=generate_json)
                for cid, condition, key in to_call:
                    response = responses.get(cid) or {
                        "status": C.UNVERIFIED, "supporting_claim_ids": [], "reason": "verification_unavailable"}
                    model_results[cid] = response
                    cache[key] = response
        for cid, condition in pending.items():
            response = model_results.get(cid) or {
                "status": C.UNVERIFIED, "supporting_claim_ids": [], "reason": "verification_unavailable"}
            status = response.get("status")
            claim_ids = [claim_id for claim_id in (response.get("supporting_claim_ids") or [])
                         if claim_id in claim_by_id]
            reason = str(response.get("reason") or "condition_verification")
            if status == C.COVERED:
                if not claim_ids:
                    status, reason = C.UNVERIFIED, "missing_supporting_claim"
                else:
                    contradiction_ids, hard_failure, evaluable = [], "", False
                    for claim_id in claim_ids:
                        check = C.classify_condition(condition, claim_by_id[claim_id])
                        if check["status"] == C.CONTRADICTED:
                            contradiction_ids.append(claim_id)
                            hard_failure = hard_failure or check["reason"]
                        elif check["status"] in (C.COVERED, C.AMBIGUOUS):
                            evaluable = True
                        elif cross_language.get(cid) and check["status"] in (C.OMITTED, C.UNVERIFIED):
                            evaluable = True
                        else:
                            hard_failure = hard_failure or check["reason"]
                    if contradiction_ids:
                        status, claim_ids = C.CONTRADICTED, contradiction_ids
                        reason = hard_failure or "condition_contradicted"
                    elif not evaluable or hard_failure:
                        status, claim_ids = C.UNVERIFIED, []
                        reason = "model_approval_rejected:" + (hard_failure or "no_support")
                    elif _missing_numbers(condition, [claim_by_id[claim_id] for claim_id in claim_ids]):
                        status, claim_ids = C.OMITTED, []
                        reason = "model_approval_rejected:number_not_stated"
                    else:
                        reason = "model_" + reason
            elif status == C.CONTRADICTED and not claim_ids:
                status, reason = C.UNVERIFIED, "missing_supporting_claim"
            if status not in C.STATUSES:
                status, claim_ids, reason = C.UNVERIFIED, [], "invalid_verification_status"
            if status not in (C.COVERED, C.CONTRADICTED):
                claim_ids = []
            results[cid] = _result(cid, status, reason, claim_ids)
    return [results[cid] for cid in ordered_ids if cid in results] + extras


def verify_addendum(condition, addendum, revision, *, language="fr", name=None, context=None,
                    preparing=False, allow_model=True, cache=None, usage=None, generate_json=None):
    """Verify one addendum individually against one condition (exact quote or model batch)."""
    result = C.classify_addendum(condition, addendum)
    if result["status"] != C.AMBIGUOUS:
        return _result(condition.get("condition_id", "") if isinstance(condition, dict) else "",
                       result["status"], result["reason"], result.get("supporting_claim_ids"))
    clean = C.PREFIX.sub("", str(addendum.get("text") or "")) if isinstance(addendum, dict) else ""
    pseudo = {"id": addendum.get("id") if isinstance(addendum, dict) else "",
              "text": clean, "revision": addendum.get("revision", revision) if isinstance(addendum, dict) else revision}
    checked = verify_conditions([condition], [pseudo], revision, language=language, name=name, context=context,
                                preparing=preparing, allow_model=allow_model, cache=cache, usage=usage,
                                generate_json=generate_json)
    return checked[0] if checked else _result(
        condition.get("condition_id", "") if isinstance(condition, dict) else "",
        C.UNVERIFIED, "addendum_verification_unavailable")

