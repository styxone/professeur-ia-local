import os

import pytest
from fastapi.testclient import TestClient

from app import credentials, model
from app.main import app


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows DPAPI")
def test_gemini_key_is_encrypted_and_scoped_to_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(model, "tags", lambda: [])
    verifications = []
    def verify(url, **kwargs):
        verifications.append(url)
        return {"models": []}
    monkeypatch.setattr(model, "call", verify)
    key = "fixture.key~for+test/only="
    first = "a" * 32
    second = "b" * 32
    with TestClient(app, base_url="http://localhost") as c:
        profile = {"X-Study-Profile": first}
        result = c.post("/settings/gemini-key", headers=profile, json={"key": key})
        assert result.status_code == 200 and key not in result.text
        assert len(verifications) == 1 and "/v1beta/models" in verifications[0]
        encrypted = (tmp_path / "ProfesseurIA" / "credentials" / (first + ".dpapi")).read_bytes()
        assert key.encode() not in encrypted
        assert credentials.protect(encrypted, decrypt=True).decode() == key
        settings = c.get("/settings", headers=profile)
        assert settings.json()["online"]["gemini"] and key not in settings.text
        assert not c.get("/settings", headers={"X-Study-Profile": second}).json()["online"]["gemini"]
        invalid = c.post("/settings/gemini-key", headers=profile, json={"key": {"bad": key}})
        assert invalid.status_code == 422 and key not in invalid.text
