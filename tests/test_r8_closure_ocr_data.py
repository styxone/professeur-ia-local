"""R8C-NEW-07: the installer provisions pinned OCR language data into the app."""
import hashlib
import json
import shutil
from pathlib import Path

from scripts import install_ocr_data as ocr

REPO = Path(__file__).resolve().parents[1]


def _fake_app(tmp_path, payloads):
    app = tmp_path / "app-root"
    (app / "ocr").mkdir(parents=True)
    manifest = {"install_dir": ".models/tessdata", "files": [
        {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in payloads.items()]}
    (app / "ocr" / "tessdata-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return app


def test_manifest_pins_french_and_english():
    manifest = ocr.load_manifest()
    files = {row["file"]: row for row in manifest["files"]}
    assert set(files) == {"fra.traineddata", "eng.traineddata"}
    assert all(len(row["sha256"]) == 64 and row["bytes"] > 0 for row in files.values())


def test_verified_cache_is_installed_and_detected_by_ocr_configuration(tmp_path):
    payloads = {"fra.traineddata": b"fra-data", "eng.traineddata": b"eng-data"}
    app = _fake_app(tmp_path, payloads)
    cache = tmp_path / "cache"
    cache.mkdir()
    for name, data in payloads.items():
        (cache / name).write_bytes(data)
    report = ocr.install(app, [cache])
    assert report["ok"], report
    assert ocr.install(app, [], check=True)["ok"]
    assert (app / ".models" / "tessdata" / "fra.traineddata").read_bytes() == b"fra-data"


def test_tampered_cache_is_refused_and_nothing_installed(tmp_path):
    app = _fake_app(tmp_path, {"fra.traineddata": b"fra-data"})
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "fra.traineddata").write_bytes(b"tampered")
    report = ocr.install(app, [cache])
    assert report["refused"] == ["fra.traineddata"] and not report["ok"]
    assert not (app / ".models" / "tessdata" / "fra.traineddata").exists()
    assert not list((app / ".models").rglob("*.part")) if (app / ".models").exists() else True


def test_missing_data_is_reported_not_silently_accepted(tmp_path):
    app = _fake_app(tmp_path, {"fra.traineddata": b"fra-data"})
    report = ocr.install(app, [tmp_path / "nowhere"])
    assert report["missing"] == ["fra.traineddata"] and not report["ok"]


def test_installer_runs_ocr_provisioning_unless_disabled():
    script = (REPO / "install.ps1").read_text(encoding="utf-8")
    assert "scripts/install_ocr_data.py" in script and "-not $NoOcr" in script
