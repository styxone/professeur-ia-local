"""Bridge to the optional offline Pocket TTS installation."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
from threading import Lock

from fastapi import HTTPException

ESTELLE = "Pocket TTS Estelle"
SETUP = Path(__file__).parents[1] / ".models" / "pocket.json"
synthesis_lock = Lock()


def runtime():
    try:
        config = json.loads(SETUP.read_text(encoding="utf-8"))
        python = Path(config["python"])
        cache = Path(config["cache"])
        if python.is_absolute() and cache.is_absolute() and python.is_file() and cache.is_dir():
            return python, cache
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return None


def speak(language, text):
    paths = runtime()
    if language != "fr" or paths is None:
        raise HTTPException(503, "Estelle requiert le modèle français Pocket TTS installé localement.")
    python, cache = paths
    try:
        with synthesis_lock, tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "text.txt"
            audio = source.with_name("voice.wav")
            source.write_text(text, encoding="utf-8")
            env = {**os.environ, "HF_HOME": str(cache), "HF_HUB_CACHE": str(cache / "hub"),
                   "HF_HUB_OFFLINE": "1"}
            subprocess.run(
                [str(python), str(Path(__file__).with_name("pocket_worker.py")), str(source), str(audio)],
                env=env, capture_output=True, check=True, timeout=240,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return audio.read_bytes()
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "La synthèse locale avec Estelle a échoué.") from exc
