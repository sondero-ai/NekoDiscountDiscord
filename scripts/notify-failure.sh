#!/usr/bin/env bash
# systemd OnFailure hook: report a dead neko-discount service to Discord.
#
# Install:
#   sudo install -m 755 scripts/notify-failure.sh /usr/local/bin/neko-discount-alert
# Configure (optional):
#   /etc/neko-discount-alert.env with ALERT_WEBHOOK_URL=<discord webhook url>
# Without the env file the script only writes to the journal, never fails.
set -euo pipefail

ENV_FILE="/etc/neko-discount-alert.env"
SERVICE="neko-discount"

[ -r "$ENV_FILE" ] && set -a && . "$ENV_FILE" && set +a

state="$(systemctl is-active "$SERVICE" 2>/dev/null || true)"
tail_log="$(journalctl -u "$SERVICE" -n 8 --no-pager -o cat 2>/dev/null | tail -c 1200 || true)"

payload=$(python3 - "$SERVICE" "$state" "$tail_log" <<'PY'
import json, sys
service, state, log = sys.argv[1], sys.argv[2], sys.argv[3]
print(json.dumps({
    "content": f"🔴 **{service}** is `{state}` on the VPS.\n```\n{log[-900:]}\n```",
    "username": "Kukuru watchdog",
}))
PY
)

if [ -n "${ALERT_WEBHOOK_URL:-}" ]; then
  curl -fsS -m 10 -H 'Content-Type: application/json' -d "$payload" "$ALERT_WEBHOOK_URL" >/dev/null \
    && echo "alert sent to Discord" \
    || echo "failed to send Discord alert" >&2
else
  echo "ALERT_WEBHOOK_URL not configured; service $SERVICE is $state" >&2
fi
