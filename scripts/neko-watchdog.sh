#!/usr/bin/env bash
# Watchdog for neko-discount.service.
#
# Prints nothing while healthy. Prints an alert when the unit is down or when
# `python -m src.healthcheck` reports a failing check (store unreachable, cache
# unreadable, gateway heartbeat stale, ...). The alert text is delivered verbatim by
# the Hermes cron job that runs this script.
#
# The healthcheck prints its report as a single `HEALTHCHECK_JSON {...}` line, because
# importing the modules also prints startup log lines to stdout. The report carries
# `network_trouble_only`: True when every failing check is one the host's flaky egress
# explains (measured 2026-11-12: 36% of new connections dropped, in bursts up to 12s).
# Such a failure is re-checked once before it pages the operator, because a burst that
# clears itself is not an incident — and this host raises enough of them to drown the run.
#
# Usage: scripts/neko-watchdog.sh
set -uo pipefail

SERVICE="neko-discount"
PROJECT_DIR="/home/boxd/projects/neko-discount"
UNIT="/etc/systemd/system/${SERVICE}.service"
PYTHON="${PROJECT_DIR}/.venv/bin/python"
RECHECK_DELAY_SECONDS="${RECHECK_DELAY_SECONDS:-25}"

if ! systemctl is-active --quiet "$SERVICE"; then
  state="$(systemctl is-active "$SERVICE" 2>/dev/null || echo unknown)"
  enabled="$(systemctl is-enabled "$SERVICE" 2>/dev/null || echo unknown)"
  unit_present="yes"
  [ -f "$UNIT" ] || unit_present="no"
  log_tail="$(journalctl -u "$SERVICE" -n 6 --no-pager -o cat 2>/dev/null | tail -c 600 || true)"

  printf '🔴 **%s** is `%s` (enabled: %s, unit file: %s)\n' "$SERVICE" "$state" "$enabled" "$unit_present"
  if [ -n "$log_tail" ]; then
    printf '```\n%s\n```\n' "$log_tail"
  fi
  printf 'Fix: `sudo systemctl restart %s` — inspect with `journalctl -u %s -n 50 --no-pager`\n' "$SERVICE" "$SERVICE"
  exit 0
fi

# The unit is up: probe what "up" does not prove (stores, cache, gateway session).
if [ ! -x "$PYTHON" ]; then
  exit 0
fi

# probe: run the healthcheck and print a verdict line plus one line per failing check.
#   ok           — every check passed
#   network_only — every failing check is a dropped connection, not a broken contract
#   unhealthy    — something else is wrong (or the report was unparsable)
probe() {
  local report status report_file
  report="$(cd "$PROJECT_DIR" && timeout 120 "$PYTHON" -m src.healthcheck --json 2>/dev/null | grep -m1 '^HEALTHCHECK_JSON ')"
  status=$?

  if [ "$status" -eq 0 ]; then
    printf 'ok\n'
    return 0
  fi

  report_file="$(mktemp)"
  printf '%s' "$report" > "$report_file"
  "$PYTHON" - "$report_file" <<'PY'
import json
import sys

SENTINEL = "HEALTHCHECK_JSON"

try:
    line = next(line for line in open(sys.argv[1]) if line.startswith(SENTINEL))
    report = json.loads(line[len(SENTINEL) :].strip())
except Exception:
    print("unhealthy")
    print("- healthcheck produced no parsable report")
    sys.exit(0)

failed = [check for check in report.get("checks", []) if not check["ok"]]
if not failed:
    # A non-zero exit with no failing check: the run died, so say so rather than stay silent.
    print("unhealthy")
    print("- healthcheck exited non-zero without a failing check")
else:
    print("network_only" if report.get("network_trouble_only") else "unhealthy")
    for check in failed:
        print(f"- `{check['name']}`: {check['detail']}")
PY
  rm -f "$report_file"
}

assessment="$(probe)"
verdict="$(printf '%s\n' "$assessment" | head -n 1)"
failing="$(printf '%s\n' "$assessment" | tail -n +2)"

[ "$verdict" = "ok" ] && exit 0

if [ "$verdict" = "network_only" ]; then
  sleep "$RECHECK_DELAY_SECONDS"
  assessment="$(probe)"
  verdict="$(printf '%s\n' "$assessment" | head -n 1)"
  failing="$(printf '%s\n' "$assessment" | tail -n +2)"
  [ "$verdict" = "ok" ] && exit 0

  printf '🟠 **%s** cannot reach the stores — a dropped-connection failure that survived a re-check\n' "$SERVICE"
  printf '%s\n' "$failing"
  printf 'The bot itself is up; the VM egress is the suspect. Retry by hand: `journalctl -u %s -n 80 --no-pager | grep healthcheck_probe_retry`\n' "$SERVICE"
  exit 0
fi

printf '🟠 **%s** is running but unhealthy\n' "$SERVICE"
printf '%s\n' "$failing"
printf 'Inspect: `journalctl -u %s -n 80 --no-pager | grep -E "fetch_failed|cache|heartbeat"`\n' "$SERVICE"
