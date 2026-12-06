"""100% offline, zero-quota neural Text-to-Speech using Kokoro-82M ONNX."""
from __future__ import annotations

import io
import os
import re
import threading
import wave
from pathlib import Path

from fastapi import HTTPException

from . import audio_clean, diagnostics, pronunciation

PROJECT_ROOT = Path(__file__).resolve().parent.parent

KOKORO_VOICES = [
    ("ff_siwis", "Kokoro · Siwis (FR · Féminine · Hors-ligne)"),
    ("af_heart", "Kokoro · Heart (EN-US · Féminine · Hors-ligne)"),
    ("af_bella", "Kokoro · Bella (EN-US · Féminine · Hors-ligne)"),
    ("am_michael", "Kokoro · Michael (EN-US · Masculine · Hors-ligne)"),
    ("bf_emma", "Kokoro · Emma (EN-GB · Féminine · Hors-ligne)"),
    ("bm_george", "Kokoro · George (EN-GB · Masculine · Hors-ligne)"),
]

_KOKORO_LABEL = {vid: lbl.split("(")[0].strip() for vid, lbl in KOKORO_VOICES}
_MODEL_CANDIDATES = ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx", "kokoro-v1.0.fp16.onnx")
_VOICES_FILENAME = "voices-v1.0.bin"

_lock = threading.Lock()
_instance = None
_loaded_paths: tuple[Path, Path] | None = None


def _search_dirs() -> list[Path]:
    dirs = [
        PROJECT_ROOT / ".models" / "kokoro",
        Path.home() / ".professeur_ia" / "models" / "kokoro",
    ]
    custom = os.environ.get("PROFESSEUR_KOKORO_DIR", "").strip()
    if custom:
        dirs.insert(0, Path(custom))
    return dirs


def find_model_files() -> tuple[Path, Path] | None:
    for folder in _search_dirs():
        voices_path = folder / _VOICES_FILENAME
        if not voices_path.is_file():
            continue
        for model_name in _MODEL_CANDIDATES:
            model_path = folder / model_name
            if model_path.is_file():
                return model_path, voices_path
    return None


def kokoro_available() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        import numpy  # noqa: F401
    except Exception:
        return False
    return find_model_files() is not None


def _get_kokoro():
    global _instance, _loaded_paths
    paths = find_model_files()
    if paths is None:
        raise HTTPException(
            503,
            "Modèle Kokoro introuvable dans .models/kokoro (kokoro-v1.0.int8.onnx + voices-v1.0.bin).",
        )
    with _lock:
        if _instance is not None and _loaded_paths == paths:
            return _instance
        try:
            from kokoro_onnx import Kokoro
        except Exception as exc:
            raise HTTPException(503, f"Module kokoro-onnx indisponible : {exc}") from exc
        _instance = Kokoro(str(paths[0]), str(paths[1]))
        _loaded_paths = paths
        diagnostics.log_event("SPEECH", "Kokoro ONNX model loaded", model=paths[0].name)
        return _instance


def _clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[#*_`~>\[\]]+", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _split_chunks(text: str, max_chars: int = 340) -> list[str]:
    cleaned = _clean_for_speech(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    sentences = re.split(r"(?<=[.!?…:;])\s+", cleaned)
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        if not sent:
            continue
        if len(sent) > max_chars:
            if cur:
                chunks.append(cur)
                cur = ""
            words = sent.split()
            part = ""
            for w in words:
                if len(part) + len(w) + 1 > max_chars and part:
                    chunks.append(part)
                    part = w
                else:
                    part = f"{part} {w}".strip()
            if part:
                chunks.append(part)
        elif len(cur) + len(sent) + 1 <= max_chars:
            cur = f"{cur} {sent}".strip()
        else:
            if cur:
                chunks.append(cur)
            cur = sent
    if cur:
        chunks.append(cur)
    return chunks


def _select_voice_and_lang(voice: str, language: str) -> tuple[str, str]:
    valid_ids = {vid for vid, _ in KOKORO_VOICES}
    chosen = (voice or "").strip()
    if language == "fr":
        # French has dedicated native voice ff_siwis in Kokoro v1.0
        if chosen != "ff_siwis":
            chosen = "ff_siwis"
        return chosen, "fr-fr"
    if chosen not in valid_ids or chosen == "ff_siwis":
        chosen = "af_heart"
    lang_code = "en-gb" if chosen.startswith(("bf_", "bm_")) else "en-us"
    return chosen, lang_code


def kokoro_read_aloud(text: str, voice: str = "", rate: float = 1.0, language: str = "fr") -> tuple[bytes, str]:
    import numpy as np

    kokoro = _get_kokoro()
    chosen_voice, lang_code = _select_voice_and_lang(voice, language)
    speed = max(0.8, min(1.25, float(rate or 1.0)))
    spoken_text = pronunciation.prepare_speech_text(text, language, "kokoro")
    chunks = _split_chunks(spoken_text)
    if not chunks:
        raise HTTPException(422, "Aucun texte à lire.")

    segments = []
    sample_rate = 24000
    try:
        with _lock:
            for idx, chunk in enumerate(chunks):
                samples, sr = kokoro.create(chunk, voice=chosen_voice, speed=speed, lang=lang_code)
                sample_rate = int(sr or 24000)
                seg = np.asarray(samples, dtype=np.float32)
                # Smooth 8 ms micro-fade on each segment join to avoid any boundary clicks
                fn = min(int(sample_rate * 0.008), seg.size // 4)
                if fn > 2:
                    ramp = np.linspace(0.0, 1.0, fn, dtype=np.float32)
                    seg = seg.copy()
                    seg[:fn] *= ramp
                    seg[-fn:] *= ramp[::-1]
                segments.append(seg)
                if idx < len(chunks) - 1:
                    segments.append(np.zeros(int(sample_rate * 0.08), dtype=np.float32))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, f"Synthèse Kokoro locale échouée : {exc}") from exc

    merged = np.concatenate(segments) if len(segments) > 1 else segments[0]
    pcm_bytes = audio_clean.clean_pcm_float32(merged, sample_rate, neural_local=True)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    wav_bytes = buf.getvalue()
    label = _KOKORO_LABEL.get(chosen_voice, f"Kokoro · {chosen_voice}")
    diagnostics.log_event(
        "SPEECH",
        "Kokoro local neural TTS succeeded",
        voice=chosen_voice,
        label=label,
        bytes=len(wav_bytes),
        chunks=len(chunks),
    )
    return wav_bytes, label
