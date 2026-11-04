#!/usr/bin/env bash
# Watchdog for neko-discount.service.
#
# Prints nothing while healthy. Prints an alert when the unit is down or when
# `python -m src.healthcheck` reports a failing check (store unreachable, cache
# unreadable, gateway heartbeat stale, ...). The alert text is delivered verbatim by
# the Hermes cron job that runs this script.
#
# The healthcheck prints its report as a single `HEALTHCHECK_JSON {...}` line, because
# importing the modules also prints startup log lines to stdout.
#
# Usage: scripts/neko-watchdog.sh
set -uo pipefail

SERVICE="neko-discount"
PROJECT_DIR="/home/boxd/projects/neko-discount"
UNIT="/etc/systemd/system/${SERVICE}.service"
PYTHON="${PROJECT_DIR}/.venv/bin/python"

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

cd "$PROJECT_DIR" || exit 0
report="$(timeout 120 "$PYTHON" -m src.healthcheck --json 2>/dev/null | grep -m1 '^HEALTHCHECK_JSON ')"
status=$?

[ "$status" -eq 0 ] && exit 0

# Degraded: the process is alive but something it depends on is not.
report_file="$(mktemp)"
printf '%s' "$report" > "$report_file"

failing="$(
  "$PYTHON" - "$report_file" <<'PY'
import json
import sys

SENTINEL = "HEALTHCHECK_JSON"

try:
    line = next(line for line in open(sys.argv[1]) if line.startswith(SENTINEL))
    report = json.loads(line[len(SENTINEL) :].strip())
except Exception:
    print("- healthcheck produced no parsable report")
else:
    failed = [check for check in report.get("checks", []) if not check["ok"]]
    print("\n".join(f"- `{check['name']}`: {check['detail']}" for check in failed) or "- unknown")
PY
)"
rm -f "$report_file"

printf '🟠 **%s** is running but unhealthy (healthcheck exit %s)\n' "$SERVICE" "$status"
printf '%s\n' "$failing"
printf 'Inspect: `journalctl -u %s -n 80 --no-pager | grep -E "fetch_failed|cache|heartbeat"`\n' "$SERVICE"
