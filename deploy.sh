#!/usr/bin/env bash
# Deploy committed work on main to the Pi and verify it is live.
#
# Never commits anything itself. Flow:
#   preflight -> build check -> push -> pull + restart on the Pi -> smoke test
#
# Usage: ./deploy.sh [--dry-run]
#   --dry-run  run the checks and the build, only print the push/ssh/curl steps
#
# Env overrides: PI_HOST, PI_DIR
set -euo pipefail

PI_HOST="${PI_HOST:-dakrist@100.86.209.51}"
PI_DIR="${PI_DIR:-/home/dakrist/dashboard}"
HEALTH_URL="https://dashboard.dakrist.dev/api/health"
SMOKE_TRIES=10
SMOKE_DELAY=3

DRY_RUN=0
case "${1:-}" in
  "") ;;
  --dry-run) DRY_RUN=1 ;;
  *) echo "Usage: $0 [--dry-run]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || { echo "Usage: $0 [--dry-run]" >&2; exit 2; }

log() { echo "==> $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }

# Run a command, or only print it in dry-run mode.
run() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run]'; printf ' %q' "$@"; printf '\n'
  else
    "$@"
  fi
}

PREV="<previous-hash>"
NEW=""
PUSHING=0

# After the push has started, any failure prints how to roll back by hand.
on_exit() {
  local code=$?
  if [ "$code" -ne 0 ] && [ "$PUSHING" -eq 1 ]; then
    cat >&2 <<EOF

DEPLOY FAILED after the push started.
Previously deployed commit: $PREV
New commit:                 ${NEW:-unknown}

Roll back the Pi:
  ssh -o BatchMode=yes $PI_HOST 'cd $(printf '%q' "$PI_DIR") && git reset --hard $PREV && sudo systemctl restart dashboard'

origin/main still has the new commit. To fix it there:
  revert ${NEW:-<new-hash>} in a pull request (the Revert button on GitHub) and merge it
EOF
  fi
}
trap on_exit EXIT

# ---- 1. Preflight ---------------------------------------------------------

log "Preflight"
[ "$(pwd -P)" = "$(git rev-parse --show-toplevel 2>/dev/null || true)" ] \
  || die "run from the repo root"
[ "$(git symbolic-ref --short HEAD 2>/dev/null || true)" = "main" ] \
  || die "not on branch main"
[ -z "$(git status --porcelain)" ] \
  || die "working tree is not clean (commit or stash first; deploy.sh never commits)"
for tool in npm curl jq ssh; do
  command -v "$tool" >/dev/null || die "missing required tool: $tool"
done
NEW="$(git rev-parse HEAD)"

# ---- 2. Build check -------------------------------------------------------

log "Building frontend"
( cd frontend && npm ci && npm run build )

if [ -n "$(git status --porcelain -- frontend/dist)" ]; then
  git status --short -- frontend/dist >&2
  die "frontend/dist differs from the committed build. Rebuild it and commit dist together with the source change that caused it."
fi
log "frontend/dist matches the committed build"

# ---- 3. Remember what is deployed now (rollback target) -------------------

REMOTE_DIR="$(printf '%q' "$PI_DIR")"

log "Reading the currently deployed commit on $PI_HOST"
if [ "$DRY_RUN" -eq 1 ]; then
  run ssh -o BatchMode=yes "$PI_HOST" "git -C $REMOTE_DIR rev-parse HEAD"
else
  PREV="$(ssh -o BatchMode=yes "$PI_HOST" "git -C $REMOTE_DIR rev-parse HEAD")" \
    || die "cannot reach the Pi over ssh (is Tailscale up?)"
fi

# ---- 4. Push --------------------------------------------------------------

log "Pushing main"
run git push origin main \
  || die "push to main failed, nothing was deployed. New commits reach main through a pull request (staging -> main)."
PUSHING=1

# ---- 5. Pull + restart on the Pi ------------------------------------------

log "Pulling and restarting on $PI_HOST"
run ssh -o BatchMode=yes "$PI_HOST" "cd $REMOTE_DIR && git pull --ff-only && sudo systemctl restart dashboard"

if [ "$DRY_RUN" -eq 1 ]; then
  run ssh -o BatchMode=yes "$PI_HOST" "git -C $REMOTE_DIR rev-parse HEAD"
else
  PI_HEAD="$(ssh -o BatchMode=yes "$PI_HOST" "git -C $REMOTE_DIR rev-parse HEAD")"
  [ "$PI_HEAD" = "$NEW" ] || die "Pi is at $PI_HEAD, expected $NEW"
fi

# ---- 6. Smoke test --------------------------------------------------------

log "Smoke test: $HEALTH_URL (up to $((SMOKE_TRIES * SMOKE_DELAY)) s)"
if [ "$DRY_RUN" -eq 1 ]; then
  run curl -fsS --max-time 5 "$HEALTH_URL"
  log "Dry run finished. Nothing was pushed or deployed."
  exit 0
fi

healthy=0
for i in $(seq 1 "$SMOKE_TRIES"); do
  if curl -fsS --max-time 5 "$HEALTH_URL" 2>/dev/null \
      | jq -e '.ok == true and .env == "prod"' >/dev/null 2>&1; then
    healthy=1
    break
  fi
  echo "    attempt $i/$SMOKE_TRIES: not healthy yet"
  sleep "$SMOKE_DELAY"
done
[ "$healthy" -eq 1 ] || die "health check did not return ok=true and env=prod in time"

PUSHING=0
log "Deployed $NEW ($(git log -1 --format=%s))"
