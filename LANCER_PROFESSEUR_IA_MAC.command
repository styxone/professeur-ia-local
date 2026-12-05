#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "[INFO] First run detected — launching automated macOS installer..."
  chmod +x ./setup-professeur-ia-mac.sh 2>/dev/null || true
  ./setup-professeur-ia-mac.sh || { read -r -p "Press Enter to close..." _; exit 1; }
fi
echo "Starting Professeur IA Local on http://127.0.0.1:8000 ..."
(sleep 2 && open "http://127.0.0.1:8000") &
exec ./start.sh --semantic
