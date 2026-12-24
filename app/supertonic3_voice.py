"""Offline Supertonic 3 voices Marc and Claire (owner's choice by ear, 24 Dec 2026).

One sherpa-onnx engine is loaded once per server process and reused; syntheses run
one at a time. CPU only (the GPU is kept for the language model). The model files
live in .models/supertonic3 and are never committed (OpenRAIL-M licence not reviewed).
Raw output is quiet (peak ~0.35), so each clip is levelled before it is returned.
"""
from __future__ import annotations

import io
import threading
import wave
from pathlib import Path

from fastapi import HTTPException

from . import audio_clean, pronunciation

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / ".models" / "supertonic3" / "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
FILES = ("duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx",
         "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin", "voice.bin")
# Display name -> (speaker id, languages). M5 = sid 9, F4 = sid 3 (integration notes).
VOICES = {
    "Supertonic Marc": (9, ("fr", "en")),
    "Supertonic Claire": (3, ("en",)),
}
GENDER = {"Supertonic Marc": "male", "Supertonic Claire": "female"}
NUM_STEPS = 8
THREADS = 4
TARGET_PEAK = 0.85
MAX_GAIN = 3.0

_engine = None
_load_lock = threading.Lock()
_synth_lock = threading.Lock()


def model_ready() -> bool:
    if not all((MODEL_DIR / name).is_file() for name in FILES):
        return False
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def available_voices() -> list[dict]:
    if not model_ready():
        return []
    return [{"name": name, "language": {"fr": "fr-FR", "en": "en-US"}[lang]}
            for name, (_, langs) in VOICES.items() for lang in langs]


def _load():
    global _engine
    with _load_lock:
        if _engine is not None:
            return _engine
        if not model_ready():
            raise HTTPException(503, "Les voix Supertonic (Marc, Claire) ne sont pas installées.")
        import sherpa_onnx
        d = MODEL_DIR
        config = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                duration_predictor=str(d / FILES[0]), text_encoder=str(d / FILES[1]),
                vector_estimator=str(d / FILES[2]), vocoder=str(d / FILES[3]),
                tts_json=str(d / FILES[4]), unicode_indexer=str(d / FILES[5]), voice_style=str(d / FILES[6])),
            num_threads=THREADS, provider="cpu"))
        if not config.validate():
            raise HTTPException(503, "Le modèle Supertonic est incomplet ou invalide.")
        _engine = sherpa_onnx.OfflineTts(config)
        return _engine


def prepare(text: str, language: str) -> str:
    if language == "fr":
        return pronunciation.prepare_speech_text(text, "fr", "kokoro")
    return text


def speak(language: str, text: str, voice: str, rate: float = 1.0) -> bytes:
    code = str(language or "fr").lower()[:2]
    if voice not in VOICES or code not in VOICES[voice][1]:
        raise HTTPException(503, f"La voix {voice} ne parle pas cette langue.")
    engine = _load()
    import numpy as np
    import sherpa_onnx
    options = sherpa_onnx.GenerationConfig()
    options.sid = VOICES[voice][0]
    options.num_steps = NUM_STEPS
    options.speed = max(0.8, min(1.2, float(rate or 1.0)))
    options.extra["lang"] = code
    with _synth_lock:
        audio = engine.generate(prepare(text, code), options)
    samples = np.asarray(audio.samples, dtype=np.float32)
    if not samples.size:
        raise HTTPException(503, "La voix Supertonic n'a produit aucun son.")
    peak = float(np.abs(samples).max()) or 1.0
    samples = np.clip(samples * min(MAX_GAIN, TARGET_PEAK / peak), -1.0, 1.0)
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, int(audio.sample_rate), 0, "NONE", "not compressed"))
        wav.writeframes((samples * 32767).astype("<i2").tobytes())
    return audio_clean.clean_wav_bytes(out.getvalue(), neural_local=True)
