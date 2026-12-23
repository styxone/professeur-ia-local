"""AI mode selection, per-agent provider routing, and spend/budget governance.

Fundamental rule:
  - Professoria runs 100% locally by default (Mode 1: local, 0 $ d'API, zero external calls).
  - Remote APIs (DeepSeek, Qwen/DashScope, Groq, Gemini) are strictly optional.
  - OpenRouter is never integrated.
  - No automatic credit purchase or auto-recharge ever occurs.
  - Budget reservations block paid calls before exceeding the user's configured cap.
"""
from __future__ import annotations

import os
import json
import time
from contextlib import contextmanager
from threading import Lock
from typing import Any

from fastapi import HTTPException

from . import diagnostics, study_store

VALID_MODES = ("local", "hybrid", "high_quality")
# Round 7 public operating modes (aliases preserve the existing stored values).
MODE_ALIASES = {
    "local": "local", "local_only": "local",
    "hybrid": "hybrid", "hybrid_auto": "hybrid",
    "high_quality": "high_quality", "cloud_preferred": "high_quality",
}
OPERATING_MODES = {"local": "local_only", "hybrid": "hybrid_auto", "high_quality": "cloud_preferred"}
ALLOWED_PROVIDERS = ("ollama", "deepseek", "qwen", "groq", "gemini", "mistral")
FORBIDDEN_PROVIDERS = frozenset({"openrouter"})

AGENT_ROLES = (
    "document",
    "translation",
    "pedagogy",
    "illustration",
    "composition",
    "voice",
    "evaluation",
    "quality",
)

RECOMMENDED_HYBRID_ROUTING: dict[str, str] = {
    "document": "ollama",
    "translation": "ollama",
    "pedagogy": "deepseek",
    "illustration": "deepseek",
    "composition": "deepseek",
    "voice": "ollama",
    "evaluation": "ollama",
    "quality": "deepseek",
}

# Official indicative pricing (USD per 1M tokens: input, output).
# Clearly labeled as internal estimates — NEVER presented as official provider balance.
DEFAULT_RATES_USD_PER_1M: dict[str, dict[str, float]] = {
    "ollama": {"input": 0.0, "output": 0.0, "label": "Local (0 $)"},
    "deepseek": {"input": 0.15, "output": 0.60, "cached_input": 0.003, "label": "DeepSeek Flash (hors pointe, estim.)"},
    "qwen": {"input": 0.40, "output": 1.20, "label": "Qwen Plus DashScope (estim.)"},
    "groq": {"input": 0.05, "output": 0.10, "label": "Groq OSS (estim.)"},
    "gemini": {"input": 0.10, "output": 0.40, "label": "Gemini Flash-Lite (estim.)"},
    "mistral": {"input": 0.10, "output": 0.30, "label": "Mistral Small (estim.)"},
}

_lock = Lock()
_active_reservations: dict[str, dict[str, Any]] = {}

# CL-R8-08: an internal admission refusal is not a provider 429. Callers recognise it
# by this exact reason and neither sleep nor retry; P0 falls back locally at once.
SLOT_BUSY_REASON = "remote_slot_busy"
# CL-R8-09: a reservation whose owner crashed or never released expires after twice the
# longest remote request timeout (cloud timeout 120 s), instead of living until exit.
RESERVATION_TTL_S = 240.0
# CL-R8-07: the detail list is capped for display; limits are computed from aggregates.
LEDGER_DETAIL_CAP = 300
LOCAL_USAGE_CAP = 300


def default_ai_config() -> dict[str, Any]:
    return {
        "mode": "local",  # legacy stored values: local | hybrid | high_quality
        "operating_mode": "local_only",  # public: local_only | hybrid_auto | cloud_preferred
        "remote_authorized": False,
        "fallback_to_local_on_limit": True,
        "budget_usd": 5.0,
        "daily_limit_usd": 0.0,
        "monthly_limit_usd": 0.0,
        "session_limit_usd": 0.0,
        "per_request_limit_usd": 0.0,
        "max_concurrent_remote": 2,
        "providers": {
            p: {"enabled": (p == "ollama"), "model": ""}
            for p in ALLOWED_PROVIDERS
        },
        "agent_models": {},
        "agent_routing": {role: "ollama" for role in AGENT_ROLES},
        "rates_usd_per_1m": DEFAULT_RATES_USD_PER_1M,
        "disclaimer": (
            "Les coûts affichés sont des estimations internes calculées à partir des jetons "
            "et des tarifs indicatifs configurés ; ils ne remplacent pas le solde officiel du fournisseur."
        ),
    }


def _config_key() -> str:
    return "ai_governance_config"


def _ledger_key() -> str:
    return "ai_spend_ledger"


def _aggregates_key() -> str:
    return "ai_spend_aggregates"


def _local_usage_key() -> str:
    return "ai_local_usage"


def _sync_remote_lane(value: int) -> None:
    try:
        from . import resource_manager
        resource_manager.get_resource_manager().remote_lane.set_max_concurrency(value)
    except Exception:  # noqa: BLE001 - admission still bounded by the budget check
        pass


@contextmanager
def _transaction():
    """One SQLite write transaction (BEGIN IMMEDIATE): read-modify-write of the ledger and
    its aggregates is atomic across threads AND processes (CL-R8-10)."""
    with study_store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _ensure_kv_table(db)
        yield db


def _tx_get(db, key: str) -> Any:
    row = db.execute("SELECT payload FROM ai_governance_kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["payload"]) if row else None


def _tx_set(db, key: str, payload: Any) -> None:
    db.execute("INSERT OR REPLACE INTO ai_governance_kv VALUES (?,?,?)",
               (key, json.dumps(payload, ensure_ascii=False), study_store.timestamp()))


def _empty_aggregates() -> dict[str, Any]:
    return {"schema": 1, "total_usd": 0.0, "day": {}, "month": {}, "session": {}, "paid_entries": 0,
            "migrated_from_detail": False}


def _rebuild_aggregates(ledger: dict[str, Any]) -> dict[str, Any]:
    """One-off migration from the capped detail list. Spend older than the retained
    window cannot be recovered per period; the lifetime total keeps ledger total_usd."""
    agg = _empty_aggregates()
    agg["migrated_from_detail"] = True
    agg["total_usd"] = round(float(ledger.get("total_usd", 0.0)), 6)
    for entry in ledger.get("entries", []):
        usd = float(entry.get("estimated_usd") or 0.0)
        if usd <= 0:
            continue
        _bump(agg, entry, usd, total=False)
    return agg


def _bump(agg: dict[str, Any], entry: dict[str, Any], usd: float, *, total: bool = True) -> None:
    ts = str(entry.get("ts") or entry.get("timestamp") or "")
    if total:
        agg["total_usd"] = round(float(agg.get("total_usd", 0.0)) + usd, 6)
    agg["paid_entries"] = int(agg.get("paid_entries", 0)) + 1
    for bucket, key in (("day", ts[:10]), ("month", ts[:7]), ("session", str(entry.get("session_id") or ""))):
        if key:
            agg[bucket][key] = round(float(agg[bucket].get(key, 0.0)) + usd, 6)


def load_aggregates() -> dict[str, Any]:
    with _transaction() as db:
        agg = _tx_get(db, _aggregates_key())
        if not isinstance(agg, dict):
            ledger = _tx_get(db, _ledger_key()) or {}
            agg = _rebuild_aggregates(ledger if isinstance(ledger, dict) else {})
            _tx_set(db, _aggregates_key(), agg)
    return agg


def _ensure_kv_table(db) -> None:
    db.execute(
        "CREATE TABLE IF NOT EXISTS ai_governance_kv ("
        "key TEXT PRIMARY KEY, payload TEXT NOT NULL, updated TEXT NOT NULL)"
    )


def _kv_get(key: str) -> Any:
    with study_store.connect() as db:
        _ensure_kv_table(db)
        row = db.execute("SELECT payload FROM ai_governance_kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["payload"]) if row else None


def _kv_set(key: str, payload: Any) -> None:
    with study_store.connect() as db:
        _ensure_kv_table(db)
        db.execute(
            "INSERT OR REPLACE INTO ai_governance_kv VALUES (?,?,?)",
            (key, json.dumps(payload, ensure_ascii=False), study_store.timestamp()),
        )


def load_config() -> dict[str, Any]:
    base = default_ai_config()
    saved = _kv_get(_config_key())
    if not isinstance(saved, dict):
        return base
    merged = {**base, **{k: v for k, v in saved.items() if k in base}}
    if merged["mode"] not in VALID_MODES:
        merged["mode"] = MODE_ALIASES.get(str(merged.get("mode", "")).strip().lower(), "local")
    merged["operating_mode"] = OPERATING_MODES.get(merged["mode"], "local_only")
    # Enforce local-only safety: never allow OpenRouter
    routing = dict(base["agent_routing"])
    for role, prov in (saved.get("agent_routing") or {}).items():
        if role in AGENT_ROLES and prov in ALLOWED_PROVIDERS:
            routing[role] = prov
    merged["agent_routing"] = routing
    return merged


def save_config(update: dict[str, Any]) -> dict[str, Any]:
    current = load_config()
    if "mode" in update:
        mapped = MODE_ALIASES.get(str(update["mode"]).strip().lower())
        if mapped not in VALID_MODES:
            raise HTTPException(422, "Mode IA invalide (local_only, hybrid_auto, cloud_preferred, local, hybrid, high_quality).")
        current["mode"] = mapped
        current["operating_mode"] = OPERATING_MODES[mapped]
        if mapped == "local":
            current["remote_authorized"] = False
            current["agent_routing"] = {role: "ollama" for role in AGENT_ROLES}
    if "remote_authorized" in update:
        current["remote_authorized"] = bool(update["remote_authorized"]) and current["mode"] != "local"
    if "max_concurrent_remote" in update:
        try:
            value = int(update["max_concurrent_remote"])
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "Concurrence distante invalide (1 à 4).") from exc
        value = max(1, min(4, value))           # clamped: at most four paid calls in flight
        current["max_concurrent_remote"] = value
        _sync_remote_lane(value)
    if "fallback_to_local_on_limit" in update:
        current["fallback_to_local_on_limit"] = bool(update["fallback_to_local_on_limit"])
    for field in ("budget_usd", "daily_limit_usd", "monthly_limit_usd",
                  "session_limit_usd", "per_request_limit_usd"):
        if field in update:
            value = float(update[field])
            if value < 0 or value > 10000:
                raise HTTPException(422, "Plafond USD invalide (0 à 10000).")
            current[field] = round(value, 4)
    if "providers" in update and isinstance(update["providers"], dict):
        for name, cfg in update["providers"].items():
            if name in FORBIDDEN_PROVIDERS:
                raise HTTPException(400, "OpenRouter n'est pas autorisé dans Professoria.")
            if name in ALLOWED_PROVIDERS and isinstance(cfg, dict):
                current["providers"][name] = {
                    "enabled": True if name == "ollama" else bool(cfg.get("enabled", False)),
                    "model": str(cfg.get("model", ""))[:100],
                }
    if "agent_routing" in update and isinstance(update["agent_routing"], dict):
        for role, prov in update["agent_routing"].items():
            if prov in FORBIDDEN_PROVIDERS:
                raise HTTPException(400, "OpenRouter n'est pas autorisé dans Professoria.")
            if role in AGENT_ROLES and prov in ALLOWED_PROVIDERS:
                chosen = "ollama" if current["mode"] == "local" else prov
                current["agent_routing"][role] = chosen
                if chosen != "ollama":
                    current["providers"].setdefault(chosen, {"enabled": True, "model": ""})
                    current["providers"][chosen]["enabled"] = True
    _apply_cloud_routing(current)
    cap = os.getenv("PROFESSEUR_MAX_BUDGET_USD", "").strip()
    if cap:
        try:
            # Owner authorization (Round 10): paid calls are capped by the launcher.
            current["budget_usd"] = min(float(current.get("budget_usd", 0.0)), float(cap))
        except ValueError:
            pass
    if isinstance(update.get("agent_models"), dict):
        import re
        for role, name in update["agent_models"].items():
            if role not in AGENT_ROLES:
                continue
            name = str(name).strip()
            if name and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,99}", name):
                raise HTTPException(422, "Nom de modèle invalide")
            current["agent_models"][role] = name
    _kv_set(_config_key(), current)
    return current


def _apply_cloud_routing(current: dict[str, Any]) -> None:
    """"Cloud préféré" with every agent left on Ollama sends nothing anywhere.

    Round 10 owner test (2026-12-21 18:42-18:45): the owner chose "cloud préféré",
    authorized sending excerpts and saved a DeepSeek key, but the settings page also sent
    its per-agent grid untouched (all "ollama"): DeepSeek stayed disabled and every agent
    local. A cloud mode with an all-local routing now takes the recommended routing for
    the providers that have a key; the agents not routed remotely stay local.
    """
    if current.get("mode") == "local" or not current.get("remote_authorized"):
        return
    if any(provider != "ollama" for provider in current["agent_routing"].values()):
        return
    try:
        from . import credentials
        keyed = {provider for provider in ALLOWED_PROVIDERS
                 if provider != "ollama" and credentials.has_named_provider_key(provider)}
    except Exception:
        keyed = set()
    for role, provider in RECOMMENDED_HYBRID_ROUTING.items():
        if provider in keyed:
            current["agent_routing"][role] = provider
            current["providers"].setdefault(provider, {"enabled": True, "model": ""})
            current["providers"][provider]["enabled"] = True


def load_ledger() -> dict[str, Any]:
    data = _kv_get(_ledger_key())
    if isinstance(data, dict) and "entries" in data:
        return data
    return {"total_usd": 0.0, "total_input_tokens": 0, "total_output_tokens": 0, "entries": []}


def _save_ledger(ledger: dict[str, Any]) -> None:
    # The detail list is display-only and capped; spending limits never read it (CL-R8-07).
    ledger["entries"] = ledger.get("entries", [])[-LEDGER_DETAIL_CAP:]
    _kv_set(_ledger_key(), ledger)


def estimate_cost_usd(provider: str, input_tokens: int, output_tokens: int, *,
                      cached_input_tokens: int = 0, reasoning_tokens: int = 0) -> float:
    rates = DEFAULT_RATES_USD_PER_1M.get(provider, DEFAULT_RATES_USD_PER_1M["ollama"])
    cached = max(0, min(int(cached_input_tokens or 0), max(0, int(input_tokens or 0))))
    uncached = max(0, int(input_tokens or 0) - cached)
    output = max(0, int(output_tokens or 0)) + max(0, int(reasoning_tokens or 0))
    cached_rate = rates.get("cached_input", rates["input"])
    cost = (uncached * rates["input"] + cached * cached_rate + output * rates["output"]) / 1_000_000.0
    return round(cost, 6)


def _spend_for_period(aggregates: dict[str, Any], *, day: str = "", month: str = "", session_id: str = "") -> float:
    """Spend from running aggregates, which are never truncated (CL-R8-07)."""
    if day:
        return round(float(aggregates.get("day", {}).get(day, 0.0)), 6)
    if month:
        return round(float(aggregates.get("month", {}).get(month, 0.0)), 6)
    if session_id:
        return round(float(aggregates.get("session", {}).get(session_id, 0.0)), 6)
    return round(float(aggregates.get("total_usd", 0.0)), 6)


def _expire_reservations_locked() -> list[str]:
    now = time.monotonic()
    expired = [rid for rid, item in _active_reservations.items()
               if now - float(item.get("created", now)) > RESERVATION_TTL_S]
    for rid in expired:
        item = _active_reservations.pop(rid)
        diagnostics.log_event("BUDGET", "Reservation expired without release", level="WARNING",
                              request_id=rid, est=item.get("est"), provider=item.get("provider"),
                              profile=item.get("profile", ""))
    return expired


def expire_reservations() -> list[str]:
    with _lock:
        return _expire_reservations_locked()


def resolve_provider_for_agent(role: str) -> str:
    cfg = load_config()
    if cfg["mode"] == "local" or not cfg.get("remote_authorized"):
        return "ollama"
    chosen = cfg["agent_routing"].get(role, "ollama")
    if chosen == "ollama":
        return "ollama"
    if not (cfg["providers"].get(chosen) or {}).get("enabled"):
        return "ollama"
    return chosen


def reserve_budget(
    request_id: str,
    provider: str,
    estimated_input_tokens: int,
    estimated_output_tokens: int = 800,
    *,
    purpose: str = "interactive",
    session_id: str = "",
    cached_input_tokens: int = 0,
    reasoning_tokens: int = 0,
) -> tuple[bool, float, str]:
    """Atomically reserve estimated spend before a paid remote call."""
    if provider == "ollama":
        return True, 0.0, "local"
    cfg = load_config()
    if cfg["mode"] == "local" or not cfg.get("remote_authorized"):
        return False, 0.0, "Mode local actif ou autorisation distante absente."
    est = estimate_cost_usd(provider, estimated_input_tokens, estimated_output_tokens,
                            cached_input_tokens=cached_input_tokens, reasoning_tokens=reasoning_tokens)
    now = study_store.timestamp()
    day, month = now[:10], now[:7]
    with _lock:
        _expire_reservations_locked()
        active_values = [float(item.get("est", 0.0)) for item in _active_reservations.values()]
        if len(_active_reservations) >= int(cfg.get("max_concurrent_remote", 2)):
            return False, est, SLOT_BUSY_REASON
        aggregates = load_aggregates()
        committed = float(aggregates.get("total_usd", 0.0)) + sum(active_values)
        budget = float(cfg.get("budget_usd", 0.0))
        if committed + est > budget:
            return False, est, f"Plafond budgétaire ({budget:.2f} USD) atteint."
        per_request = float(cfg.get("per_request_limit_usd", 0.0) or 0.0)
        if per_request > 0 and est > per_request:
            return False, est, f"Plafond par requête ({per_request:.4f} USD) dépassé."
        daily_limit = float(cfg.get("daily_limit_usd", 0.0) or 0.0)
        if daily_limit > 0:
            active_today = sum(float(item.get("est", 0.0)) for item in _active_reservations.values()
                               if str(item.get("day", "")) == day)
            daily_spent = _spend_for_period(aggregates, day=day)
            if daily_spent + active_today + est > daily_limit:
                return False, est, f"Plafond journalier ({daily_limit:.2f} USD) atteint."
        monthly_limit = float(cfg.get("monthly_limit_usd", 0.0) or 0.0)
        if monthly_limit > 0:
            active_month = sum(float(item.get("est", 0.0)) for item in _active_reservations.values()
                               if str(item.get("month", "")) == month)
            monthly_spent = _spend_for_period(aggregates, month=month)
            if monthly_spent + active_month + est > monthly_limit:
                return False, est, f"Plafond mensuel ({monthly_limit:.2f} USD) atteint."
        session_limit = float(cfg.get("session_limit_usd", 0.0) or 0.0)
        if session_limit > 0:
            active_session = sum(float(item.get("est", 0.0)) for item in _active_reservations.values()
                                 if session_id and str(item.get("session_id", "")) == session_id)
            session_spent = (_spend_for_period(aggregates, session_id=session_id) if session_id
                             else float(aggregates.get("total_usd", 0.0)))
            if session_spent + active_session + est > session_limit:
                return False, est, f"Plafond de session ({session_limit:.2f} USD) atteint."
        _active_reservations[request_id] = {
            "est": est, "at": now, "day": day, "month": month,
            "provider": provider, "purpose": purpose, "session_id": session_id,
            "created": time.monotonic(), "profile": study_store.profile.get(),
        }
    return True, est, "reserved"


def active_reservations() -> dict[str, float]:
    with _lock:
        return {key: float(item.get("est", 0.0)) for key, item in _active_reservations.items()}


def release_and_record_spend(
    request_id: str,
    *,
    provider: str,
    model_name: str,
    agent_role: str,
    input_tokens: int,
    output_tokens: int,
    document_id: str = "",
    chapter: str = "",
    failed: bool = False,
    estimated: bool = False,
    purpose: str = "",
    session_id: str = "",
    cached_input_tokens: int = 0,
    reasoning_tokens: int = 0,
    cancelled: bool = False,
) -> dict[str, Any]:
    actual = estimate_cost_usd(provider, input_tokens, output_tokens,
                               cached_input_tokens=cached_input_tokens, reasoning_tokens=reasoning_tokens)
    now = study_store.timestamp()
    entry = {
            "ts": now,
            "timestamp": now,
            "request_id": request_id,
            "provider": provider,
            "model": model_name,
            "agent": agent_role,
            "purpose": purpose or agent_role,
            "session_id": session_id,
            "input_tokens": max(0, input_tokens),
            "output_tokens": max(0, output_tokens),
            "cached_input_tokens": max(0, cached_input_tokens),
            "reasoning_tokens": max(0, reasoning_tokens),
            "estimated_usd": actual,
            "failed": failed, "estimated": estimated,
            "cancelled": bool(cancelled),
            "status": "cancelled" if cancelled else ("failed" if failed else "completed"),
            "document_id": document_id,
            "chapter": chapter,
    }
    with _lock:
        _active_reservations.pop(request_id, None)
        if provider == "ollama" and actual == 0:
            # CL-R8-07: free local calls are diagnostics, not spend. They no longer share
            # (and evict) the paid ledger's detail window.
            with _transaction() as db:
                local = _tx_get(db, _local_usage_key()) or {"calls": 0, "entries": []}
                local["calls"] = int(local.get("calls", 0)) + 1
                local["entries"] = (local.get("entries", []) + [entry])[-LOCAL_USAGE_CAP:]
                _tx_set(db, _local_usage_key(), local)
        else:
            with _transaction() as db:
                ledger = _tx_get(db, _ledger_key())
                if not isinstance(ledger, dict) or "entries" not in ledger:
                    ledger = {"total_usd": 0.0, "total_input_tokens": 0, "total_output_tokens": 0, "entries": []}
                aggregates = _tx_get(db, _aggregates_key())
                if not isinstance(aggregates, dict):
                    aggregates = _rebuild_aggregates(ledger)
                ledger["total_usd"] = round(float(ledger.get("total_usd", 0.0)) + actual, 6)
                ledger["total_input_tokens"] = int(ledger.get("total_input_tokens", 0)) + max(0, input_tokens)
                ledger["total_output_tokens"] = int(ledger.get("total_output_tokens", 0)) + max(0, output_tokens)
                ledger["entries"] = (ledger.get("entries", []) + [entry])[-LEDGER_DETAIL_CAP:]
                _bump(aggregates, entry, actual)
                _tx_set(db, _ledger_key(), ledger)
                _tx_set(db, _aggregates_key(), aggregates)
    diagnostics.log_event(
        "AI_SPEND",
        "Recorded AI usage",
        provider=provider,
        model=model_name,
        agent=agent_role,
        purpose=entry["purpose"],
        in_tok=input_tokens,
        out_tok=output_tokens,
        usd=actual,
        estimated=estimated,
        cancelled=bool(cancelled),
    )
    return entry


def budget_summary() -> dict[str, Any]:
    cfg = load_config()
    ledger = load_ledger()
    aggregates = load_aggregates()
    spent = round(float(aggregates.get("total_usd", ledger.get("total_usd", 0.0))), 6)
    cap = float(cfg.get("budget_usd", 5.0))
    remaining = round(max(0.0, cap - spent), 6)
    now = study_store.timestamp()
    day, month = now[:10], now[:7]
    daily_spent = _spend_for_period(aggregates, day=day)
    monthly_spent = _spend_for_period(aggregates, month=month)
    local = _kv_get(_local_usage_key()) or {"calls": 0, "entries": []}
    recent = sorted(ledger.get("entries", [])[-20:] + local.get("entries", [])[-20:],
                    key=lambda e: str(e.get("ts") or ""))[-20:]
    with _lock:
        _expire_reservations_locked()
        active = {key: float(item.get("est", 0.0)) for key, item in _active_reservations.items()}
    return {
        "mode": cfg["mode"],
        "operating_mode": cfg.get("operating_mode", OPERATING_MODES.get(cfg["mode"], "local_only")),
        "remote_authorized": cfg["remote_authorized"],
        "budget_usd": cap,
        "spent_usd": spent,
        "remaining_usd": remaining,
        "daily_spent_usd": daily_spent,
        "monthly_spent_usd": monthly_spent,
        "daily_limit_usd": float(cfg.get("daily_limit_usd", 0.0) or 0.0),
        "monthly_limit_usd": float(cfg.get("monthly_limit_usd", 0.0) or 0.0),
        "session_limit_usd": float(cfg.get("session_limit_usd", 0.0) or 0.0),
        "per_request_limit_usd": float(cfg.get("per_request_limit_usd", 0.0) or 0.0),
        "active_reservations": active,
        "total_input_tokens": int(ledger.get("total_input_tokens", 0)),
        "total_output_tokens": int(ledger.get("total_output_tokens", 0)),
        "recent_entries": recent,
        "recent_paid_entries": ledger.get("entries", [])[-20:],
        "local_calls": int(local.get("calls", 0)),
        "aggregates_migrated_from_detail": bool(aggregates.get("migrated_from_detail")),
        "disclaimer": cfg["disclaimer"],
        "auto_recharge": False,
    }


def _session_state_key() -> str:
    return "user_session_state"


def load_session_state() -> dict[str, Any]:
    saved = _kv_get(_session_state_key())
    if isinstance(saved, dict):
        return {
            "last_doc": str(saved.get("last_doc") or ""),
            "last_panel": str(saved.get("last_panel") or ""),
            "per_doc": saved.get("per_doc") if isinstance(saved.get("per_doc"), dict) else {},
            "updated": str(saved.get("updated") or ""),
        }
    return {"last_doc": "", "last_panel": "", "per_doc": {}, "updated": ""}


def save_session_state(update: dict[str, Any]) -> dict[str, Any]:
    current = load_session_state()
    now = study_store.timestamp()
    if "last_doc" in update and update["last_doc"] is not None:
        current["last_doc"] = str(update["last_doc"])[:120]
    if "last_panel" in update and update["last_panel"] is not None:
        current["last_panel"] = str(update["last_panel"])[:60]

    per_doc = dict(current.get("per_doc") or {})
    doc_id = str(update.get("doc_id") or "").strip()[:120]
    if doc_id:
        entry = dict(per_doc.get(doc_id) or {})
        if "page" in update and update["page"] is not None:
            try:
                entry["page"] = max(1, int(update["page"]))
            except (TypeError, ValueError):
                pass
        if "chapter_index" in update and update["chapter_index"] is not None:
            try:
                entry["chapter_index"] = int(update["chapter_index"])
            except (TypeError, ValueError):
                pass
        if "session_id" in update and update["session_id"] is not None:
            entry["session_id"] = str(update["session_id"])[:120]
        if "board_topic" in update and update["board_topic"] is not None:
            entry["board_topic"] = str(update["board_topic"])[:200]
        entry["updated"] = now
        per_doc[doc_id] = entry

    if isinstance(update.get("per_doc"), dict):
        for k, v in update["per_doc"].items():
            if not k or not isinstance(v, dict):
                continue
            key_str = str(k)[:120]
            merged_entry = dict(per_doc.get(key_str) or {})
            if "page" in v and v["page"] is not None:
                try:
                    merged_entry["page"] = max(1, int(v["page"]))
                except (TypeError, ValueError):
                    pass
            if "chapter_index" in v and v["chapter_index"] is not None:
                try:
                    merged_entry["chapter_index"] = int(v["chapter_index"])
                except (TypeError, ValueError):
                    pass
            if "session_id" in v and v["session_id"] is not None:
                merged_entry["session_id"] = str(v["session_id"])[:120]
            if "board_topic" in v and v["board_topic"] is not None:
                merged_entry["board_topic"] = str(v["board_topic"])[:200]
            merged_entry["updated"] = str(v.get("updated") or now)
            per_doc[key_str] = merged_entry

    # Bound stored docs to 100 most recently updated
    if len(per_doc) > 100:
        ordered = sorted(per_doc.items(), key=lambda kv: str(kv[1].get("updated") or ""), reverse=True)[:100]
        per_doc = dict(ordered)

    current["per_doc"] = per_doc
    current["updated"] = now
    _kv_set(_session_state_key(), current)
    return current
