# Security policy

## Reporting a vulnerability

Use GitHub's private vulnerability reporting: open the **Security** tab of this repository and
choose **Report a vulnerability**. Do not open a public issue for anything that could be
exploited, and never paste a live bot token, webhook URL or user data into an issue, a pull
request or a log attached to one.

Expect an acknowledgement within a few days. If the report is valid, a fix lands on `main`
and the advisory is published once a patched version is available.

## Supported versions

Only `main` is supported. There are no long-lived release branches.

## What is in scope

- The bot process: slash command handling, permissions and admin gating, rate limiting,
  input parsing, and the code that stores or renders user data.
- The store clients (`src/api/`) and the deal pipeline (`src/services/`): untrusted input
  comes from the Steam, Epic Games Store and GOG endpoints and must never reach `eval`, a
  shell, an unvalidated log line or an embed without escaping.
- The deployment templates and scripts in `deploy/` and `scripts/`.

## What is not in scope

- The third-party stores and their APIs.
- A self-hosted instance that was configured with a leaked token, a world-readable `.env`
  or an admin role handed to untrusted users.

## Handling secrets

- `DISCORD_TOKEN` belongs in `.env` with mode `600` and nowhere else. `data/`, `.env` and
  `logs/` are git-ignored; a pull request that adds any of them is rejected.
- Webhook URLs are stored in `data/config.json` and redacted by `/reload_config`. Treat them
  as credentials.
- If a token leaks, reset it in the Discord Developer Portal immediately. Rotating the
  token invalidates the old one; the bot logs in again after a restart.
