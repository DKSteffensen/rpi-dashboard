#!/usr/bin/env bash
# Deploy til Pi'en: (build →) commit → push → pull + restart på Pi.
#
# Sæt Pi-host via env var, fx:  PI_HOST=dakrist@raspberrypi ./deploy.sh
set -euo pipefail

PI_HOST="${PI_HOST:-dakrist@raspberrypi}"
PI_DIR="${PI_DIR:-~/dashboard}"

# Når frontend er konverteret til React, fjern kommentaren herunder.
# (Pi'en kan IKKE bygge — build SKAL ske her før commit.)
# echo "==> Bygger frontend"
# ( cd frontend && npm ci && npm run build )

echo "==> Commit + push"
git add -A
if ! git diff --cached --quiet; then
  git commit -m "deploy: $(date '+%Y-%m-%d %H:%M')"
else
  echo "    intet at committe"
fi
git push

echo "==> Pull + restart på Pi ($PI_HOST)"
ssh "$PI_HOST" "cd $PI_DIR && git pull && sudo systemctl restart dashboard"

echo "==> Færdig."
