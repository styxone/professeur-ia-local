"""Safe 1-click GitHub auto-updater for Professeur IA Local (supports both git clones and ZIP installs)."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

from fastapi import HTTPException

from . import diagnostics

GITHUB_OWNER = "styxone"
GITHUB_REPO = "professeur-ia-local"
GITHUB_BRANCH = "main"
GITHUB_COMMIT_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/commits/{GITHUB_BRANCH}"
GITHUB_ZIP_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/archive/refs/heads/{GITHUB_BRANCH}.zip"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"

ROOT_DIR = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT_DIR / "VERSION.json"

# Never overwrite local runtime environments, models, user data, or encrypted keys
PROTECTED_TOP_NAMES = {
    ".git", ".venv", "venv", ".models", ".pytest_cache", "__pycache__", "dist", "build",
}
ALLOWED_UPDATE_TOP_NAMES = {
    "app", "tests",
    "setup-professeur-ia.ps1", "INSTALLER_PROFESSEUR_IA.bat", "LANCER_PROFESSEUR_IA.bat",
    "METTRE_A_JOUR_PROFESSEUR_IA.bat",
    "setup-professeur-ia-mac.sh", "INSTALLER_PROFESSEUR_IA_MAC.command", "LANCER_PROFESSEUR_IA_MAC.command",
    "METTRE_A_JOUR_PROFESSEUR_IA_MAC.command",
    "install.ps1", "start.ps1", "install.sh", "start.sh", "build_release.ps1",
    "requirements.txt", "requirements-voice.txt", "requirements-ocr.txt",
    "README.md", "INSTALL.md", "GUIDE_INSTALLATION_ET_COMPILATION.md", "VALIDATION.md",
    ".gitignore", "pocket.json", "supertonic.json", "VERSION.json",
}
MAX_ZIP_BYTES = 40_000_000


def _read_version_file(root: Path = ROOT_DIR) -> dict:
    vfile = root / "VERSION.json"
    if not vfile.is_file():
        return {}
    try:
        data = json.loads(vfile.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_version_file(root: Path, sha: str, message: str = "", date: str = "") -> None:
    payload = {
        "repo": f"{GITHUB_OWNER}/{GITHUB_REPO}",
        "branch": GITHUB_BRANCH,
        "commit": sha,
        "short_commit": sha[:7] if sha else "",
        "message": (message or "").splitlines()[0][:140],
        "date": date or "",
    }
    try:
        (root / "VERSION.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        pass


def _run_git(root: Path, args: list[str], timeout: int = 30) -> subprocess.CompletedProcess | None:
    if not (root / ".git").exists():
        return None
    git_bin = shutil.which("git")
    if not git_bin:
        return None
    try:
        return subprocess.run(
            [git_bin, "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def local_version_info(root: Path = ROOT_DIR) -> dict:
    """Return local commit SHA, install mode ('git' or 'zip'), and version metadata."""
    res = _run_git(root, ["rev-parse", "HEAD"], timeout=6)
    if res and res.returncode == 0 and res.stdout.strip():
        sha = res.stdout.strip()
        msg_res = _run_git(root, ["log", "-1", "--pretty=%s"], timeout=6)
        date_res = _run_git(root, ["log", "-1", "--pretty=%cI"], timeout=6)
        return {
            "mode": "git",
            "commit": sha,
            "short_commit": sha[:7],
            "message": (msg_res.stdout.strip() if msg_res and msg_res.returncode == 0 else "")[:140],
            "date": date_res.stdout.strip() if date_res and date_res.returncode == 0 else "",
        }
    vdata = _read_version_file(root)
    sha = str(vdata.get("commit") or "").strip()
    return {
        "mode": "zip",
        "commit": sha,
        "short_commit": sha[:7] if sha else "local",
        "message": str(vdata.get("message") or "")[:140],
        "date": str(vdata.get("date") or ""),
    }


def fetch_remote_latest(timeout: int = 12) -> dict:
    """Fetch the latest commit metadata from the official pinned GitHub repository."""
    req = urllib.request.Request(
        GITHUB_COMMIT_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ProfesseurIA-Updater/1.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(256_000)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise HTTPException(429, "Limite de requêtes GitHub atteinte. Réessayez dans quelques minutes.") from None
        raise HTTPException(502, f"Impossible de contacter GitHub (HTTP {exc.code}).") from None
    except Exception:
        raise HTTPException(502, "Impossible de vérifier les mises à jour sur GitHub (vérifiez votre connexion Internet).") from None

    sha = str(payload.get("sha") or "").strip()
    commit_obj = payload.get("commit") if isinstance(payload.get("commit"), dict) else {}
    msg = str(commit_obj.get("message") or "").splitlines()[0][:140]
    committer = commit_obj.get("committer") if isinstance(commit_obj.get("committer"), dict) else {}
    date = str(committer.get("date") or "")
    if not sha:
        raise HTTPException(502, "Réponse GitHub invalide lors de la vérification de mise à jour.")
    return {
        "commit": sha,
        "short_commit": sha[:7],
        "message": msg,
        "date": date,
        "url": payload.get("html_url") or GITHUB_REPO_URL,
    }


def check_for_updates(root: Path = ROOT_DIR, remote_fetcher=None) -> dict:
    local = local_version_info(root)
    remote = (remote_fetcher or fetch_remote_latest)()
    update_available = bool(remote["commit"] and remote["commit"] != local["commit"])
    return {
        "repo": f"{GITHUB_OWNER}/{GITHUB_REPO}",
        "repo_url": GITHUB_REPO_URL,
        "mode": local["mode"],
        "local": local,
        "remote": remote,
        "update_available": update_available,
    }


def _safe_extract_github_zip(zip_bytes: bytes, root: Path) -> int:
    """Safely extract allowed app files from a GitHub branch archive into root without zip-slip."""
    root_resolved = root.resolve()
    updated_files = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename).parts
            if len(parts) < 2:
                continue
            # Strip top-level GitHub archive prefix (e.g. "professeur-ia-local-main/...")
            rel_parts = parts[1:]
            top_name = rel_parts[0]
            if top_name in PROTECTED_TOP_NAMES or top_name not in ALLOWED_UPDATE_TOP_NAMES:
                continue
            if any(part in ("..", "") or part.startswith("~") for part in rel_parts):
                continue
            if any(part == "__pycache__" for part in rel_parts):
                continue
            if rel_parts[-1].endswith((".dpapi", ".db", ".sqlite3", ".log", ".pyc", ".pyo")):
                continue
            dest = (root_resolved / Path(*rel_parts)).resolve()
            try:
                dest.relative_to(root_resolved)
            except ValueError:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            updated_files += 1
    return updated_files


def _refresh_python_deps(root: Path) -> bool:
    req_file = root / "requirements.txt"
    if not req_file.is_file():
        return False
    py_exe = sys.executable
    try:
        res = subprocess.run(
            [py_exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(req_file)],
            capture_output=True,
            text=True,
            timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def apply_update(root: Path = ROOT_DIR, *, remote_fetcher=None, zip_downloader=None, install_deps: bool = True) -> dict:
    """Download and apply the latest update from GitHub (git pull or safe ZIP overlay)."""
    status = check_for_updates(root, remote_fetcher=remote_fetcher)
    remote = status["remote"]
    local = status["local"]
    if not status["update_available"]:
        return {
            "updated": False,
            "already_latest": True,
            "mode": local["mode"],
            "previous_commit": local["short_commit"],
            "new_commit": remote["short_commit"],
            "message": remote["message"],
            "restart_recommended": False,
            "deps_updated": False,
            "summary": f"Professeur IA est déjà à jour ({remote['short_commit']}).",
        }

    req_before = (root / "requirements.txt").read_bytes() if (root / "requirements.txt").is_file() else b""
    files_changed = 0
    used_mode = local["mode"]

    if local["mode"] == "git":
        # Ensure clean working tree before fast-forward pull so local edits aren't clobbered
        dirty = _run_git(root, ["status", "--porcelain"], timeout=10)
        if dirty and dirty.returncode == 0 and dirty.stdout.strip():
            raise HTTPException(
                409,
                "Des modifications locales non validées empêchent la mise à jour Git automatique. Validez ou sauvegardez vos changements d’abord.",
            )
        fetch = _run_git(root, ["fetch", "origin", GITHUB_BRANCH], timeout=45)
        if not fetch or fetch.returncode != 0:
            raise HTTPException(502, "Impossible de récupérer les mises à jour depuis GitHub (git fetch).")
        pull = _run_git(root, ["pull", "--ff-only", "origin", GITHUB_BRANCH], timeout=45)
        if not pull or pull.returncode != 0:
            raise HTTPException(409, "La branche locale diverge de GitHub (git pull --ff-only impossible).")
        _write_version_file(root, remote["commit"], remote["message"], remote["date"])
    else:
        used_mode = "zip"
        if zip_downloader is not None:
            zip_bytes = zip_downloader()
        else:
            req = urllib.request.Request(
                GITHUB_ZIP_URL,
                headers={"User-Agent": "ProfesseurIA-Updater/1.0"},
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    zip_bytes = resp.read(MAX_ZIP_BYTES + 1)
                    if len(zip_bytes) > MAX_ZIP_BYTES:
                        raise HTTPException(413, "Archive GitHub trop volumineuse.")
            except HTTPException:
                raise
            except Exception:
                raise HTTPException(502, "Impossible de télécharger la mise à jour depuis GitHub.") from None
        try:
            files_changed = _safe_extract_github_zip(zip_bytes, root)
        except zipfile.BadZipFile:
            raise HTTPException(502, "Archive de mise à jour GitHub invalide.") from None
        if files_changed == 0:
            raise HTTPException(502, "Aucun fichier de mise à jour valide trouvé dans l’archive GitHub.")
        _write_version_file(root, remote["commit"], remote["message"], remote["date"])

    req_after = (root / "requirements.txt").read_bytes() if (root / "requirements.txt").is_file() else b""
    deps_updated = False
    if install_deps and req_after and req_after != req_before:
        deps_updated = _refresh_python_deps(root)

    diagnostics.log_event(
        "UPDATER", "Applied GitHub update",
        mode=used_mode, prev=local["short_commit"], new=remote["short_commit"],
        files=files_changed, deps_updated=deps_updated,
    )
    return {
        "updated": True,
        "already_latest": False,
        "mode": used_mode,
        "previous_commit": local["short_commit"],
        "new_commit": remote["short_commit"],
        "message": remote["message"],
        "files_changed": files_changed,
        "deps_updated": deps_updated,
        "restart_recommended": True,
        "summary": (
            f"Mise à jour installée ({remote['short_commit']} — {remote['message']}). "
            "Rechargez la page ou redémarrez Professeur IA pour appliquer toutes les nouveautés."
        ),
    }
