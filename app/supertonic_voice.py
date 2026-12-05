"""Optional offline Supertonic synthesis."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
from threading import Lock

from fastapi import HTTPException

VOICES = {"Supertonic M2": "M2", "Supertonic M4": "M4"}
LANGUAGES = {"fr": "fr-FR", "en": "en-US"}
SETUP = Path(__file__).parents[1] / ".models" / "supertonic.json"
MODEL_FILES = ("duration_predictor.onnx", "text_encoder.onnx", "tts.json",
               "unicode_indexer.json", "vector_estimator.onnx", "vocoder.onnx")
synthesis_lock = Lock()


def runtime():
    try:
        config = json.loads(SETUP.read_text(encoding="utf-8"))
        python, packages, model = (Path(config[key]) for key in ("python", "packages", "model"))
        if (all(path.is_absolute() for path in (python, packages, model))
                and python.is_file() and (packages / "supertonic" / "__init__.py").is_file()
                and all((model / "onnx" / name).is_file() for name in MODEL_FILES)):
            return python, packages, model
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return None


def available_voices():
    paths = runtime()
    if paths is None:
        return []
    model = paths[2]
    return [{"name": name, "language": language}
            for name, style in VOICES.items()
            if (model / "voice_styles" / f"{style}.json").is_file()
            for language in LANGUAGES.values()]


def speak(language, text, voice, rate):
    paths = runtime()
    if paths is None or language not in LANGUAGES:
        raise HTTPException(503, "Cette voix Supertonic requiert le modèle local.")
    python, packages, model = paths
    try:
        with synthesis_lock, tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "text.txt"
            audio = source.with_name("voice.wav")
            source.write_text(text, encoding="utf-8")
            subprocess.run(
                [str(python), str(Path(__file__).with_name("supertonic_worker.py")),
                 str(model), VOICES[voice], language, str(rate * 0.92), str(source), str(audio)],
                env={**os.environ, "PYTHONPATH": str(packages), "HF_HUB_OFFLINE": "1"},
                capture_output=True, check=True, timeout=240,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return audio.read_bytes()
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "La synthèse locale Supertonic a échoué.") from exc
