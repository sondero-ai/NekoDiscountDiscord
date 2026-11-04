#!/usr/bin/env bash
# NekoDiscount bot: store the Discord token and (re)start the systemd service.
# Usage: ./setup.sh
# The token is read silently from the terminal and never echoed or logged.
set -euo pipefail

SERVICE="neko-discount"
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$APP_DIR/.env"
LOG_FILE="$APP_DIR/logs/bot.log"
READY_MARKER="is active!"

die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

pick_sudo() {
  if [ "$(id -u)" -eq 0 ]; then SUDO=""
  elif sudo -n true 2>/dev/null; then SUDO="sudo"
  else die "need passwordless sudo (or run as root) to manage $SERVICE.service"; fi
}

stop_with_help() {
  printf '\n--- last 25 journal lines ---\n' >&2
  $SUDO journalctl -u "$SERVICE" -n 25 --no-pager >&2 2>/dev/null || true
  printf '\nIf you see "Improper token" / "LoginFailure": the token is wrong or was reset.\n' >&2
  printf 'Generate a new one: Discord Developer Portal -> NekoDiscount -> Bot -> Reset Token.\n' >&2
  exit 1
}

printf 'NekoDiscount bot setup\n'
printf '  project : %s\n' "$APP_DIR"
printf '  service : %s.service\n\n' "$SERVICE"

[ -x "$APP_DIR/.venv/bin/python" ] || die "venv missing: run 'uv venv --python /usr/bin/python3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt'"

pick_sudo

# Keep existing values, only rewrite the token line. Never print the old token.
if [ -f "$ENV_FILE" ]; then
  CURRENT_OK="yes"
  grep -q '^DISCORD_TOKEN=.\+' "$ENV_FILE" && CURRENT_OK="no-change-needed"
else
  CURRENT_OK="no"
fi

if [ "${CURRENT_OK}" = "no-change-needed" ] && [ "${1:-}" != "--force" ]; then
  printf 'DISCORD_TOKEN already present in .env (pass --force to replace).\n'
else
  printf 'Paste DISCORD_TOKEN (input hidden), then Enter:\n> '
  IFS= read -rs TOKEN || true
  printf '\n'
  [ -n "${TOKEN:-}" ] || die "empty token, nothing changed"
  case "$TOKEN" in
    *[[:space:]]*) die "token contains whitespace, copy it again without spaces" ;;
  esac
  [ "${#TOKEN}" -ge 50 ] || die "token looks too short (${#TOKEN} chars), expected 70+"
  case "$TOKEN" in
    *.*.*) : ;;
    *) die "token format unexpected (expects 3 dot-separated parts)" ;;
  esac

  install -m 600 /dev/null "$ENV_FILE.tmp"
  if [ -f "$ENV_FILE" ]; then
    grep -v '^DISCORD_TOKEN=' "$ENV_FILE" > "$ENV_FILE.tmp" || true
  fi
  printf 'DISCORD_TOKEN=%s\n' "$TOKEN" >> "$ENV_FILE.tmp"
  mv "$ENV_FILE.tmp" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  unset TOKEN
  printf 'Token stored in %s (mode 600).\n' "$ENV_FILE"
fi

printf 'Reloading systemd and starting %s.service...\n' "$SERVICE"
$SUDO systemctl daemon-reload
$SUDO systemctl restart "$SERVICE"

printf 'Waiting for login'
RESULT="timeout"
for _ in $(seq 1 30); do
  sleep 1
  if $SUDO journalctl -u "$SERVICE" --since '-90s' --no-pager 2>/dev/null | grep -qF "$READY_MARKER"; then
    RESULT="ready"; printf '.\n'; break
  fi
  printf '.'
done
[ "$RESULT" = "ready" ] || printf '\n'

echo
systemctl is-enabled "$SERVICE" >/dev/null 2>&1 && printf 'enabled : yes\n' || printf 'enabled : NO\n'
printf 'state   : %s\n' "$(systemctl is-active "$SERVICE" 2>/dev/null || true)"

if [ "$RESULT" != "ready" ]; then
  stop_with_help
fi

printf '\nOK, bot logged in to Discord.\n'
printf 'Live log: journalctl -u %s -f   |   file log: %s\n' "$SERVICE" "$LOG_FILE"
