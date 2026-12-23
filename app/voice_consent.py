"""Per-profile trusted consent for external voice processing (AUD-CGPT-05).

Consent is stored server-side in the profile SQLite database and can only be granted
or revoked through the application settings endpoint. Request payload fields or the
generic remote-LLM consent header never authorize external voice by themselves.
"""
from __future__ import annotations

import json

from fastapi import HTTPException

from . import model, study_store

EXTERNAL_VOICE_PROVIDERS = ("edge", "gemini", "openai", "elevenlabs")
_KEY = "external_voice_consent"


def _default():
    return {"granted": False, "providers": [], "scope": "external_voice", "updated": None}


def _ensure_table(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS voice_consent_prefs ("
        "key TEXT PRIMARY KEY, payload TEXT NOT NULL, updated TEXT NOT NULL)"
    )


def load_consent() -> dict:
    """Load the current profile consent; any missing/invalid state fails closed."""
    try:
        with study_store.connect() as db:
            _ensure_table(db)
            row = db.execute("SELECT payload, updated FROM voice_consent_prefs WHERE key=?", (_KEY,)).fetchone()
        if not row:
            return _default()
        payload = json.loads(row["payload"])
        if not isinstance(payload, dict) or payload.get("granted") is not True:
            return _default()
        raw = payload.get("providers")
        if not isinstance(raw, list):
            return _default()
        providers = []
        for item in raw:
            if not isinstance(item, str) or item not in EXTERNAL_VOICE_PROVIDERS or item in providers:
                return _default()
            providers.append(item)
        if not providers:
            return _default()
        return {"granted": True, "providers": sorted(providers), "scope": "external_voice",
                "updated": row["updated"]}
    except Exception:
        return _default()


def save_consent(consent, providers=None) -> dict:
    """Persist an explicit per-profile grant or revocation."""
    if not isinstance(consent, bool):
        raise HTTPException(422, "Valeur de consentement vocal invalide.")
    if consent:
        if providers is None:
            providers = list(EXTERNAL_VOICE_PROVIDERS)
        if not isinstance(providers, list) or not all(isinstance(item, str) for item in providers):
            raise HTTPException(422, "Périmètre de consentement vocal invalide.")
        normalized = []
        for item in providers:
            name = item.strip().casefold()
            if name not in EXTERNAL_VOICE_PROVIDERS:
                raise HTTPException(422, "Fournisseur vocal externe inconnu.")
            if name not in normalized:
                normalized.append(name)
        if not normalized:
            raise HTTPException(422, "Périmètre de consentement vocal vide.")
        payload = {"granted": True, "providers": sorted(normalized)}
    else:
        payload = {"granted": False, "providers": []}
    with study_store.connect() as db:
        _ensure_table(db)
        db.execute("INSERT OR REPLACE INTO voice_consent_prefs VALUES (?,?,?)",
                   (_KEY, json.dumps(payload, ensure_ascii=False), study_store.timestamp()))
    return load_consent()


def is_authorized(provider: str) -> bool:
    status = load_consent()
    name = str(provider or "").strip().casefold()
    return bool(status["granted"] and name in status["providers"])


def require_external_voice_consent(q, provider: str) -> None:
    """Fail-closed authorization boundary immediately before any outbound voice call."""
    if provider not in EXTERNAL_VOICE_PROVIDERS:
        raise HTTPException(403, "Ce fournisseur vocal externe n’est pas autorisé.")
    if q is not None and bool(getattr(q, "local_only", False)):
        raise HTTPException(403, "La voix strictement locale est activée : aucun envoi externe n’est autorisé.")
    if model.remote_consent_state.get() == "denied":
        raise HTTPException(403, "Consentement distant refusé : aucun envoi vocal externe n’est autorisé.")
    if not is_authorized(provider):
        raise HTTPException(
            403,
            "Consentement explicite requis dans les paramètres pour envoyer le texte à une voix externe "
            f"({provider}).",
        )
