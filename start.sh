#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PORT=8000
SEMANTIC=0

while [ $# -gt 0 ]; do
  case "$1" in
    --port)
      PORT="$2"
      shift 2
      ;;
    --semantic)
      SEMANTIC=1
      shift
      ;;
    -h|--help)
      echo "Usage: ./start.sh [--port 8000] [--semantic]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

VENV_PY=".venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "Virtual environment not found. Run ./install.sh first." >&2
  exit 1
fi

if [ "$SEMANTIC" -eq 1 ] && [ -z "${OLLAMA_EMBED_MODEL:-}" ]; then
  export OLLAMA_EMBED_MODEL="embeddinggemma"
fi

export HF_HUB_OFFLINE="1"
exec "$VENV_PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --no-proxy-headers
