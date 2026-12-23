"""Pinned provisioning of the local Piper runtime and voice models (CL-R8-01).

The repository declares every local voice artefact in `voices/piper-manifest.json`
(package version, model files, sizes, SHA256, pinned upstream revision, licence).
This module verifies the installed state and installs missing or corrupt models
from an offline cache (or, only when explicitly allowed, from the pinned URL).
A file whose SHA256 differs from the manifest is never used: it is refused and
reported, so a tampered or truncated model fails closed instead of speaking.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import threading
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "voices" / "piper-manifest.json"
MODELS_DIR = ROOT / ".models" / "piper"
CACHE_ENV = "PROFESSORIA_VOICE_CACHE"

_hash_cache: dict[tuple[str, int, int], str] = {}
_hash_lock = threading.Lock()
_status_cache: dict[str, Any] | None = None
_status_lock = threading.Lock()


def load_manifest(path: Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or MANIFEST_PATH).read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    """SHA256 of a file, memoised on (path, size, mtime) so a process hashes each model once."""
    path = Path(path)
    stat = path.stat()
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    with _hash_lock:
        cached = _hash_cache.get(key)
    if cached:
        return cached
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    value = digest.hexdigest()
    with _hash_lock:
        _hash_cache[key] = value
    return value


def package_state(manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    manifest = manifest or load_manifest()
    wanted = manifest["package"]["version"]
    if importlib.util.find_spec("piper") is None:
        return {"ok": False, "reason": "piper_package_missing", "wanted": wanted, "installed": ""}
    try:
        installed = importlib.metadata.version(manifest["package"]["name"])
    except importlib.metadata.PackageNotFoundError:
        installed = ""
    if installed != wanted:
        return {"ok": False, "reason": "piper_package_version_mismatch", "wanted": wanted, "installed": installed}
    return {"ok": True, "reason": "", "wanted": wanted, "installed": installed}


def model_state(models_dir: Path | None = None, manifest: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    manifest = manifest or load_manifest()
    folder = Path(models_dir or MODELS_DIR)
    rows = []
    for item in manifest["models"]:
        target = folder / item["file"]
        if not target.is_file():
            rows.append({"file": item["file"], "language": item.get("language", ""), "state": "missing"})
            continue
        if target.stat().st_size != int(item["size"]):
            rows.append({"file": item["file"], "language": item.get("language", ""), "state": "size_mismatch"})
            continue
        state = "verified" if sha256_file(target) == item["sha256"] else "hash_mismatch"
        rows.append({"file": item["file"], "language": item.get("language", ""), "state": state})
    return rows


def provisioning_status(*, refresh: bool = False) -> dict[str, Any]:
    """Verified state of the local voice runtime; cached once per process (cheap after the first call)."""
    global _status_cache
    with _status_lock:
        if _status_cache is not None and not refresh:
            return dict(_status_cache)
    manifest = load_manifest()
    package = package_state(manifest)
    models = model_state(manifest=manifest)
    bad = [row for row in models if row["state"] != "verified"]
    languages = {}
    for row in models:
        lang = row["language"]
        languages[lang] = languages.get(lang, True) and row["state"] == "verified" and package["ok"]
    reason = package["reason"] or ("piper_models_unverified" if bad else "")
    status = {"ok": package["ok"] and not bad, "reason": reason, "package": package,
              "models": models, "languages": languages, "manifest": str(MANIFEST_PATH.name)}
    with _status_lock:
        _status_cache = dict(status)
    return status


def language_ready(language: str) -> bool:
    status = provisioning_status()
    return bool(status["languages"].get(str(language or "fr")[:2].lower(), False))


def reset_status_cache() -> None:
    global _status_cache
    with _status_lock:
        _status_cache = None


def default_cache_dirs() -> list[Path]:
    dirs = []
    env = os.getenv(CACHE_ENV, "").strip()
    if env:
        dirs.extend(Path(part) for part in env.split(os.pathsep) if part.strip())
    # Shared offline cache next to the candidate workspaces (work\voice-cache).
    for parent in ROOT.parents:
        candidate = parent / "voice-cache"
        if candidate.is_dir():
            dirs.append(candidate)
            break
    return dirs


def _cache_hit(cache_dirs: list[Path], file_name: str) -> Path | None:
    for base in cache_dirs:
        for candidate in (base / file_name, base / "piper" / file_name):
            if candidate.is_file():
                return candidate
    return None


def install_models(*, cache_dirs: list[Path] | None = None, allow_download: bool = False,
                   models_dir: Path | None = None, manifest: dict[str, Any] | None = None,
                   log=print) -> dict[str, Any]:
    """Idempotently place every manifest model in `.models/piper`, verifying SHA256.

    Order: already verified -> offline cache -> pinned URL (only with allow_download).
    Never overwrites a verified file, never keeps an unverified one.
    """
    manifest = manifest or load_manifest()
    folder = Path(models_dir or MODELS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    caches = list(cache_dirs if cache_dirs is not None else default_cache_dirs())
    report = {"installed": [], "already": [], "refused": [], "unavailable": []}
    for item in manifest["models"]:
        dest = folder / item["file"]
        if dest.is_file() and dest.stat().st_size == int(item["size"]) and sha256_file(dest) == item["sha256"]:
            report["already"].append(item["file"])
            continue
        tmp = dest.with_name(dest.name + ".part")
        tmp.unlink(missing_ok=True)
        source = _cache_hit(caches, item["file"])
        try:
            if source is not None:
                shutil.copyfile(source, tmp)
                origin = f"cache:{source}"
            elif allow_download and item.get("url"):
                urllib.request.urlretrieve(item["url"], tmp)  # noqa: S310 - pinned https URL from manifest
                origin = "download"
            else:
                report["unavailable"].append(item["file"])
                log(f"UNAVAILABLE {item['file']}: no offline cache and download not allowed")
                continue
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            report["unavailable"].append(item["file"])
            log(f"UNAVAILABLE {item['file']}: {exc}")
            continue
        if sha256_file(tmp) != item["sha256"]:
            tmp.unlink(missing_ok=True)
            report["refused"].append(item["file"])
            log(f"REFUSED {item['file']}: SHA256 mismatch from {origin}")
            continue
        if dest.exists():
            # Keep the rejected file for inspection instead of deleting evidence.
            dest.replace(dest.with_name(dest.name + ".rejected"))
        tmp.replace(dest)
        report["installed"].append(item["file"])
        log(f"INSTALLED {item['file']} ({origin})")
    reset_status_cache()
    report["ok"] = not report["refused"] and not report["unavailable"]
    return report


def wheel_for_offline_install(cache_dirs: list[Path] | None = None,
                              manifest: dict[str, Any] | None = None) -> Path | None:
    """Return the cached piper-tts wheel only if its SHA256 matches the manifest."""
    manifest = manifest or load_manifest()
    package = manifest["package"]
    for base in (cache_dirs if cache_dirs is not None else default_cache_dirs()):
        for candidate in (base / package["wheel"], base / "wheels" / package["wheel"]):
            if candidate.is_file() and sha256_file(candidate) == package["wheel_sha256"]:
                return candidate
    return None
