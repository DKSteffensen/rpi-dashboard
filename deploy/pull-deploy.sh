#!/usr/bin/env bash
# Pull-based deploy. Runs on the target machine from a systemd timer.
#
# Usage: pull-deploy.sh REPO_DIR BRANCH SERVICE HEALTH_URL EXPECTED_ENV
#
# Each run:
#   1. Asks GitHub for the tip of BRANCH (git ls-remote: no disk writes when
#      nothing changed, which matters on the Pi's SD card).
#   2. If it differs from HEAD: fetch, hard-reset to it, restart SERVICE.
#   3. Smoke test: HEALTH_URL must return ok=true, env=EXPECTED_ENV and
#      commit=<the commit just deployed>, so a restart that silently left the
#      old process serving counts as a failure.
#   4. On failure: reset back to the previous commit, restart again (the smoke
#      test then expects the previous commit) and remember the bad commit so
#      it is not retried every minute.
#
# The working tree is owned by this script: local edits are discarded.
# Restarting SERVICE needs a sudoers rule for exactly
# `systemctl restart SERVICE` for the user that runs this script.
#
# Everything is inside functions and the last line calls main and exits,
# so bash has read the whole file before `git reset` can replace it.

set -euo pipefail

SMOKE_TRIES=10
SMOKE_DELAY=3

log() { echo "pull-deploy[$SERVICE]: $*"; }

# smoke_test EXPECTED_COMMIT
smoke_test() {
  local expected_commit="$1" i body
  for ((i = 1; i <= SMOKE_TRIES; i++)); do
    sleep "$SMOKE_DELAY"
    body="$(curl -fsS --max-time 5 "$HEALTH_URL" 2>/dev/null || true)"
    if [ -n "$body" ] && printf '%s' "$body" | python3 -c '
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d.get("ok") is True and d.get("env") == sys.argv[1] and d.get("commit") == sys.argv[2] else 1)
' "$EXPECTED_ENV" "$expected_commit" 2>/dev/null; then
      return 0
    fi
  done
  return 1
}

restart() {
  sudo -n systemctl restart "$SERVICE"
}

main() {
  if [ "$#" -ne 5 ]; then
    echo "Usage: $0 REPO_DIR BRANCH SERVICE HEALTH_URL EXPECTED_ENV" >&2
    exit 2
  fi
  REPO_DIR="$1" BRANCH="$2" SERVICE="$3" HEALTH_URL="$4" EXPECTED_ENV="$5"
  cd "$REPO_DIR"

  local bad_file=".git/pull-deploy-bad"
  local old new
  old="$(git rev-parse HEAD)"
  new="$(git ls-remote --exit-code origin "refs/heads/$BRANCH" | cut -f1)"

  [ "$new" = "$old" ] && exit 0
  if [ -f "$bad_file" ] && [ "$(cat "$bad_file")" = "$new" ]; then
    exit 0  # already failed once; waits for a new commit
  fi

  log "deploying ${old:0:7} -> ${new:0:7}"
  git fetch --quiet origin "$BRANCH"
  git reset --quiet --hard "$new"
  restart

  if smoke_test "$new"; then
    rm -f "$bad_file"
    log "ok, live at ${new:0:7}"
    exit 0
  fi

  log "smoke test FAILED for ${new:0:7}, rolling back to ${old:0:7}"
  printf '%s\n' "$new" > "$bad_file"
  git reset --quiet --hard "$old"
  restart
  if smoke_test "$old"; then
    log "rolled back, live at ${old:0:7}"
  else
    log "ROLLBACK ALSO FAILED: service is down, check journalctl -u $SERVICE"
  fi
  exit 1
}

main "$@"; exit
