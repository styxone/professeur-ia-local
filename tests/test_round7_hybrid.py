"""Round 7: hybrid modes, cloud consent, fallback, budgets, progressive delivery and caches."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import budget, core, documentary_integration as bridge, main, model, progressive_delivery
from app.documentary import evidence_record


def _hybrid(**extra):
    payload = {
        "mode": "hybrid_auto", "remote_authorized": True, "fallback_to_local_on_limit": True,
        "budget_usd": 10.0, "providers": {"deepseek": {"enabled": True, "model": ""}},
        "agent_routing": {"pedagogy": "deepseek", "quality": "deepseek"},
    }
    payload.update(extra)
    return budget.save_config(payload)


def test_operating_mode_aliases_and_public_names():
    cfg = budget.save_config({"mode": "local_only"})
    assert cfg["mode"] == "local" and cfg["operating_mode"] == "local_only"
    assert cfg["remote_authorized"] is False
    cfg = budget.save_config({"mode": "hybrid_auto", "remote_authorized": True})
    assert cfg["mode"] == "hybrid" and cfg["operating_mode"] == "hybrid_auto"
    cfg = budget.save_config({"mode": "cloud_preferred", "remote_authorized": True})
    assert cfg["mode"] == "high_quality" and cfg["operating_mode"] == "cloud_preferred"
    with pytest.raises(HTTPException):
        budget.save_config({"mode": "unknown"})


def test_budget_daily_monthly_session_per_request_and_atomic_concurrency():
    _hybrid(per_request_limit_usd=0.0005, daily_limit_usd=0.0, monthly_limit_usd=0.0,
            session_limit_usd=0.0, budget_usd=10.0)
    ok, est, reason = budget.reserve_budget("r-per", "deepseek", 5000, 2000)
    assert ok is False and est > 0 and "par requête" in reason
    _hybrid(per_request_limit_usd=0.0, daily_limit_usd=0.0005)
    ok, _, reason = budget.reserve_budget("r-day", "deepseek", 5000, 2000)
    assert ok is False and "journalier" in reason
    _hybrid(daily_limit_usd=0.0, monthly_limit_usd=0.0005)
    ok, _, reason = budget.reserve_budget("r-month", "deepseek", 5000, 2000)
    assert ok is False and "mensuel" in reason
    _hybrid(monthly_limit_usd=0.0, session_limit_usd=0.0005)
    ok, _, reason = budget.reserve_budget("r-session", "deepseek", 5000, 2000, session_id="sess-a")
    assert ok is False and "session" in reason

    # Atomic reservation: with a 0.002 USD total cap and ~0.00195 USD estimates,
    # only one of eight concurrent requests may reserve.
    _hybrid(session_limit_usd=0.0, budget_usd=0.002, max_concurrent_remote=10)
    barrier = threading.Barrier(8)

    def reserve(index):
        barrier.wait(timeout=5)
        return budget.reserve_budget(f"atomic-{index}", "deepseek", 5000, 2000)[0]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(reserve, range(8)))
    assert results.count(True) == 1, results
    assert len(budget.active_reservations()) == 1
    winner = next(iter(budget.active_reservations()))
    budget.release_and_record_spend(winner, provider="deepseek", model_name="deepseek-flash",
                                    agent_role="pedagogy", input_tokens=5000, output_tokens=2000,
                                    purpose="pedagogy", cached_input_tokens=1000, reasoning_tokens=50,
                                    cancelled=True)
    entry = budget.budget_summary()["recent_entries"][-1]
    assert entry["provider"] == "deepseek" and entry["cancelled"] is True
    assert entry["status"] == "cancelled" and entry["cached_input_tokens"] == 1000
    assert entry["reasoning_tokens"] == 50 and entry["timestamp"]


def test_local_only_isolation_explicit_consent_and_actual_provider_trace(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture-deepseek-key")
    calls = []

    def fake_call(url, payload=None, token=None, timeout=120, *, google_key=None):
        calls.append((url, token))
        if token:
            return {"choices": [{"message": {"content": "Réponse cloud autorisée."}}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 2}}
        return {"response": "Réponse locale.", "prompt_eval_count": 5, "eval_count": 2}

    monkeypatch.setattr(model, "call", fake_call)
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    client = TestClient(main.app, base_url="http://127.0.0.1")
    upload = client.post("/upload", files={
        "file": ("course.md", b"Compliance policies check update status before granting cloud access.", "text/markdown")})
    assert upload.status_code == 200
    document_id = upload.json()["id"]
    query = {"document_id": document_id, "question": "Explain compliance.", "mode": "question",
             "language": "en", "level": "intermediate", "conversational": True}
    headers = {"X-Study-Provider": "deepseek", "X-Study-Remote-Consent": "yes"}

    # Mode B local-only: even with an explicit consent header, no cloud call or key is used.
    budget.save_config({"mode": "local_only"})
    local = client.post("/study/tutor", json=query, headers=headers)
    assert local.status_code == 200, local.text
    assert local.json()["answer"] == "Réponse locale."
    assert calls and calls[-1][1] is None
    assert all(url != model.CHAT_PROVIDERS["deepseek"][0] for url, _ in calls)

    # Mode A requires explicit configuration authorization and header consent.
    _hybrid()
    without_consent = client.post("/study/tutor", json=query, headers={"X-Study-Provider": "deepseek"})
    assert without_consent.status_code == 200
    assert without_consent.json()["answer"] == "Réponse locale."
    cloud = client.post("/study/tutor", json=query, headers=headers)
    assert cloud.status_code == 200, cloud.text
    body = cloud.json()
    assert body["answer"] == "Réponse cloud autorisée."
    assert calls[-1] == (model.CHAT_PROVIDERS["deepseek"][0], "fixture-deepseek-key")
    assert body["provider"] == "deepseek"
    assert "fixture-deepseek-key" not in cloud.text


def test_hybrid_fallback_trace_policy_and_no_duplicate_state(monkeypatch):
    _hybrid(fallback_to_local_on_limit=True)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    monkeypatch.setattr(model, "_online_generate",
                        lambda provider, prompt, schema: (_ for _ in ()).throw(
                            HTTPException(503, "Service IA indisponible.")))
    local_calls = []

    def fake_call(url, payload=None, token=None, timeout=120, *, google_key=None):
        local_calls.append(url)
        return {"response": "Secours local.", "prompt_eval_count": 3, "eval_count": 2}

    monkeypatch.setattr(model, "call", fake_call)
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    tokens = [model.remote_consent.set(True), model.remote_provider.set("deepseek"),
              model.request_id.set("fallback-trace"), model.provider_trace.set([]),
              model.fallback_used.set(False), model.fallback_reason.set("")]
    try:
        assert model.generate("Question") == "Secours local."
        assert model.fallback_used.get() is True
        assert model.fallback_reason.get().startswith("deepseek:503")
        assert model.resolved_provider.get() == "ollama"
        trace = model.provider_trace.get()
        assert trace and trace[-1]["provider"] == "ollama" and trace[-1]["fallback"] is True
        assert len(local_calls) == 1

        _hybrid(fallback_to_local_on_limit=False)
        with pytest.raises(HTTPException) as error:
            model.generate("Question")
        assert error.value.status_code == 503
        assert len(local_calls) == 1  # no duplicate local generation
    finally:
        for token in reversed(tokens):
            if token is not None:
                try:
                    token.var.reset(token)
                except Exception:
                    pass


def test_progressive_delivery_bounded_validated_and_cancellable():
    text = "La GAM protège les données des applications. " * 15
    accepted, audit = progressive_delivery.split_validated_segments(
        text, language="fr", max_chars=80)
    assert accepted and audit and all(item["chars"] <= 80 for item in audit)
    ok, _clean, reason = progressive_delivery.validate_segment(
        "This is clearly an English sentence in the wrong language.", language="fr")
    assert ok is False and reason == "language_mismatch"
    ok, _clean, reason = progressive_delivery.validate_segment(
        "[[INTERNAL]] secret", language="fr")
    assert ok is False and reason == "internal_marker"

    cancelled = [False]
    seen = []
    delivery = progressive_delivery.ProgressiveDelivery(
        language="fr", request_id="progressive-1", revision="rev-p",
        cancel_check=lambda: cancelled[0],
        on_segment=lambda value, index, meta: seen.append((value, index, meta["request_id"])))
    first = delivery.feed("La GAM protège les données. ", final=False)
    assert first == ["La GAM protège les données."]
    assert delivery.first_validated_segment_ms is not None
    cancelled[0] = True
    assert delivery.finish() == []
    metrics = delivery.metrics()
    assert metrics["stopped"] is True and metrics["stop_reason"] == "cancelled_or_stale"
    assert seen == [("La GAM protège les données.", 0, "progressive-1")]


def _approve_json(prompt, schema):
    payload = json.loads(prompt[prompt.find("{"):])
    claims = []
    for index, sentence in payload.get("sentences", []):
        if len([w for w in sentence.split() if any(c.isalpha() for c in w)]) < 4:
            continue
        claims.append({"index": index, "category": "documented_fact",
                       "evidence_ids": [item["id"] for item in payload["evidence"]],
                       "supported": True, "reason": "aligned with the cited evidence"})
    return json.dumps({"claims": claims})


def test_revision_aware_grounding_cache_and_invalidation(monkeypatch):
    bridge.clear_documentary_caches()
    calls = []

    def counting_json(prompt, schema):
        calls.append(1)
        return _approve_json(prompt, schema)

    monkeypatch.setattr(core, "generate_json", counting_json)
    row = evidence_record("cache-doc", "rev-ground-1", 1,
                          "La GAM protège les données des applications sans inscription.")
    dossier = {"evidence": [row], "source_evidence": [row], "revision": "rev-ground-1", "relations": []}
    answer = "La GAM protège les données des applications. [Page 1]"
    try:
        bridge.ground_answer(answer, dossier, "fr", "Explique la GAM.")
        first = len(calls)
        bridge.ground_answer(answer, dossier, "fr", "Explique la GAM.")
        assert len(calls) == first, "same revision/evidence/answer must reuse validated grounding"
        dossier["revision"] = "rev-ground-2"
        bridge.ground_answer(answer, dossier, "fr", "Explique la GAM.")
        assert len(calls) > first, "source revision change must invalidate the cache"
    finally:
        bridge.clear_documentary_caches()


def test_teaching_cache_reuses_revision_and_does_not_leak_provider(monkeypatch):
    bridge.clear_documentary_caches()
    calls = {"gen": 0, "json": 0}

    def counting_gen(prompt):
        calls["gen"] += 1
        return "La GAM protège les données des applications. [Page 1]"

    def counting_json(prompt, schema):
        calls["json"] += 1
        return _approve_json(prompt, schema)

    monkeypatch.setattr(core, "generate", counting_gen)
    monkeypatch.setattr(core, "generate_json", counting_json)
    row = evidence_record("cache-lesson", "rev-teach-1", 1,
                          "La GAM protège les données des applications sans inscription.")
    dossier = {"evidence": [row], "source_evidence": [row], "revision": "rev-teach-1", "relations": []}
    q = SimpleNamespace(mode="lesson", language="fr", level="intermediate", chapter=None,
                        question="Explique la GAM.", request_id="cache-teach", document_id="cache-lesson")
    try:
        first = bridge.teach_with_budget(q, dossier, [])
        after_first = dict(calls)
        second = bridge.teach_with_budget(q, dossier, [])
        assert calls == after_first, "identical revision/lesson must reuse validated teaching"
        assert first[0] == second[0]
        dossier["revision"] = "rev-teach-2"
        bridge.teach_with_budget(q, dossier, [])
        assert calls["gen"] > after_first["gen"], "revision change must trigger new generation"
    finally:
        bridge.clear_documentary_caches()


def test_progressive_chapter_never_emits_unsupported_or_cancelled_segments(monkeypatch):
    from app import learning
    client = TestClient(main.app, base_url="http://127.0.0.1")
    upload = client.post("/upload", files={
        "file": ("compliance.md", b"La politique exige 12 appareils conformes. Les donnees sont protegees.",
                 "text/markdown")})
    document_id = upload.json()["id"]
    monkeypatch.setattr(core, "stream_chat", lambda messages, prompt: iter([
        "La politique exige 999 appareils conformes. ",
        "La politique exige 12 appareils conformes. ",
    ]))
    monkeypatch.setattr(core, "generate_json", lambda prompt, shape: json.dumps({"items": []}))
    payload = {"document_id": document_id, "question": "Explique la politique.", "mode": "lesson",
               "language": "fr", "chapter": {"start": 1, "end": 1}, "request_id": "chapter-validate"}
    response = client.post("/study/tutor/stream-chapter", json=payload)
    assert response.status_code == 200
    text = response.text
    events = [json.loads(line) for line in text.splitlines() if line.strip()]
    sequences = [e for e in events if e.get("type") == "sequence"]
    assert sequences and all(e.get("validated") is True for e in sequences)
    assert all("999" not in e.get("text", "") for e in sequences)
    assert any("12" in e.get("text", "") for e in sequences)
    complete = [e for e in events if e.get("type") == "complete"]
    assert complete and "999" not in complete[0]["turn"]["answer"]

    learning._mark_request_cancelled("chapter-cancel")
    response = client.post("/study/tutor/stream-chapter",
                           json={**payload, "request_id": "chapter-cancel"})
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    assert not any(e.get("type") in {"sequence", "complete"} for e in events)


def test_provider_config_invalidates_model_discovery_cache(monkeypatch):
    calls = []
    monkeypatch.setattr(model, "call", lambda url, payload=None, timeout=5: calls.append(url) or {
        "models": [{"name": "llama3.2:3b"}]})
    model.reset_tags_cache()
    assert model.tags() == ["llama3.2:3b"]
    assert len(calls) == 1
    client = TestClient(main.app, base_url="http://127.0.0.1")
    assert client.post("/settings/ai-governance", json={"mode": "local"}).status_code == 200
    model.tags()
    assert len(calls) == 2, "implementation routing configuration change must invalidate metadata cache"
    model.reset_tags_cache()

