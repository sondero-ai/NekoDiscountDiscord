# AGENTS.md — NekoDiscount

Project instructions for AI coding agents (Hermes, Claude Code, Codex, Cursor). Keep this
file short: it is injected into the system prompt on every turn, and Hermes truncates any
context file over the configured cap (20k chars minimum).

## What this is

`NekoDiscount` — a single-process Discord bot that scrapes Steam, Epic Games Store and GOG
for discounts and free games, caches the result, and serves it through 39 slash commands
plus a daily push into subscribed channels. Repo `sondero-ai/NekoDiscountDiscord`, branch
`main`, bot identity `NekoDiscount#5192`.

## Environment

- Python **3.12** via `uv` in `.venv/` — 3.13+ breaks the dev extras pin. Never use system
  `python3` for project commands.
- Entry point `main.py`; the bot runs under systemd unit `neko-discount.service`
  (`User=neko`, `TZ=Asia/Jakarta`, `Environment=NEKO_DATA_DIR=<project>/data`).
- Secrets live in `.env` (`DISCORD_TOKEN` only, mode 600). Settings live in
  `data/config.json` — never put a credential there.
- Runtime state (`config.json`, `user_settings.json`, `wishlists.json`, `feedback.json`,
  `price_history.json`, `deals_cache.sqlite3`, `gateway_heartbeat.json`) is in
  `NEKO_DATA_DIR`, default `<project>/data`, and is git-ignored.
- The VM's egress drops ~a third of new outbound connections in short bursts. A store fetch or a
  healthcheck probe that fails with `status=None` is usually this, not the store: check whether
  other stores failed in the same run before debugging a client. Retries (`API_RETRY_COUNT`,
  `PROBE_ATTEMPTS`) exist for that reason; do not lower them.

## Commands

```bash
make install     # uv venv (3.12) + runtime and dev dependencies
make check       # ruff lint + ruff format --check + mypy + pytest — what CI runs
make test        # pytest only
make run         # run the bot in the foreground (needs .env)

.venv/bin/python -m src.healthcheck              # exit 0 healthy / 1 unhealthy
.venv/bin/python -m src.healthcheck --no-network # token, data dir, cache, heartbeat only
.venv/bin/python tools/update_store_golden.py --check   # golden fixture freshness

sudo systemctl restart neko-discount && systemctl is-active neko-discount
sudo journalctl -u neko-discount -n 50 --no-pager
```

A healthy start ends with `Loaded cog extension: ...` (×18), `Slash commands synced: 39
commands`, `Bot NekoDiscount#5192 is active!`. Never report a restart as successful without
seeing those lines.

GitHub CLI: use `/usr/bin/gh` (the `/usr/local/bin/gh` wrapper is unauthenticated). Pushing
a commit that touches `.github/workflows/*` requires the token to carry the `workflow`
scope.

## Layout

```
main.py                  dotenv + logging + data-dir migration, then run_bot()
src/bot.py               NekoBot(commands.Bot): cog loading, tree sync, tree.on_error
src/cogs/                one Cog per command group — wiring and responses only
src/services/            business logic: pipeline, filters, cache, scheduler, notifications,
                         wishlist, leaderboard, user_preferences, price_history
src/api/                 one HTTP + parsing client per store, over BaseAPIClient
src/models/              Deal / WishlistItem dataclasses
src/ui/                  Discord-facing helpers: pagination, autocomplete, views, embeds
src/content/             static copy (help text, command descriptions)
src/config/paths.py      NEKO_DATA_DIR resolution + legacy state migration
src/utils/               config, logging, rate limiting, security, themes
src/constants/           endpoints, colours, emojis, defaults
src/locales/             en / id message catalogues
tests/                   pytest suite + recorded API fixtures
tools/                   dump_commands.py, baseline_commands.json, update_store_golden.py,
                         probe_steam_source.py (re-measure the Steam deal sources),
                         free_giveaway_watch.py (free-to-keep watcher, dry run by default)
deploy/                  neko-discount.service, neko-free-giveaway.service + .timer,
                         neko-free-giveaway (wrapper installed as /usr/local/bin/)
docs/                    ARCHITECTURE, OPERATIONS, CONFIGURATION, CONTRIBUTING,
                         design/REFACTOR_BLUEPRINT, design/STEAM_SOURCE_BLUEPRINT
```

## Rules

1. **One parser per store.** Store JSON is parsed only in `src/api/{steam,epic,gog}_client.py`.
   A second implementation is how two contradicting "is this game free" rules appeared.
2. **Cogs wire, services decide.** Validation and persistence belong in `src/services/`
   (`user_preferences.py` for settings), Discord presentation in `src/ui/`, static copy in
   `src/content/`.
3. **No module over 350 lines.** Split by responsibility: state/loop, sending, formatting.
4. **Log events are `snake_case`, no emoji, one line per outcome** — `log_event(logger,
   "cache_miss", key=key)`. Greppability is the reason the format exists; user-facing emoji
   stay in strings sent to Discord.
5. **Errors carry their class.** Clients raise `StoreError` / `StoreRateLimited` /
   `StoreSchemaChanged` (`src/api/errors.py`); the pipeline catches per store, logs
   `<store>_fetch_failed`, and returns the partial result. No blanket `except Exception` in
   a client or a cog.
6. **Credentials never leave `.env`.** Never echo, log or store one; `/reload_config` masks
   values by key name (`src/utils/config_display.py`).
7. **Never change a slash command name, description or parameter.** Users see those strings;
   the baseline is the contract (see gates).

## Gates — both must stay green

- `tests/test_store_golden.py` replays recorded Steam/Epic/GOG payloads (`tests/fixtures/`)
  through clients → pipeline → filters and compares byte-for-byte with
  `tests/fixtures/expected_deals.json`. After an intentional change:
  `python tools/update_store_golden.py`, then **review the diff** — it means user-visible
  output changed.
- `tools/dump_commands.py` prints the command tree without connecting to Discord; compare
  against `tools/baseline_commands.json` with `diff` (39 commands; the baseline holds the full
  objects — description, parameters and choice lists — so a renamed or dropped option fails it).

`tests/conftest.py` sets `NEKO_DATA_DIR` to a per-test temp dir, so tests never touch
`data/`. Test files are named after the module they cover (`test_cogs_<cog>.py`).

## Never do

- Rename or re-describe a slash command, or change its parameters or choice list, without
  regenerating the baseline.
- Move an analysis-only dependency (`pandas`, `openpyxl`) into the runtime dependencies —
  they belong to the `dev` extra; the cache is SQLite via the standard library.
- Hand-edit live state in `data/` (a stale 65-byte `config.json` once made the bot boot with
  zero subscriptions); stop the unit first and keep a `data/backup-<ts>/`.
- Recreate a per-process singleton (`WishlistManager()`, `deal_cache`) — imports must share
  one instance or writes overwrite each other.
- Commit `.env`, `data/`, `coverage.xml`, `.coverage`, or any VPS-specific path/credential.
- Force-push `main` or rewrite pushed history.
- Write a "healthy" report without command output: state the exit code, the healthcheck
  result or the journal lines behind the claim.

## Semantics worth knowing

- Steam deals come from `store.steampowered.com/search/results/?specials=1` (two sorts merged
  round-robin), **not** the featuredcategories carousel, which lists 10 items with no review data
  and is only the logged fallback. Steam rows carry `review_count` / `review_label` / `tier`
  (S ≥100k reviews, A ≥10k, B ≥1k, C below; a negative label demotes one step).
  `deal_pipeline` drops tier-C and sub-500-review Steam rows (`apply_quality_filter`), orders by
  tier then discount, and trims each store to its budget (`STORE_MAX_ROWS`: Steam 20, GOG 28) so
  one catalogue cannot bury the others.
  The daily push renders the tier through `notification_formatter.format_tier_line`
  (`> ⭐ **Tier**: A · 12.5k reviews`); rows without review data get no line, so GOG/Epic
  output stays unchanged.
  Rationale and measurements: `docs/design/STEAM_SOURCE_BLUEPRINT.md`; re-measure with
  `python tools/probe_steam_source.py --region id`.
- A Steam row is a giveaway only when the `maxprice=free` search returns it **with** a discount
  block: a zero price without one is free-to-play (Dota 2, CS2), not a 100%-off promo.
  `is_free_deal` accepts `Rp 0` / `IDR 0` / `$0.00` prices.
- The free-to-keep watcher (`tools/free_giveaway_watch.py`, `neko-free-giveaway.timer`, every 30
  minutes) announces new giveaways in `#promoneko` as NekoDiscount and records their app id in
  `data/free_giveaway_state.json`. Any hand-rolled Discord REST call must send a real `User-Agent`:
  the API edge answers HTTP 403 `error code: 1010` to `Python-urllib/3.x`.
- Tiers are per store: `src/models/tiers.py` holds both scales (Steam 100k/10k/1k review counts,
  GOG 10k/2k/500 plus a rating floor of 35). GOG carries a tier for ordering and display, but
  `apply_quality_filter` only drops Steam rows — GOG's page sits entirely inside Steam's long tail.
- Anything that writes at import time must be redirectable, and the test suite must redirect it:
  `NEKO_DATA_DIR` for state, `NEKO_LOG_DIR` for `logs/bot.log`. Missing the second one made every
  pytest run append to (and rotate) the live log.
- The price history has exactly one writer (`deal_pipeline.fetch_deals` -> `record_scan`) and one
  owner of the all-time-low flag (`record_scan`, decided before the current point is appended).
  Commands and notifications read the flag; they never recompute it from the history, which by then
  already contains the price under test.
- Anything the bot announces repeatedly keeps its dedupe state in a JSON file under `data/`
  (`services/notification_state.py`, written atomically, loaded at construction). In-memory
  dedupe means a deploy re-announces everything: the notification check loop runs immediately at
  startup, so six restarts produced six identical pings before this rule existed.
- Store clients return data, never display text: dates go out as ISO (`free_until`,
  `promo_until`) and `notification_formatter` builds the sentence in the reader's language. A
  localized string inside `src/api/` is a bug (Epic used to emit `Gratis sampai 5 Nov 2026` to
  English readers).
- Message rows are built by `notification_formatter.deal_row` and nothing else: `/cek`, the
  daily push and the notification embeds all call it, so a new surface must not hand-roll a
  second layout. Placeholders (`Tidak ada info`, `Unknown`) are dropped, never printed.
- GOG's catalog is fetched as two pages of one sort at `CATALOG_PAGE_SIZE = 100` (`CATALOG_SLICES`).
  A second sort moves nothing (`popularity` == `discount`, verified raw); a bigger page does, and
  `limit=150` is rejected with HTTP 400.
  merged round-robin by product id. Sorting does not move GOG's page; paging does — page 2 holds
  the discounted titles page 1 buries. `_fetch_products(..., page)` appends `&page=N` itself so
  the CRLF URL builder in `src/constants/api_endpoints.py` stays untouched.
- A game is free only when Epic reports `discountPercentage == 0` or `discountPrice == 0`;
  a 100%-off label on a paid promotion is a discount, not a giveaway.
- `MIN_DISCOUNT` (operator-set, default 50) filters `/cek`, the store commands and the genre listing;
  cache keys include the threshold (`min{n}`), and a region change clears the cache because
  prices carry their currency. The key has no limit in it: the entry is the ranked list and
  the limit is applied on the read, which is why the daily scan can warm it for `/cek`.
- The daily push uses `UPDATE_HOUR` (default 09:00 WIB). Keys in `config.json` that nothing
  reads: `CACHE_CLEANUP_DAYS`, `DEFAULT_REGION`, `AUTO_PROMO_TIME`,
  `DEBUG_MODE`, `DEBUG_INTERVAL`, `LOG_LEVEL` (see `docs/CONFIGURATION.md`). `CACHE_TTL` is
  read at boot and handed to the cache singleton.

## More detail

`docs/ARCHITECTURE.md` (request path, failure model), `docs/OPERATIONS.md` (runbook, log
events, healthcheck, CI watcher), `docs/CONFIGURATION.md` (every key), and
`docs/CONTRIBUTING.md` (the same rules with rationale).
