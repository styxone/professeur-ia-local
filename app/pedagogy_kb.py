"""Agent 1 pedagogical knowledge base (PK rules), loaded once from pedagogy_kb.json.

Teaching know-how only: nothing here is ever used as a source for a factual claim.
PROFESSEUR_PEDAGOGY_KB=0 disables it (used to measure its effect before/after).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

KB_PATH = Path(__file__).with_name("pedagogy_kb.json")


def enabled() -> bool:
    return os.getenv("PROFESSEUR_PEDAGOGY_KB", "1") != "0"


@lru_cache(maxsize=1)
def load() -> dict:
    raw = KB_PATH.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    data["sha256"] = hashlib.sha256(raw).hexdigest()
    return data


def _lang(language: str) -> str:
    return "en" if language == "en" else "fr"


def lesson_rules(language: str) -> list[str]:
    if not enabled():
        return []
    return [re.sub(r"^PK-\d+\s+", "", rule) for rule in load()["lesson_rules"][_lang(language)]]


def choose_pattern(window_text: str) -> str:
    """Deterministic teaching pattern for a window (KB section 3)."""
    folded = " " + (window_text or "").casefold() + " "
    patterns = load()["patterns"]
    scores = {name: sum(folded.count(cue) for cue in spec.get("cues", []))
              for name, spec in patterns.items() if name != "DEF"}
    acronym_terms = len(set(re.findall(r"\(([A-Z]{2,6})\)", window_text or "")))
    if acronym_terms >= 2:
        scores["COMPARE"] = scores.get("COMPARE", 0) + 2
    best = max(scores, key=scores.get) if scores else "DEF"
    return best if scores.get(best, 0) >= 2 else "DEF"


def pattern_instruction(window_text: str, language: str) -> str:
    if not enabled():
        return ""
    return load()["patterns"][choose_pattern(window_text)][_lang(language)]


def intent_cues(kind: str) -> list[str]:
    if not enabled():
        return []
    cues = load()["intent_cues"].get(kind, {})
    return [cue for lang in ("fr", "en") for cue in cues.get(lang, [])]


def feedback(name: str, language: str, **values) -> str:
    template = load()["feedback"][name][_lang(language)]
    return " ".join(template.format(**values).split())
