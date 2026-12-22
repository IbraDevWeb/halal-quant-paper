#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
echo "============================================================"
echo "  HALAL QUANT AI v0.9 - Simulation quotidienne (Vrais cours)"
echo "  Mode 100% argent fictif (0 EUR réel engagé)"
echo "============================================================"
python3 -m halal_quant.live_paper_cli run-today
if [ -f dashboard.html ]; then
  if command -v open >/dev/null 2>&1; then
    open dashboard.html
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open dashboard.html
  else
    echo "Ouvrez dashboard.html dans votre navigateur."
  fi
fi
