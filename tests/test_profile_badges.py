"""Tests for Microsoft Learn & Google public profile badge sync + SSRF allowlist."""
import json

from fastapi.testclient import TestClient

from app import main, profile_badges, storage


def test_microsoft_learn_and_google_profile_sync_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "study.db")

    def fake_fetch(url, allowed_hosts, **kwargs):
        if "/api/profiles/alice-dev" in url:
            return json.dumps({"userId": "u-123", "displayName": "Alice Dev", "isPrivate": False}), "application/json"
        if "/api/achievements/xp/u-123" in url:
            return json.dumps({"totalPoints": 14800, "level": {"levelNumber": 7}}), "application/json"
        if "/api/achievements/user/u-123" in url:
            return json.dumps({
                "achievements": [
                    {
                        "title": "Décrire le cloud computing",
                        "typeId": "learn.azure.cloud",
                        "category": "Module",
                        "grantedOn": "2026-11-20T00:00:00Z",
                    }
                ]
            }), "application/json"
        if "/api/profiles/transcript/share/share999" in url:
            return json.dumps({
                "certificationData": {
                    "activeCertifications": [
                        {"name": "Microsoft Certified: Azure Fundamentals", "dateEarned": "2026-11-25"}
                    ]
                }
            }), "application/json"
        if "credly.com/users/alice-cloud/badges.json" in url:
            return json.dumps({
                "data": [
                    {
                        "id": "b-1",
                        "issued_at_date": "2026-11-28",
                        "badge_template": {
                            "name": "Google Cloud Associate Cloud Engineer Certification",
                            "issuer": {"entities": [{"entity": {"name": "Google Cloud"}}]},
                        },
                    }
                ]
            }), "application/json"
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(profile_badges, "_fetch_allowed", fake_fetch)
    client = TestClient(main.app, base_url="http://127.0.0.1:8000")

    # Reject disallowed hosts (SSRF protection)
    bad = client.post("/profiles/google/sync", json={"profile_url": "https://evil.example.com/profile"})
    assert bad.status_code == 400

    # Sync Microsoft Learn profile + transcript
    ms_resp = client.post(
        "/profiles/microsoft/sync",
        json={
            "profile_url": "https://learn.microsoft.com/fr-fr/users/alice-dev",
            "transcript_url": "https://learn.microsoft.com/fr-fr/users/alice-dev/transcript/share999",
            "language": "fr",
        },
    )
    assert ms_resp.status_code == 200
    ms = ms_resp.json()["microsoft"]
    assert ms["display_name"] == "Alice Dev"
    assert ms["level"] == 7
    assert ms["xp"] == 14800
    assert ms["badge_count"] == 1
    assert ms["certification_count"] == 1
    assert "learn.azure.cloud" in ms["completed_uids"]

    # Sync Google/Credly profile
    gg_resp = client.post(
        "/profiles/google/sync",
        json={"profile_url": "https://www.credly.com/users/alice-cloud"},
    )
    assert gg_resp.status_code == 200
    gg = gg_resp.json()["google"]
    assert gg["badge_count"] == 1
    assert gg["certification_count"] == 1

    # Persisted on GET /profiles/badges
    saved = client.get("/profiles/badges").json()
    assert saved["microsoft"]["connected"] is True
    assert saved["google"]["connected"] is True

    # Disconnect works cleanly
    assert client.delete("/profiles/microsoft").status_code == 200
    assert client.delete("/profiles/google").status_code == 200
    after = client.get("/profiles/badges").json()
    assert after["microsoft"] is None and after["google"] is None
