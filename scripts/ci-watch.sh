#!/usr/bin/env bash
# Watch GitHub Actions for this repository: wait out a platform incident, then rerun CI.
#
# Runs from gh-ci-watch.timer every 5 minutes. Silent while the run is queued, running,
# green after being reported once, or while GitHub reports Actions as degraded; it only
# speaks when it acts or when the run reaches a terminal state.
#
# State (last notified conclusion) lives in ~/.hermes/cache/gh-ci-watch-state.json.
# Install:
#   sudo install -m 755 scripts/ci-watch.sh /usr/local/bin/gh-ci-watch
# Optional Discord notification:
#   /etc/neko-discount-alert.env with ALERT_WEBHOOK_URL=<discord webhook url>
set -uo pipefail

REPO="sondero-ai/NekoDiscountDiscord"
WORKFLOW="ci.yml"
BRANCH="main"
MAX_ATTEMPTS=3
RETRY_COOLDOWN_SECONDS=600
# Every path and the platform status can be overridden so the logic is testable
# without waiting for a real outage (see tests/test_ci_watch.py).
STATE_FILE="${CI_WATCH_STATE:-${HOME}/.hermes/cache/gh-ci-watch-state.json}"
ENV_FILE="/etc/neko-discount-alert.env"
GH="${CI_WATCH_GH:-/usr/bin/gh}"

mkdir -p "$(dirname "$STATE_FILE")"
[ -r "$ENV_FILE" ] && set -a && . "$ENV_FILE" && set +a

log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"; }

notify() {  # notify <text>
  local text="$1"
  log "notify: ${text%%$'\n'*}"
  [ -z "${CI_WATCH_NO_NOTIFY:-}" ] || return 0
  [ -n "${ALERT_WEBHOOK_URL:-}" ] || return 0
  local payload
  payload=$(python3 - "$text" <<'PY'
import json, sys
print(json.dumps({"content": sys.argv[1], "username": "Kukuru CI watcher"}))
PY
)
  curl -fsS -m 10 -H 'Content-Type: application/json' -d "$payload" "$ALERT_WEBHOOK_URL" >/dev/null \
    || log "webhook post failed"
}

state_get() {  # state_get <key>
  [ -f "$STATE_FILE" ] || return 0
  python3 - "$STATE_FILE" "$1" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))
except Exception:
    pass
PY
}

now_epoch() { date +%s; }

cooldown_ok() {  # cooldown_ok <key> <seconds>
  local last
  last=$(state_get "$1")
  [ -n "$last" ] || return 0
  [ $(( $(now_epoch) - last )) -ge "$2" ]
}

state_set() {  # state_set <key> <value>
  python3 - "$STATE_FILE" "$1" "$2" <<'PY'
import json, sys, pathlib
path, key, value = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    data = json.loads(pathlib.Path(path).read_text())
except Exception:
    data = {}
data[key] = value
pathlib.Path(path).write_text(json.dumps(data))
PY
}

# 1. Is the platform able to start jobs at all?
actions_status=$(curl -fsS -m 15 https://www.githubstatus.com/api/v2/components.json 2>/dev/null \
  | python3 -c 'import json,sys
data = json.load(sys.stdin)
print(next((c["status"] for c in data["components"] if c["name"] == "Actions"), "unknown"))' 2>/dev/null)
actions_status="${actions_status:-unknown}"
actions_status="${CI_WATCH_STATUS:-$actions_status}"

if [ "$actions_status" != "operational" ]; then
  log "github actions is ${actions_status}; waiting for the platform"
  exit 0
fi

# 2. What is the run for the current main?
head_sha=$("$GH" api "repos/${REPO}/commits/${BRANCH}" --jq .sha 2>/dev/null)
[ -n "$head_sha" ] || { log "cannot read ${BRANCH} head; leaving it for the next tick"; exit 0; }

run_json=$("$GH" run list -R "$REPO" --workflow "$WORKFLOW" --branch "$BRANCH" --limit 1 \
  --json databaseId,headSha,status,conclusion,attempt 2>/dev/null)
run_json="${run_json:-[]}"

read -r run_id run_sha run_status run_conclusion <<<"$(python3 - "$run_json" "$head_sha" <<'PY'
import json, sys
runs, head = json.loads(sys.argv[1]), sys.argv[2]
for run in runs:
    if run.get("headSha") == head:
        print(run["databaseId"], run["headSha"], run.get("status") or "", run.get("conclusion") or "")
        break
else:
    print("", "", "", "")
PY
)"

if [ -z "$run_id" ]; then
  if ! cooldown_ok "last_attempt_at" "$RETRY_COOLDOWN_SECONDS"; then
    log "no run for ${head_sha:0:7} but a retry was queued recently; waiting"
    exit 0
  fi
  log "no run for ${head_sha:0:7}; dispatching ${WORKFLOW}"
  if "$GH" workflow run "$WORKFLOW" -R "$REPO" --ref "$BRANCH" >/dev/null 2>&1; then
    state_set "last_attempt_at" "$(now_epoch)"
    notify "🟢 **CI** dispatched again for \`${head_sha:0:7}\` (platform was ${actions_status:-degraded})"
  else
    log "dispatch failed"
  fi
  exit 0
fi

case "$run_status" in
  queued|in_progress|waiting|requested|pending)
    log "run ${run_id} is ${run_status}; nothing to do"
    exit 0
    ;;
esac

case "$run_conclusion" in
  success)
    if [ "$(state_get "last_notified")" != "success:${run_sha}" ]; then
      state_set "last_notified" "success:${run_sha}"
      state_set "attempts:${run_sha}" 0
      notify "✅ **CI green** on \`${run_sha:0:7}\` (${REPO} ${BRANCH})"
    else
      log "run ${run_id} already reported green"
    fi
    ;;
  failure|startup_failure|cancelled|timed_out)
    # A startup_failure run has no jobs, so `gh run rerun` is useless there; and every
    # dispatch starts a fresh run with attempt=1, so the run's own attempt counter can
    # never bound a dispatch loop. Count attempts (and throttle them) in the state file.
    attempts=$(state_get "attempts:${run_sha}")
    attempts="${attempts:-0}"

    if [ "$attempts" -ge "$MAX_ATTEMPTS" ]; then
      if [ "$(state_get "last_notified")" != "exhausted:${run_sha}" ]; then
        state_set "last_notified" "exhausted:${run_sha}"
        notify "❌ **CI still ${run_conclusion}** on \`${run_sha:0:7}\` after ${attempts} retries — needs a look: https://github.com/${REPO}/actions/runs/${run_id}"
      else
        log "run ${run_id} gave up after ${attempts} retries; staying quiet"
      fi
      exit 0
    fi

    if ! cooldown_ok "last_attempt_at" "$RETRY_COOLDOWN_SECONDS"; then
      log "retry cooldown active; run ${run_id} left for a later tick"
      exit 0
    fi

    log "run ${run_id} is ${run_conclusion} (attempt ${attempts} of ${MAX_ATTEMPTS}); retrying"
    if [ "$run_conclusion" != "startup_failure" ] && "$GH" run rerun "$run_id" -R "$REPO" >/dev/null 2>&1; then
      state_set "attempts:${run_sha}" $((attempts + 1))
      state_set "last_attempt_at" "$(now_epoch)"
      notify "🔄 **CI rerun** $((attempts + 1))/$MAX_ATTEMPTS for \`${run_sha:0:7}\` (was ${run_conclusion})"
    elif "$GH" workflow run "$WORKFLOW" -R "$REPO" --ref "$BRANCH" >/dev/null 2>&1; then
      state_set "attempts:${run_sha}" $((attempts + 1))
      state_set "last_attempt_at" "$(now_epoch)"
      notify "🔄 **CI dispatched** (retry $((attempts + 1))/$MAX_ATTEMPTS) for \`${run_sha:0:7}\` — the ${run_conclusion} run had no jobs to rerun"
    else
      log "rerun and dispatch both rejected for ${run_id}"
    fi
    ;;
  *)
    log "run ${run_id} conclusion ${run_conclusion:-unknown}; nothing to do"
    ;;
esac