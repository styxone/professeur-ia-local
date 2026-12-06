#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "============================================================"
echo "  Mise à jour automatique de Professeur IA Local (GitHub)"
echo "============================================================"
if [ -d ".git" ] && command -v git >/dev/null 2>&1; then
  echo "[1/2] Récupération des nouveautés depuis GitHub..."
  git pull --ff-only origin main || ./.venv/bin/python -c "from app import updater; print(updater.apply_update()['summary'])"
else
  echo "[1/2] Téléchargement de la dernière version depuis GitHub..."
  PY_BIN="./.venv/bin/python"
  [ -x "$PY_BIN" ] || PY_BIN="python3"
  "$PY_BIN" -c "from app import updater; print(updater.apply_update()['summary'])"
fi
if [ -x "./.venv/bin/python" ]; then
  echo "[2/2] Vérification des dépendances Python..."
  ./.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
fi
echo ""
echo "Mise à jour terminée ! Relancez LANCER_PROFESSEUR_IA_MAC.command."
read -r -p "Appuyez sur Entrée pour fermer..."
