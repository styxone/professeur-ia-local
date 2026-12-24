#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

VOICE=0
PIPER=0
OCR=0
SEMANTIC=0
SKIP_MODEL=0
TESTS=0

for arg in "$@"; do
  case "$arg" in
    --voice) VOICE=1 ;;
    --piper) PIPER=1 ;;
    --ocr) OCR=1 ;;
    --semantic) SEMANTIC=1 ;;
    --skip-model) SKIP_MODEL=1 ;;
    --tests) TESTS=1 ;;
    -h|--help)
      echo "Usage: ./install.sh [--voice] [--piper] [--ocr] [--semantic] [--skip-model] [--tests]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Install Python 3.11 or newer and retry." >&2
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  "$PYTHON_BIN" -m venv .venv
fi

VENV_PY=".venv/bin/python"
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install -r requirements.txt

if [ "$VOICE" -eq 1 ]; then
  "$VENV_PY" -m pip install -r requirements-voice.txt
  WHISPER_MODEL="${WHISPER_MODEL:-base}"
  "$VENV_PY" -c "import sys; from faster_whisper import WhisperModel; WhisperModel(sys.argv[1], device='cpu', compute_type='int8')" "$WHISPER_MODEL"
fi

if [ "$PIPER" -eq 1 ]; then
  "$VENV_PY" -m pip install "piper-tts>=1.3,<2"
  mkdir -p .models/piper
  "$VENV_PY" -m piper.download_voices --download-dir .models/piper fr_FR-siwis-medium fr_FR-upmc-medium en_US-lessac-medium
fi

if [ "$OCR" -eq 1 ]; then
  "$VENV_PY" -m pip install -r requirements-ocr.txt
  mkdir -p .models/tessdata
  REV="923915d4ced2a7235221788285785a29c4a42d4a"
  for lang in fra eng; do
    dest=".models/tessdata/${lang}.traineddata"
    if [ ! -f "$dest" ]; then
      curl -fsSL "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${REV}/${lang}.traineddata" -o "$dest"
    fi
  done
fi

if [ "$SKIP_MODEL" -eq 0 ]; then
  if ! command -v ollama >/dev/null 2>&1; then
    echo "Install and start Ollama from https://ollama.com/download, or rerun with --skip-model." >&2
    exit 1
  fi
  ollama pull "${OLLAMA_MODEL:-llama3.2:3b}"
  if [ "$SEMANTIC" -eq 1 ]; then
    ollama pull "${OLLAMA_EMBED_MODEL:-embeddinggemma}"
  fi
fi

if [ "$TESTS" -eq 1 ]; then
  "$VENV_PY" -m pytest -q
fi

echo "Installation complete. Start locally with: ./start.sh --semantic"
