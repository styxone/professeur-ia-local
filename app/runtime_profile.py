"""Single runtime configuration profile (R8-L1-CLOSURE, CL-R8-05).

Production, the launcher, the regression and browser gates and the latency benches
all derive their configuration from `config/r8-profile.json`. Values already present
in the environment win (explicit kill switches, test overrides) and are reported with
source "env"; everything else comes from the profile. `effective_config()` is stamped
into evidence so a measurement can be matched to the configuration it ran under, and
`profile_mismatch()` lets governance reject evidence produced under another setup.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, MutableMapping

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "config" / "r8-profile.json"
_applied: dict[str, str] = {}


def load_profile(path: Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or PROFILE_PATH).read_text(encoding="utf-8"))


def profile_sha256(path: Path | None = None) -> str:
    return hashlib.sha256(Path(path or PROFILE_PATH).read_bytes()).hexdigest().upper()


def apply(environ: MutableMapping[str, str] | None = None, *, path: Path | None = None) -> dict[str, Any]:
    """Fill unset variables from the profile; never override an explicit setting."""
    environ = os.environ if environ is None else environ
    profile = load_profile(path)
    for key, value in profile["env"].items():
        if key not in environ:
            environ[key] = str(value)
            if environ is os.environ:
                _applied[key] = str(value)
    return effective_config(environ, path=path)


def effective_config(environ: MutableMapping[str, str] | None = None, *, path: Path | None = None) -> dict[str, Any]:
    environ = os.environ if environ is None else environ
    profile = load_profile(path)
    values, sources = {}, {}
    for key, wanted in profile["env"].items():
        current = environ.get(key)
        values[key] = current
        if current is None:
            sources[key] = "unset"
        elif environ is os.environ and _applied.get(key) == current:
            sources[key] = "profile"
        elif current == str(wanted):
            sources[key] = "profile-equal"
        else:
            sources[key] = "env-override"
    return {"profile": profile["profile"], "profile_sha256": profile_sha256(path),
            "values": values, "sources": sources,
            "matches_profile": all(values[k] == str(v) for k, v in profile["env"].items()),
            "progressive_lessons": values.get("PROFESSEUR_DOCUMENTARY_INTEGRATION") == "1"}


def profile_mismatch(evidence_config: dict[str, Any] | None, *, path: Path | None = None) -> list[str]:
    """Keys where stamped evidence differs from the pinned profile (empty list = consistent)."""
    profile = load_profile(path)
    if not isinstance(evidence_config, dict) or "values" not in evidence_config:
        return ["effective_config_missing"]
    problems = [f"{key}={evidence_config['values'].get(key)!r} (profile {value!r})"
                for key, value in profile["env"].items()
                if evidence_config["values"].get(key) != str(value)]
    if evidence_config.get("profile_sha256") not in (None, profile_sha256(path)):
        problems.append("profile_sha256 differs")
    return problems
