#!/usr/bin/env bash
cd "$(dirname "$0")"
chmod +x ./setup-professeur-ia-mac.sh ./start.sh ./install.sh ./LANCER_PROFESSEUR_IA_MAC.command 2>/dev/null || true
./setup-professeur-ia-mac.sh "$@"
echo ""
read -r -p "Press Enter to close this window..." _
