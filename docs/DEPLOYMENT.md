# Deployment (VPS, systemd)

Target: Ubuntu/Debian VPS, Python 3.12, one systemd unit per bot.

## 1. Prerequisites

```bash
sudo apt-get install -y python3.12 python3.12-venv git
curl -LsSf https://astral.sh/uv/install.sh | sh    # optional, faster installs
```

## 2. Clone and build

```bash
git clone git@github.com:sondero-ai/NekoDiscountDiscord.git /home/boxd/projects/neko-discount
cd /home/boxd/projects/neko-discount
uv venv --python /usr/bin/python3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Use Python 3.12 explicitly. The host default may be newer than some pinned
wheels support, which turns `pip install` into a source build and fails.

## 3. Secrets

```bash
./setup.sh          # prompts for DISCORD_TOKEN with hidden input, writes .env (mode 600)
./setup.sh --force  # replace an existing token
```

`setup.sh` validates the token shape, writes it to `.env`, restarts the unit and
waits for the `is active!` log line before reporting success.

## 4. systemd unit

`/etc/systemd/system/neko-discount.service`:

```ini
[Unit]
Description=NekoDiscount Discord bot (game deals & free games)
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
OnFailure=neko-discount-alert.service

[Service]
Type=simple
User=boxd
Group=boxd
WorkingDirectory=/home/boxd/projects/neko-discount
Environment=TZ=Asia/Jakarta
Environment=PYTHONUNBUFFERED=1
Environment=NEKO_DATA_DIR=/home/boxd/projects/neko-discount/data
ExecStart=/home/boxd/projects/neko-discount/.venv/bin/python main.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

```bash
sudo cp deploy/neko-discount.service /etc/systemd/system/
sudo systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/neko-discount.service
sudo systemctl enable --now neko-discount
```

`TZ=Asia/Jakarta` matters: the daily push fires at `UPDATE_HOUR` computed with
naive `datetime.now()`. Without it, 09:00 becomes 09:00 UTC (16:00 WIB).

`NEKO_DATA_DIR` is where every runtime state file lives (`config.json`,
`user_settings.json`, `global_settings.json`, `wishlists.json`, `feedback.json`,
`cache_data.xlsx`, `price_history.json`). It defaults to `<project>/data`, so the bot
can be started from any working directory. On first start the bot moves any state files
it finds in the working directory into `NEKO_DATA_DIR`, keeping a timestamped copy under
`data/backup-<timestamp>/`, and logs one line per file. If a file exists in both places
it keeps the `NEKO_DATA_DIR` copy and says so — check that log line, because a stale
working-directory copy is the usual cause of "my settings are gone".

## 5. Monitor

```bash
python -m src.healthcheck              # reads the token, data dir, cache, heartbeat, stores
python -m src.healthcheck --json       # one HEALTHCHECK_JSON {...} line for scripts
python -m src.healthcheck --no-network # local checks only, no store requests
./scripts/neko-watchdog.sh             # silent while healthy, precise alert otherwise
```

The watchdog is wired to the Hermes cron job `neko-discount watchdog` (every 15 min),
which delivers its output to Discord. It reports two states:

- `🔴 neko-discount is failed` — the unit is down (with the last 6 journal lines);
- `🟠 neko-discount is running but unhealthy` — the unit is up but a check failed, e.g.
  `gateway_heartbeat: stale: last heartbeat 10800s ago (pid 46486)`.

## 6. Verify

```bash
systemctl is-active neko-discount
journalctl -u neko-discount -n 50 --no-pager | grep -E 'is active|commands synced|ERROR'
```

With a custom data directory, verify the state that was actually loaded:

```bash
ls -la data/
journalctl -u neko-discount -n 60 --no-pager | grep -E 'Data directory|Migrated|kept the data copy'
```

Done means: the unit is `active`, the journal shows
`Bot NekoDiscount#NNNN is active!`, slash commands respond in Discord, and a
deal command returns results from more than one store.

## 6. Upgrade

```bash
cd /home/boxd/projects/neko-discount
git pull
uv pip install --python .venv/bin/python -r requirements.txt   # only if deps changed
sudo systemctl restart neko-discount
journalctl -u neko-discount -n 30 --no-pager
```

Rollback: `git checkout <previous-tag> && uv pip install -r requirements.txt &&
sudo systemctl restart neko-discount`.

## 7. Crash alerts

```bash
sudo install -m 755 scripts/notify-failure.sh /usr/local/bin/neko-discount-alert
sudo tee /etc/neko-discount-alert.env >/dev/null <<'EOF'
ALERT_WEBHOOK_URL=https://discord.com/api/webhooks/xxx/yyy
EOF
sudo chmod 600 /etc/neko-discount-alert.env
```

Create `/etc/systemd/system/neko-discount-alert.service`:

```ini
[Unit]
Description=Notify Discord when neko-discount fails

[Service]
Type=oneshot
ExecStart=/usr/local/bin/neko-discount-alert
```

`sudo systemctl daemon-reload` after installing. Without the env file the hook
only logs to the journal.

## 8. Docker (optional)

The unit above is the production path. For another host:

```bash
docker build -t neko-discount-bot .
docker run -d --name neko-discount --env-file .env -e TZ=Asia/Jakarta \
  -v "$PWD/logs:/app/logs" -v "$PWD/cache_data.xlsx:/app/cache_data.xlsx" neko-discount-bot
```
