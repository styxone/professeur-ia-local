"""R8-L1-CLOSURE — RC-E: budget limits fail closed, internal refusals are not 429,
reservations expire, ledger writes are transactional, remote calls are admitted by priority."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from app import budget, model, resource_manager, study_store


@pytest.fixture(autouse=True)
def _clean_reservations_and_lane():
    budget._active_reservations.clear()
    resource_manager.reset_resource_manager_for_tests()
    yield
    budget._active_reservations.clear()
    resource_manager.reset_resource_manager_for_tests()


def _hybrid(**extra):
    payload = {"mode": "hybrid_auto", "remote_authorized": True, "fallback_to_local_on_limit": True,
               "budget_usd": 10.0, "providers": {"deepseek": {"enabled": True, "model": ""}},
               "agent_routing": {"pedagogy": "deepseek"}}
    payload.update(extra)
    return budget.save_config(payload)


def _paid(rid="p1", usd_tokens=(5000, 2000), session_id=""):
    return budget.release_and_record_spend(rid, provider="deepseek", model_name="deepseek-flash",
                                           agent_role="pedagogy", input_tokens=usd_tokens[0],
                                           output_tokens=usd_tokens[1], session_id=session_id)


def _local(i):
    return budget.release_and_record_spend("", provider="ollama", model_name="qwen", agent_role="pedagogy",
                                           input_tokens=10, output_tokens=10)


# ---- CL-R8-07: limits survive the 300-entry detail cap -----------------------------------

def test_daily_limit_holds_after_300_local_calls():
    paid = _paid()
    _hybrid(daily_limit_usd=round(paid["estimated_usd"] * 1.5, 6))
    ok, _, reason = budget.reserve_budget("r1", "deepseek", 5000, 2000)
    assert ok is False and "journalier" in reason                     # refused before
    for i in range(320):
        _local(i)
    ok, _, reason = budget.reserve_budget("r2", "deepseek", 5000, 2000)
    assert ok is False and "journalier" in reason                     # still refused (was allowed before the fix)
    summary = budget.budget_summary()
    assert summary["daily_spent_usd"] == paid["estimated_usd"]
    assert summary["local_calls"] == 320


def test_limits_hold_after_more_than_300_paid_entries():
    first = _paid("first")
    for i in range(305):
        budget.release_and_record_spend(f"tiny-{i}", provider="deepseek", model_name="m", agent_role="pedagogy",
                                        input_tokens=1, output_tokens=0)
    ledger = budget.load_ledger()
    assert len(ledger["entries"]) == budget.LEDGER_DETAIL_CAP                # detail list capped
    assert all(e["request_id"] != "first" for e in ledger["entries"])        # first entry evicted from detail
    agg = budget.load_aggregates()
    expected = round(first["estimated_usd"] + 305 * budget.estimate_cost_usd("deepseek", 1, 0), 6)
    assert abs(agg["total_usd"] - expected) < 1e-6 and agg["paid_entries"] == 306
    day = first["ts"][:10]
    assert abs(budget._spend_for_period(agg, day=day) - expected) < 1e-6


def test_month_and_session_aggregates():
    e1 = _paid("s1", session_id="sess-a")
    e2 = _paid("s2", session_id="sess-b")
    agg = budget.load_aggregates()
    assert budget._spend_for_period(agg, session_id="sess-a") == e1["estimated_usd"]
    assert budget._spend_for_period(agg, session_id="sess-b") == e2["estimated_usd"]
    month = e1["ts"][:7]
    assert budget._spend_for_period(agg, month=month) == round(e1["estimated_usd"] + e2["estimated_usd"], 6)
    assert budget._spend_for_period(agg, month="1999-01") == 0.0                  # rollover = new bucket


def test_existing_ledger_is_migrated_once_into_aggregates():
    ledger = {"total_usd": 0.5, "total_input_tokens": 0, "total_output_tokens": 0,
              "entries": [{"ts": "2026-12-17T10:00:00+00:00", "estimated_usd": 0.2, "session_id": "x"}]}
    budget._kv_set(budget._ledger_key(), ledger)
    agg = budget.load_aggregates()
    assert agg["migrated_from_detail"] is True and agg["total_usd"] == 0.5
    assert agg["day"]["2026-12-17"] == 0.2 and agg["session"]["x"] == 0.2


# ---- CL-R8-08: internal refusal is not retried, not slept on, and falls back -------------

def test_concurrency_refusal_returns_slot_busy_reason():
    _hybrid(max_concurrent_remote=1)
    assert budget.reserve_budget("a", "deepseek", 100, 100)[0]
    ok, _, reason = budget.reserve_budget("b", "deepseek", 100, 100)
    assert ok is False and reason == budget.SLOT_BUSY_REASON
    exc = model._budget_refusal(reason)
    assert isinstance(exc, model.RemoteSlotBusy) and exc.status_code != 429
    assert model._cloud_retryable(exc) is False and model._local_fallback_allowed(exc) is True


def test_budget_denial_is_final_not_retried():
    _hybrid()
    exc = model._budget_refusal("Plafond budgétaire (0.00 USD) atteint.")
    assert exc.status_code == 429 and model._cloud_retryable(exc) is False
    assert model._local_fallback_allowed(exc) is False


def test_agent_completion_never_sleeps_on_internal_refusal(monkeypatch):
    _hybrid(max_concurrent_remote=1)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    sleeps = []
    monkeypatch.setattr(model.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(budget, "reserve_budget", lambda *a, **k: (False, 0.0, budget.SLOT_BUSY_REASON))
    monkeypatch.setattr(model, "_authorize_cloud_call", lambda provider, role: "interactive")
    started = time.perf_counter()
    with pytest.raises(model.RemoteSlotBusy):
        model._agent_completion("deepseek", "https://example.invalid", {"model": "m", "max_tokens": 10}, "k")
    assert sleeps == [] and time.perf_counter() - started < 0.2


def test_max_concurrent_remote_is_configurable_and_clamped():
    assert _hybrid(max_concurrent_remote=3)["max_concurrent_remote"] == 3
    assert budget.load_config()["max_concurrent_remote"] == 3
    assert _hybrid(max_concurrent_remote=10)["max_concurrent_remote"] == 4
    assert resource_manager.get_resource_manager().remote_lane.max_concurrency == 4
    with pytest.raises(HTTPException):
        _hybrid(max_concurrent_remote="many")


# ---- CL-R8-09: leaked reservations expire ----------------------------------------------

def test_leaked_reservation_expires_and_frees_the_slot(monkeypatch):
    _hybrid(max_concurrent_remote=1)
    assert budget.reserve_budget("leak", "deepseek", 100, 100)[0]
    assert budget.reserve_budget("next", "deepseek", 100, 100)[2] == budget.SLOT_BUSY_REASON
    item = budget._active_reservations["leak"]
    assert item["profile"] == study_store.profile.get()
    item["created"] -= budget.RESERVATION_TTL_S + 1
    ok, _, reason = budget.reserve_budget("next", "deepseek", 100, 100)
    assert ok is True and "leak" not in budget.active_reservations()


# ---- CL-R8-10: the ledger read-modify-write is one transaction ---------------------------

def test_concurrent_writers_lose_no_entries():
    def write(i):
        budget.release_and_record_spend(f"c{i}", provider="deepseek", model_name="m", agent_role="pedagogy",
                                        input_tokens=1000, output_tokens=0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(40)))
    agg = budget.load_aggregates()
    assert agg["paid_entries"] == 40
    assert abs(agg["total_usd"] - 40 * budget.estimate_cost_usd("deepseek", 1000, 0)) < 1e-6


def test_cross_process_writers_lose_no_entries(tmp_path):
    import subprocess
    import sys
    db = tmp_path / "shared.sqlite3"
    code = ("import sys; from app import storage, budget; import pathlib; storage.DB_PATH=pathlib.Path(sys.argv[1]);\n"
            "[budget.release_and_record_spend(f'{sys.argv[2]}-{i}', provider='deepseek', model_name='m',"
            " agent_role='pedagogy', input_tokens=1000, output_tokens=0) for i in range(25)]")
    procs = [subprocess.Popen([sys.executable, "-c", code, str(db), tag]) for tag in ("a", "b", "c")]
    assert all(p.wait(timeout=120) == 0 for p in procs)
    from app import storage
    storage.DB_PATH = db
    assert budget.load_aggregates()["paid_entries"] == 75


# ---- CL-R8-11: remote admission by priority -------------------------------------------

def test_p0_is_admitted_while_p1_holds_a_remote_slot():
    lane = resource_manager.RemoteAdmission(max_concurrency=2)
    lane.acquire("p1-prep", resource_manager.Priority.P1_PREPARATION, 0.1)
    with pytest.raises(resource_manager.RemoteSlotTimeout):                 # a second P1 cannot take the P0 slot
        lane.acquire("p1-second", resource_manager.Priority.P1_PREPARATION, 0.05)
    waited = lane.acquire("p0-question", resource_manager.Priority.P0_INTERACTIVE, 0.15)
    assert waited < 50
    lane.release("p0-question")
    lane.release("p1-prep")


def test_queued_p0_is_served_before_queued_p1():
    lane = resource_manager.RemoteAdmission(max_concurrency=1)
    lane.acquire("busy", resource_manager.Priority.P1_PREPARATION, 0.1)
    order = []

    def wait(task, prio, delay):
        time.sleep(delay)
        lane.acquire(task, prio, 5)
        order.append(task)
        time.sleep(0.02)
        lane.release(task)

    threads = [threading.Thread(target=wait, args=("p1", resource_manager.Priority.P1_PREPARATION, 0.0)),
               threading.Thread(target=wait, args=("p0", resource_manager.Priority.P0_INTERACTIVE, 0.05))]
    for t in threads:
        t.start()
    time.sleep(0.15)
    lane.release("busy")
    for t in threads:
        t.join(5)
    assert order == ["p0", "p1"]


def test_p0_remote_call_falls_back_quickly_when_lane_is_full(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "1")
    manager = resource_manager.reset_resource_manager_for_tests()
    manager.remote_lane.set_max_concurrency(1)
    manager.remote_lane.acquire("held", resource_manager.Priority.P1_PREPARATION, 0.1)
    started = time.perf_counter()
    with pytest.raises(model.RemoteSlotBusy):
        model._acquire_remote_slot()
    assert time.perf_counter() - started < 0.25
    manager.remote_lane.release("held")
    slot = model._acquire_remote_slot()
    slot.release()
    slot.release()                                                         # idempotent
    assert manager.remote_lane.stats()["active"] == {}
