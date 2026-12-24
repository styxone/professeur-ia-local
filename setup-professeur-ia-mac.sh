#!/usr/bin/env bash
# All-in-One Automated Installer for Professeur IA Local (macOS Apple Silicon & Intel)
# Usage: ./setup-professeur-ia-mac.sh [--skip-ollama] [--minimal] [--ocr] [--run-tests] [--launch]
set -euo pipefail

cd "$(dirname "$0")"

SKIP_OLLAMA=0
MINIMAL=0
OCR=0
RUN_TESTS=0
LAUNCH=0
OLLAMA_MODEL="${OLLAMA_MODEL:-llama3.2:3b}"
EMBED_MODEL="${OLLAMA_EMBED_MODEL:-embeddinggemma}"

for arg in "$@"; do
  case "$arg" in
    --skip-ollama) SKIP_OLLAMA=1 ;;
    --minimal) MINIMAL=1 ;;
    --ocr) OCR=1 ;;
    --run-tests) RUN_TESTS=1 ;;
    --launch) LAUNCH=1 ;;
    -h|--help)
      echo "Usage: ./setup-professeur-ia-mac.sh [--skip-ollama] [--minimal] [--ocr] [--run-tests] [--launch]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

step() { printf "\n\033[1;36m[%s] %s\033[0m\n" "$1" "$2"; }
ok()   { printf "  \033[0;32m[OK]\033[0m %s\n" "$1"; }
info() { printf "  [INFO] %s\n" "$1"; }
warn() { printf "  \033[0;33m[WARN]\033[0m %s\n" "$1"; }

echo "================================================================="
echo "   Professeur IA Local (1.0.0rc1) - All-in-One macOS Setup"
echo "================================================================="

# ───────────────────────── [1/7] macOS & Homebrew ─────────────────────────
step "1/7" "Checking macOS environment & Homebrew..."
ARCH="$(uname -m)"
ok "macOS detected ($(sw_vers -productVersion 2>/dev/null || uname -s), $ARCH)"

if [ -x /opt/homebrew/bin/brew ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
elif [ -x /usr/local/bin/brew ]; then
  eval "$(/usr/local/bin/brew shellenv)"
fi

ensure_brew() {
  if ! command -v brew >/dev/null 2>&1; then
    info "Installing Homebrew package manager..."
    NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    if [ -x /opt/homebrew/bin/brew ]; then
      eval "$(/opt/homebrew/bin/brew shellenv)"
    elif [ -x /usr/local/bin/brew ]; then
      eval "$(/usr/local/bin/brew shellenv)"
    fi
  fi
}

# ───────────────────────── [2/7] Python 3.11+ ─────────────────────────
step "2/7" "Checking Python 3.11+..."
find_python() {
  for cand in python3.12 python3.11 python3.13 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>/dev/null; then
        command -v "$cand"
        return 0
      fi
    fi
  done
  return 1
}

SYS_PYTHON="$(find_python || true)"
if [ -z "$SYS_PYTHON" ]; then
  ensure_brew
  info "Installing Python 3.12 via Homebrew..."
  brew install python@3.12
  SYS_PYTHON="$(find_python || true)"
  if [ -z "$SYS_PYTHON" ]; then
    echo "Python 3.11+ could not be located after install. Reopen Terminal and rerun." >&2
    exit 1
  fi
fi
ok "Using $("$SYS_PYTHON" --version) ($SYS_PYTHON)"

# ───────────────────────── [3/7] Ollama (Optional Local AI) ─────────────────────────
step "3/7" "Checking Ollama (local offline AI engine)..."
if [ "$SKIP_OLLAMA" -eq 1 ]; then
  info "Skipping Ollama (--skip-ollama). You can use free Gemini / Groq API keys in Settings."
else
  if ! command -v ollama >/dev/null 2>&1; then
    ensure_brew
    info "Installing Ollama via Homebrew..."
    brew install ollama
  fi
  if command -v ollama >/dev/null 2>&1; then
    ok "Ollama found ($(command -v ollama))"
    if ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
      info "Starting local Ollama server in background..."
      nohup ollama serve >/tmp/professeur-ia-ollama.log 2>&1 &
      sleep 3
    else
      ok "Ollama local service is running."
    fi
  else
    warn "Ollama not found. Install from https://ollama.com/download/mac or rerun with --skip-ollama."
  fi
fi

# ───────────────────────── [4/7] Virtual Env & Core Dependencies ─────────────────────────
step "4/7" "Creating virtual environment (.venv) and installing core packages..."
if [ ! -x ".venv/bin/python" ]; then
  "$SYS_PYTHON" -m venv .venv
fi
VENV_PY=".venv/bin/python"
"$VENV_PY" -m pip install --upgrade pip --quiet
"$VENV_PY" -m pip install -r requirements.txt
ok "Core dependencies installed (FastAPI, Uvicorn, PyPDF, Edge Neural TTS, PyAV, WebSockets)."

# ───────────────────────── [5/7] Voice STT, Offline Piper & Optional OCR ─────────────────────────
step "5/7" "Installing speech recognition (Whisper), offline voices (Piper) & optional OCR..."
if [ "$MINIMAL" -eq 1 ]; then
  info "Minimal mode (--minimal): skipping Whisper STT and Piper voices. Free Microsoft Edge Neural TTS is ready."
else
  info "Installing faster-whisper for local microphone dictation..."
  if "$VENV_PY" -m pip install -r requirements-voice.txt; then
    W_MODEL="${WHISPER_MODEL:-base}"
    "$VENV_PY" -c "import sys; from faster_whisper import WhisperModel; WhisperModel(sys.argv[1], device='cpu', compute_type='int8')" "$W_MODEL" \
      && ok "Whisper '$W_MODEL' ready." || warn "Whisper model warm-up skipped."
  else
    warn "Whisper install failed; text mode and Edge TTS remain available."
  fi

  info "Installing offline Piper neural TTS + French voices..."
  if "$VENV_PY" -m pip install "piper-tts>=1.3,<2"; then
    mkdir -p .models/piper
    "$VENV_PY" -m piper.download_voices --download-dir .models/piper fr_FR-siwis-medium fr_FR-upmc-medium en_US-lessac-medium \
      && ok "Offline Piper voices (Siwis, Pierre, Lessac) downloaded." || warn "Piper voice download skipped."
  else
    warn "Piper install failed; Microsoft Edge Neural TTS remains available."
  fi
fi

if [ "$OCR" -eq 1 ]; then
  info "Installing Tesseract OCR via Homebrew + tesserocr..."
  ensure_brew
  brew install tesseract pkg-config || true
  "$VENV_PY" -m pip install -r requirements-ocr.txt || warn "tesserocr install skipped."
  mkdir -p .models/tessdata
  REV="923915d4ced2a7235221788285785a29c4a42d4a"
  for lang in fra eng; do
    dest=".models/tessdata/${lang}.traineddata"
    [ -f "$dest" ] || curl -fsSL "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${REV}/${lang}.traineddata" -o "$dest"
  done
fi

# ───────────────────────── [6/7] Pull Local Ollama Models ─────────────────────────
step "6/7" "Downloading local AI models (Ollama)..."
if [ "$SKIP_OLLAMA" -eq 1 ] || ! command -v ollama >/dev/null 2>&1; then
  info "Skipped local Ollama model download."
else
  info "Pulling local tutor model '$OLLAMA_MODEL'..."
  ollama pull "$OLLAMA_MODEL" && ok "Model '$OLLAMA_MODEL' ready." || warn "Could not pull '$OLLAMA_MODEL'."
  if [ "$MINIMAL" -eq 0 ]; then
    info "Pulling semantic search embedding model '$EMBED_MODEL'..."
    ollama pull "$EMBED_MODEL" && ok "Semantic model '$EMBED_MODEL' ready." || warn "Could not pull '$EMBED_MODEL'."
  fi
fi

# ───────────────────────── [7/7] Verification & Permissions ─────────────────────────
step "7/7" "Verifying installation..."
"$VENV_PY" -m compileall -q app
"$VENV_PY" -c "import fastapi, uvicorn, pypdf, edge_tts, av; print('Core modules verified OK')"
chmod +x start.sh install.sh setup-professeur-ia-mac.sh INSTALLER_PROFESSEUR_IA_MAC.command LANCER_PROFESSEUR_IA_MAC.command 2>/dev/null || true
ok "All core modules compiled and verified."

if [ "$RUN_TESTS" -eq 1 ]; then
  info "Running unit test suite..."
  "$VENV_PY" -m pytest -q --ignore=tests/test_browser.py
  ok "Unit test suite passed."
fi

echo ""
echo "================================================================="
echo "   Installation Complete! Professeur IA is ready on macOS."
echo "================================================================="
echo "  Double-click in Finder: LANCER_PROFESSEUR_IA_MAC.command"
echo "  Or run in Terminal:     ./start.sh --semantic"
echo "  Browser URL:            http://127.0.0.1:8000"
echo ""

if [ "$LAUNCH" -eq 1 ]; then
  (sleep 2 && open "http://127.0.0.1:8000") &
  exec ./start.sh --semantic
fi
