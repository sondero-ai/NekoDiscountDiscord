# Operations

Runbook for the bot on the VPS. Everything here assumes:

- project root `/home/boxd/projects/neko-discount`
- systemd unit `neko-discount.service`, `User=boxd`, `TZ=Asia/Jakarta`
- state in `data/` (`NEKO_DATA_DIR`), logs in `logs/bot.log` and the journal
- `logs/bot.log` rotates at 5 MiB into `bot.log.1` … `bot.log.5` (`RotatingFileHandler`);
  `NEKO_LOG_DIR` moves the file (the tests and the offline tools point it at a temporary
  directory so a run never touches the live log)

## Restart / stop / status

```bash
sudo systemctl restart neko-discount
systemctl is-active neko-discount
sudo journalctl -u neko-discount -n 50 --no-pager
```

A healthy start ends with these lines in the journal:

```
Loaded cog extension: <cog>            (x18)
Slash commands synced: 39 commands
Bot NekoDiscount#5192 is active!
```

If the journal stops before `is active!`, read the traceback above those lines. The
process is `Restart=always`, so a crash loop shows as repeated start blocks; fix the
cause rather than stopping the unit.

## Health checks

```bash
NEKO_DATA_DIR=/home/boxd/projects/neko-discount/data .venv/bin/python -m src.healthcheck
```

Exit 0 means healthy, exit 1 means at least one check failed; the human output prints one
line per check. Flags:

- `--json` — one line `HEALTHCHECK_JSON {...}` plus the usual log noise; parse the
  sentinel, not the whole stdout.
- `--no-network` — skip the per-store probes (token, data dir, cache, heartbeat only).
- `--region id` — probe prices for a different region.

Checks: `token`, `data_dir`, `cache`, `gateway_heartbeat`, `steam_store`, `epic_store`,
`gog_store`. `gateway_heartbeat` fails when `data/gateway_heartbeat.json` is older than
900 seconds — that is the signal that the gateway session died while the process lives.

Each check carries `transient` in the JSON report, and the document carries
`network_trouble_only`: true when **every** failing check is one the host's flaky egress
explains. The report is what the watchdog reads, so it can tell a dropped connection from a
broken bot.

### This host drops connections in bursts

Measured 2026-11-12: 36% of new outbound connections fail, at both the routing layer
(`Errno 101 Network is unreachable`) and the resolver (`Errno -3`), in bursts from 2s to
12s. It is a property of the boxd microVM's egress, not of the bot or of any store.

Two things absorb it:

- **Retry budget.** `API_RETRY_COUNT=4` with a 0.5s base, and a store probe retries up to 3
  attempts 5s apart when the failure is a dropped connection. A retry is logged as
  `healthcheck_probe_retry`, so a live incident shows as `gog_store: no usable answer
  after 4 attempts (status=None) (retried 2x)`.
- **The watchdog re-checks before it pages.** A `network_trouble_only` failure is probed
  again after 25 seconds; only a failure that survives both rounds is reported, worded as
  "cannot reach the stores".

A *parse* failure is never retried (`StoreSchemaChanged`, or a `StoreError` carrying an HTTP
status): that class will not fix itself, and the watchdog reports it on the first sighting.

## Watchdog

`scripts/neko-watchdog.sh` runs every 15 minutes from Hermes cron. It prints nothing when
the unit is up and the healthcheck passes; on a running-but-unhealthy bot it prints

```
🟠 neko-discount is running but unhealthy
- gateway_heartbeat: stale: ...
```

and when the only failures are dropped connections that survive the re-check:

```
🟠 neko-discount cannot reach the stores — a dropped-connection failure that survived a re-check
- gog_store: StoreError: no usable answer after 4 attempts (status=None) (retried 2x)
```

The systemd unit itself carries `OnFailure=neko-discount-alert.service`, which handles a
dead unit independently of the cron job.

## CI watcher

`scripts/ci-watch.sh`, installed as `/usr/local/bin/gh-ci-watch` and driven by
`gh-ci-watch.timer` every 5 minutes, watches GitHub Actions for this repository:

- while GitHub reports the Actions component as anything but `operational`, it logs
  `waiting for the platform` and does nothing else;
- once operational, it looks at the run for the current `main` head: queued/running runs
  are left alone, a `startup_failure`/`failure` run is rerun (or re-dispatched when it has
  no jobs to rerun), up to 3 attempts;
- a `startup_failure` run has no jobs, so it is never rerun: the watcher dispatches the
  workflow again instead. Retries are counted in the state file (every dispatch resets the
  run's own attempt counter, so that counter cannot bound the loop) and throttled by a
  10-minute cooldown, with at most 3 retries;
- it posts to Discord (webhook `Kukuru CI watcher` in `#cron-jobs`, URL in
  `/etc/neko-discount-alert.env`) only when it acts, when CI goes green, or when it gives
  up after 3 retries. State lives in `~/.hermes/cache/gh-ci-watch-state.json`.

`CI_WATCH_GH`, `CI_WATCH_STATUS`, `CI_WATCH_STATE` and `CI_WATCH_NO_NOTIFY` override the
gh binary, the platform status, the state file and the webhook, which is how
`tests/test_ci_watch.py` exercises every branch without touching GitHub or Discord.

Status: **disabled on 2026-11-04** by operator request — the auto-dispatch loop generated a
GitHub Actions run (and a notification email) every 10 minutes for a head SHA that never
produced a matching run. Re-enable with `sudo systemctl enable --now gh-ci-watch.timer`
after fixing that matching logic.

```bash
sudo systemctl start gh-ci-watch.service     # one tick now
journalctl -u gh-ci-watch.service -n 20 -o cat
systemctl list-timers gh-ci-watch.timer
sudo systemctl disable --now gh-ci-watch.timer   # stop watching
```

`gh` must be authenticated as an account with the `workflow` scope, otherwise a
re-dispatch is rejected: `gh auth refresh -h github.com -s workflow`.

## Free-to-keep watcher

`tools/free_giveaway_watch.py` polls the Steam `specials=1&maxprice=free` search for the
`id` and `us` regions and reports every 100%-off promotion once. One process run is one
poll; `neko-free-giveaway.timer` runs it **every 30 minutes** (systemd, `OnCalendar=*:0/30`,
`AccuracySec=1min`, `RandomizedDelaySec=2min`).

- `neko-free-giveaway.service` — `Type=oneshot`, `User=boxd`, `TZ=Asia/Jakarta`,
  `NEKO_DATA_DIR` pinned, `EnvironmentFile=/home/boxd/projects/neko-discount/.env` (the bot
  token, mode 600 — never printed, never in the journal), wrapper
  `/usr/local/bin/neko-free-giveaway`, `ExecStart=/usr/local/bin/neko-free-giveaway --live`.
- Target channel is pinned in the unit (`FREE_GIVEAWAY_CHANNEL=1567791963397165157`,
  `#promoneko`) and the message is posted **as NekoDiscount**, so it sits with the daily
  push. Set `FREE_GIVEAWAY_WEBHOOK` instead to post through a webhook.
- State: `data/free_giveaway_state.json` (`NEKO_DATA_DIR`), keyed by Steam app id, pruned
  after 120 days, replaced atomically. A dry run never touches it, so a dry run cannot
  swallow a giveaway the live run should announce.
- Exit codes: `0` ok, `2` `--live` with no destination (no valid webhook, no channel+token),
  `3` a post failed — the state is rewritten without that app id, so the next tick retries.
- Delivery is HTTP only; there is no gateway connection, so the unit finishes in about a
  second and holds no memory between runs.

```bash
# install / refresh (unit files live in deploy/)
sudo install -m 755 deploy/neko-free-giveaway /usr/local/bin/neko-free-giveaway
sudo install -m 644 deploy/neko-free-giveaway.service deploy/neko-free-giveaway.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now neko-free-giveaway.timer

systemctl list-timers neko-free-giveaway.timer
sudo systemctl start neko-free-giveaway.service          # one live tick now
journalctl -u neko-free-giveaway.service -n 20 -o cat
sudo systemctl disable --now neko-free-giveaway.timer    # stop the schedule
/home/boxd/projects/neko-discount/.venv/bin/python -m tools.free_giveaway_watch --json   # dry run
```

**Discord REST gotcha:** the API's edge answers HTTP 403 `error code: 1010` to urllib's
default `Python-urllib/3.x` User-Agent. Any hand-rolled REST call (webhook or bot token)
must send a real `User-Agent`; the module does, and `tests/test_free_giveaway_watch.py`
pins it.

Trade-off: the search page only lists a handful of rows per region, so a giveaway that opens
and closes inside two ticks (30 minutes) can be missed. The daily push remains the backstop.

## Log events worth grepping

| Event | Meaning |
| --- | --- |
| `deals_fetch_started` / `deals_fetched` | a pipeline run started / how many deals and how many stores failed |
| `steam_search_started` / `steam_search_parsed` | one Steam search request; `rows=` vs `total_count=` shows whether the parser still matches |
| `steam_search_ok` | merged Steam result: `rows`, `discount_ge50`, `free_rows`, `tier_a_or_s` |
| `steam_free_specials` | 100%-off rows kept after the self-filter |
| `steam_fallback_featured` | the search parser produced nothing; the legacy carousel answered instead |
| `steam_search_sort_failed` | one sort stopped parsing while the other still answered |
| `Skipping GOG product <title>: ...` (WARNING) | one catalogue entry is malformed (e.g. `price` present but null); it is dropped and the rest of the page still parses — a handful per scan is normal |
| `gog_catalog_parsed` | one GOG catalog page parsed: `slice=discount:p1` / `discount:p2`, `products` vs `deals` (expect ~33 / ~57 discounted per 100-product page) |
| `gog_catalog_slice_failed` | one GOG slice stopped parsing while the other still answered |
| `gog_fetch_ok` | merged GOG result: `deals`, `slices`, `failed` |
| `deals_store_capped` | a store was trimmed to its budget (`STORE_MAX_ROWS`: Steam 20, GOG 28) in a multi-store result |
| `<store>_fetch_failed` | that store raised `StoreError`; the other stores still returned data |
| `deals_by_store` | per-store counts after enrichment |
| `deal_filter_applied` | `search_term` / `genre` / `min_discount` / `tier` filter, matched vs total |
| `cache_hit` / `cache_miss` / `cache_stored` | cache decisions, with key and deal count; the stored entry is the ranked list before the caller's limit |
| `cache_ttl_applied` | `CACHE_TTL` from the config was handed to the cache at boot |
| `browse_cache_warmed` | the daily scan filled the `/cek` key for a region from the rows it already held |
| `cache_recovered` | the sqlite file was corrupt, quarantined and rebuilt |
| `price_history_loaded` | the history file was read at boot (also says how many regions) |
| `price_history_recorded` | a scan was appended: `points` added, `games` tracked |
| `price_history_unreadable` / `price_history_invalid` | the history file is corrupt or the wrong shape; the bot starts with an empty history and the `📉` badge stays off until it rebuilds |
| `price_history_save_failed` / `price_history_record_failed` | history could not be written (disk/permissions); the listing is unaffected, the badge and the all-time-low notification will not fire |
| `notification_state_unreadable` / `notification_state_invalid` | the dedupe file is corrupt or the wrong shape; the bot starts with an empty state and re-announces the current free games once |
| `notification_state_save_failed` | dedupe state could not be written (disk/permissions); dedupe then only works until the next restart |
| `cache_cleared` | cache emptied (e.g. after a region change) |
| `healthcheck_probe_retry` (WARNING) | a store probe hit a dropped connection and is being retried: `store`, `attempt`, `of=3`; a probe that then succeeds is a blip, not an incident |
| `gateway_heartbeat` (healthcheck) | age of the last heartbeat |
| `heartbeat_write_failed` | heartbeat could not be written; check `data/` permissions |

```bash
sudo journalctl -u neko-discount --since "1 hour ago" --no-pager | grep -E 'fetch_failed|cache_recovered|Traceback'
```

## Common failures

- **`x_store: no usable answer after 4 attempts (status=None)` for every store at once.**
  The host's egress is dropping connections, not the stores. Confirm with a burst probe
  (`curl` in a loop for a minute: expect a scatter of `000`), then let the retry budget do
  its job; the watchdog only pages when the failure survives its own re-check.
- **Bot online, commands time out.** Gateway session dead. `python -m src.healthcheck`
  reports `gateway_heartbeat: stale`; restart the unit.
- **`/cek` returns nothing.** Check `deals_fetched` for `failed_stores`, then
  `deal_filter_applied filter=min_discount value=N`. `MIN_DISCOUNT` is operator-set
  (`/setdiscount`); a high value filters almost everything out.
- **Prices in the wrong currency.** The region is per user (`/setregion`); a change clears
  the cache. If the cache was restored from a backup, clear it.
- **`journalctl` shows `kept the data copy`.** A legacy state file existed in the project
  root while a copy already lived in `data/`. The `data/` copy wins; the root copy stays.
  Delete the root copy once the content looks right.
- **Unit restarts every 10s.** Read the traceback: `Environment` is `TZ` +
  `NEKO_DATA_DIR`, `DISCORD_TOKEN` comes from `.env`. A missing/invalid token fails before
  any cog loads.

## Token rotation

The token lives only in `.env` (mode 600), never in `config.json`.

```bash
cd /home/boxd/projects/neko-discount
read -rs NEW_TOKEN            # paste, no echo, no shell history
python3 - "$NEW_TOKEN" <<'PY'
import pathlib, sys
p = pathlib.Path(".env")
lines = [f"DISCORD_TOKEN={sys.argv[1]}\n" if line.startswith("DISCORD_TOKEN=") else line for line in p.read_text().splitlines(keepends=True)]
p.write_text("".join(lines)); p.chmod(0o600)
PY
unset NEW_TOKEN
sudo systemctl restart neko-discount
```

`./setup.sh` performs the same update interactively and then waits for `is active!`.

## Backup / restore

State that matters: `data/config.json`, `data/user_settings.json`,
`data/global_settings.json`, `data/wishlists.json`, `data/feedback.json`,
`data/price_history.json`, `data/notification_state.json`,
`data/free_giveaway_state.json`. The cache (`data/deals_cache.sqlite3`) is disposable, and so is
`notification_state.json` in a pinch — losing it re-announces the current free games once.
`price_history.json` is the one file whose loss is not self-healing: the `📉` badge and the
all-time-low notification need a cheaper point than today's to compare against, so a fresh history
mutes them for at least a day.

```bash
tar czf ~/neko-state-$(date +%F).tgz -C /home/boxd/projects/neko-discount/data \
  config.json user_settings.json global_settings.json wishlists.json feedback.json price_history.json \
  notification_state.json free_giveaway_state.json
```

Stop the unit before restoring, and keep the previous `data/` as
`data/backup-<timestamp>/` — the start-up migration already uses that naming.

Those migration directories are one-off: each one holds files the migration moved out of the
working directory, and the migration does not recreate it once the file is gone. They can be
pruned once the `data/` copies are confirmed; the first set was archived to
`/home/boxd/neko-state-backups-2026-11-05.tgz` and removed.