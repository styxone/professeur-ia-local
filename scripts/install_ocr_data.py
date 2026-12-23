"""Provision the pinned Tesseract language data into <app>/.models/tessdata (R8C-NEW-07).

Image-only PDFs need fra+eng traineddata. Before this script the installer never placed
them: OCR only worked when a `tessdata` folder happened to sit next to the workspace, so a
clean installation (or any copy elsewhere) refused scanned courses with HTTP 422.

Usage: python scripts/install_ocr_data.py [--cache DIR ...] [--check] [--json]
Sources, in order: --cache dirs, %PROFESSORIA_TESSDATA_CACHE%, the nearest `tessdata`
folder above the app, ~/tessdata. Every file is copied only when its size and SHA256 match
the manifest; nothing is downloaded. Exit: 0 ready, 2 refused (hash mismatch), 3 missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "ocr" / "tessdata-manifest.json"


def load_manifest(path: Path = MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def default_caches(root: Path = ROOT) -> list[Path]:
    caches = []
    if os.getenv("PROFESSORIA_TESSDATA_CACHE"):
        caches.append(Path(os.environ["PROFESSORIA_TESSDATA_CACHE"]))
    caches.extend(parent / "tessdata" for parent in root.parents)
    caches.append(Path.home() / "tessdata")
    return caches


def verified(path: Path, entry: dict) -> bool:
    return path.is_file() and path.stat().st_size == entry["bytes"] and sha256(path) == entry["sha256"]


def install(root: Path = ROOT, caches: list[Path] | None = None, *, check: bool = False) -> dict:
    manifest = load_manifest(root / "ocr" / "tessdata-manifest.json")
    target = root / manifest["install_dir"]
    caches = caches if caches is not None else default_caches(root)
    rows, refused, missing = [], [], []
    for entry in manifest["files"]:
        destination = target / entry["file"]
        if verified(destination, entry):
            rows.append({"file": entry["file"], "state": "verified", "source": str(destination)})
            continue
        if check:
            missing.append(entry["file"])
            rows.append({"file": entry["file"], "state": "missing"})
            continue
        source, mismatch = None, False
        for cache in caches:
            candidate = cache / entry["file"]
            if not candidate.is_file():
                continue
            if verified(candidate, entry):
                source = candidate
                break
            mismatch = True
        if source is None:
            (refused if mismatch else missing).append(entry["file"])
            rows.append({"file": entry["file"], "state": "refused" if mismatch else "missing"})
            continue
        target.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(".part")
        shutil.copyfile(source, temporary)
        if not verified(temporary, entry):
            temporary.unlink(missing_ok=True)
            refused.append(entry["file"])
            rows.append({"file": entry["file"], "state": "refused"})
            continue
        os.replace(temporary, destination)
        rows.append({"file": entry["file"], "state": "installed", "source": str(source)})
    return {"target": str(target), "files": rows, "refused": refused, "missing": missing,
            "ok": not refused and not missing}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = install(caches=[Path(item) for item in args.cache] if args.cache else None, check=args.check)
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for row in report["files"]:
            print(f"{row['state']:>9}  {row['file']}")
        print("OCR DATA READY" if report["ok"] else "OCR DATA NOT READY")
    if report["refused"]:
        return 2
    return 0 if report["ok"] else 3


if __name__ == "__main__":
    sys.exit(main())
