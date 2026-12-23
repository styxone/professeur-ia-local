"""R8-L1-CLOSURE — CL-R8-01 / CL-R8-23 / CL-R8-24: pinned, verified Piper provisioning."""
import hashlib
import io
import json
import re
import wave
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import media, voice_assets

ROOT = Path(__file__).resolve().parents[1]


def _fake_manifest(tmp_path, payloads):
    models = []
    for name, data in payloads.items():
        models.append({"file": name, "language": "fr", "size": len(data),
                       "sha256": hashlib.sha256(data).hexdigest(), "url": ""})
    return {"package": {"name": "piper-tts", "version": "1.9.1", "wheel": "w.whl",
                        "wheel_sha256": hashlib.sha256(b"wheel").hexdigest()}, "models": models}


def test_manifest_pins_every_shipped_model():
    manifest = voice_assets.load_manifest()
    files = {item["file"] for item in manifest["models"]}
    assert files == {"fr_FR-siwis-medium.onnx", "fr_FR-siwis-medium.onnx.json",
                     "en_US-lessac-medium.onnx", "en_US-lessac-medium.onnx.json"}
    revision = manifest["source"]["revision"]
    for item in manifest["models"]:
        assert re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
        assert item["size"] > 0
        assert f"/resolve/{revision}/" in item["url"]      # pinned revision, never a moving tag
    assert manifest["package"]["requirement"] == "piper-tts==1.9.1"
    assert "piper-tts==1.9.1" in (ROOT / "requirements-voice.txt").read_text(encoding="utf-8")


def test_install_from_offline_cache_is_idempotent(tmp_path):
    payloads = {"a.onnx": b"model-a" * 100, "a.onnx.json": b"{}"}
    manifest = _fake_manifest(tmp_path, payloads)
    cache = tmp_path / "cache"
    cache.mkdir()
    for name, data in payloads.items():
        (cache / name).write_bytes(data)
    target = tmp_path / "models"
    first = voice_assets.install_models(cache_dirs=[cache], models_dir=target, manifest=manifest, log=lambda *_: None)
    assert first["ok"] and sorted(first["installed"]) == ["a.onnx", "a.onnx.json"]
    second = voice_assets.install_models(cache_dirs=[cache], models_dir=target, manifest=manifest, log=lambda *_: None)
    assert second["ok"] and not second["installed"] and sorted(second["already"]) == ["a.onnx", "a.onnx.json"]
    assert all(row["state"] == "verified" for row in voice_assets.model_state(target, manifest))


def test_tampered_cache_file_is_refused(tmp_path):
    payloads = {"a.onnx": b"model-a" * 100}
    manifest = _fake_manifest(tmp_path, payloads)
    cache = tmp_path / "cache"
    cache.mkdir()
    tampered = bytearray(payloads["a.onnx"])
    tampered[10] ^= 0x01                                    # one byte changed
    (cache / "a.onnx").write_bytes(bytes(tampered))
    target = tmp_path / "models"
    report = voice_assets.install_models(cache_dirs=[cache], models_dir=target, manifest=manifest, log=lambda *_: None)
    assert report["refused"] == ["a.onnx"] and not report["ok"]
    assert not (target / "a.onnx").exists() and not (target / "a.onnx.part").exists()


def test_installed_file_corrupted_later_is_detected_and_replaced(tmp_path):
    payloads = {"a.onnx": b"model-a" * 100}
    manifest = _fake_manifest(tmp_path, payloads)
    target = tmp_path / "models"
    target.mkdir()
    (target / "a.onnx").write_bytes(b"X" * len(payloads["a.onnx"]))   # same size, wrong content
    assert voice_assets.model_state(target, manifest)[0]["state"] == "hash_mismatch"
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.onnx").write_bytes(payloads["a.onnx"])
    report = voice_assets.install_models(cache_dirs=[cache], models_dir=target, manifest=manifest, log=lambda *_: None)
    assert report["installed"] == ["a.onnx"]
    assert (target / "a.onnx.rejected").exists()           # evidence kept, never silently deleted
    assert voice_assets.model_state(target, manifest)[0]["state"] == "verified"


def test_missing_assets_without_cache_or_download_are_reported_not_skipped(tmp_path):
    manifest = _fake_manifest(tmp_path, {"a.onnx": b"x"})
    report = voice_assets.install_models(cache_dirs=[], allow_download=False, models_dir=tmp_path / "m",
                                         manifest=manifest, log=lambda *_: None)
    assert report["unavailable"] == ["a.onnx"] and not report["ok"]


def test_wheel_is_accepted_only_with_matching_hash(tmp_path):
    manifest = _fake_manifest(tmp_path, {})
    (tmp_path / "wheels").mkdir()
    (tmp_path / "wheels" / "w.whl").write_bytes(b"wheel")
    assert voice_assets.wheel_for_offline_install([tmp_path], manifest) == tmp_path / "wheels" / "w.whl"
    (tmp_path / "wheels" / "w.whl").write_bytes(b"wheel-tampered")
    assert voice_assets.wheel_for_offline_install([tmp_path], manifest) is None


def test_unverified_pinned_model_is_not_offered_and_fails_with_clear_detail(monkeypatch):
    real = voice_assets.provisioning_status

    def corrupt(*, refresh=False):
        status = real(refresh=refresh)
        status = dict(status)
        status["models"] = [dict(row, state="hash_mismatch") for row in status["models"]]
        status["ok"], status["reason"] = False, "piper_models_unverified"
        return status

    monkeypatch.setattr(voice_assets, "provisioning_status", corrupt)
    assert "Piper Siwis" not in {row["name"] for row in media.piper_voices()}
    assert media._piper_en_available() is False
    with pytest.raises(HTTPException) as caught:
        media.synthesize("speak", "fr", "Bonjour.", "Piper Siwis", 1.0)
    assert caught.value.status_code == 503
    assert "install_voices" in caught.value.detail and "piper_models_unverified" in caught.value.detail


def test_health_reports_local_voice_provisioning():
    from fastapi.testclient import TestClient
    from app.main import app

    body = TestClient(app, base_url="http://127.0.0.1").get("/health").json()
    assert body["status"] == "ok"
    assert set(body["local_voices"]) == {"ok", "reason", "languages"}


def test_piper_pace_table_is_live_and_capped():
    assert media.effective_piper_pace("Piper Siwis") == media.PIPER_PACE_CEILING
    assert media.effective_piper_pace("unknown") == 1.04


def test_piper_slots_allow_concurrent_syntheses_per_model():
    slot = media.piper_slot("fr_FR-siwis-medium")
    assert slot is media.piper_slot("fr_FR-siwis-medium")
    assert slot.acquire(blocking=False) and slot.acquire(blocking=False)
    assert not slot.acquire(blocking=False)               # bounded at two
    slot.release()
    slot.release()


def test_real_english_lessac_voice_is_not_silent(piper_ready):
    audio = media.synthesize("speak", "en", "Compliance policies check device updates.", "", 1.0)
    with wave.open(io.BytesIO(audio)) as stream:
        frames = stream.readframes(stream.getnframes())
    peak = max(abs(int.from_bytes(frames[i:i + 2], "little", signed=True))
               for i in range(0, min(len(frames), 200000), 2))
    assert peak > 200
