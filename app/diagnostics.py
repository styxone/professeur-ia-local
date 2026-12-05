"""Lightweight rotating file logger for fast local troubleshooting (never logs secrets)."""
from collections import deque
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re

from . import storage

_LOGGER = None
_SECRET_RE = re.compile(
    r"(AIza[0-9A-Za-z_-]{15,}|gsk_[0-9A-Za-z_-]{15,}|sk-[0-9A-Za-z_-]{15,}|Bearer\s+[0-9A-Za-z._-]{12,})",
    re.IGNORECASE,
)


def log_path() -> Path:
    custom = os.getenv("PROFESSEUR_LOG_FILE", "").strip()
    if custom:
        path = Path(custom)
    else:
        path = storage.DB_PATH.parent / "professeur-ia.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _sanitize(text: str) -> str:
    clean = " ".join(str(text or "").split())
    return _SECRET_RE.sub("[REDACTED]", clean)[:500]


def _get_logger() -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER
    logger = logging.getLogger("professeur_ia.diagnostics")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = RotatingFileHandler(
            log_path(),
            maxBytes=2 * 1024 * 1024,
            backupCount=2,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(handler)
    _LOGGER = logger
    return logger


def log_event(category: str, message: str, level: str = "INFO", **fields) -> None:
    try:
        extras = " ".join(f"{k}={_sanitize(v)}" for k, v in fields.items() if v is not None and str(v) != "")
        line = f"{category.upper()} | {_sanitize(message)}" + (f" | {extras}" if extras else "")
        logger = _get_logger()
        lvl = getattr(logging, level.upper(), logging.INFO)
        logger.log(lvl, line)
    except Exception:
        pass


def tail_logs(limit: int = 80) -> list[str]:
    path = log_path()
    if not path.exists():
        return []
    safe_limit = max(1, min(300, int(limit or 80)))
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return [line.rstrip("\r\n") for line in deque(fh, maxlen=safe_limit)]
    except Exception:
        return []
