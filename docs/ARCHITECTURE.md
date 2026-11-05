# Architecture

NekoDiscount is a single-process Discord bot that scrapes three game stores,
caches what it finds, and serves the results through slash commands and a daily
push into subscribed channels.

```
main.py                  entry point: dotenv, logging, run_bot()
src/bot.py               NekoBot(commands.Bot): extensions, tree sync, events
src/cogs/                one Cog per command group (slash commands only)
src/services/            business logic: deal pipeline, scheduling, notifications
src/api/                 store clients (Steam, Epic, GOG) + shared HTTP base
src/models/              Deal / WishlistItem dataclasses
src/ui/                  Discord-facing pieces: pagination, autocomplete, views, embeds
src/content/             static copy: help text and command descriptions
src/utils/               config, logging, rate limiting, config rendering
src/config/              runtime path resolution (NEKO_DATA_DIR, legacy migration)
src/constants/           API endpoints, colors, emojis, defaults
src/locales/             en / id message catalogues
```

## Request path

```
/discount  ->  src/cogs/discount.py (Cog)
           ->  src/services/deal_pipeline.py      fan-in from all stores
           ->  src/api/{steam,epic,gog}_client.py per-store HTTP + parsing
           ->  src/services/deal_filters.py       free/genre/search/discount/tier predicates
           ->  src/services/cache.py              cache hit avoids re-scan
           ->  src/ui/pagination.py               embed rendering
```

Every layer only talks to the layer below it. Cogs never call `aiohttp`
directly; API clients never format Discord embeds.

There is exactly one parser per store, and no compatibility shims: import from
`deal_pipeline`, `deal_filters` or the client directly. `format_price_by_region`
exists once, on `BaseAPIClient`.

```
deal_pipeline.fetch_deals()
  -> SteamClient/EpicClient/GogClient.fetch_deals()   HTTP + parsing
  -> deal_filters.apply_genre_filter / is_free_deal   pure predicates
  -> src/services/cache.py                             sqlite cache read/write
```

`tests/test_store_golden.py` replays recorded API payloads through this whole
path and compares byte-for-byte against `tests/fixtures/expected_deals.json`.
Regenerate with `python tools/update_store_golden.py`, verify with `--check`.

## Cache

Deals are cached in `data/deals_cache.sqlite3` (`src/services/cache.py`): one row per
cache key holding a JSON payload, `created_at` and its own `ttl_seconds`. Expiry is a
row delete, not a workbook rewrite, and the healthcheck reports the hit/miss counters.
A database that fails `PRAGMA quick_check` is moved aside as
`<file>.corrupt-<timestamp>` and rebuilt, because a damaged cache should cost a
re-scan, not a crash.

## Health surface

Two artefacts answer "is the bot actually working?":

- `data/gateway_heartbeat.json` — written by `on_ready` and refreshed every 5 minutes
  (`src/utils/heartbeat.py`). A live process with a stale heartbeat means the gateway
  session dropped.
- `python -m src.healthcheck` — checks token, data directory, cache workbook, heartbeat
  and one cheap request per store. Exit 0 when all pass, 1 otherwise. `--json` prints a
  single `HEALTHCHECK_JSON {...}` line (startup logging also writes to stdout, so the
  sentinel is what a consumer greps); `--no-network` skips the store probes.

`scripts/neko-watchdog.sh` runs the healthcheck when the unit is up, prints nothing
while healthy, and otherwise reports exactly which check failed. The Hermes cron job
`neko-discount watchdog` calls it every 15 minutes and delivers the output verbatim.

Store faults are distinguishable in the journal: clients raise `StoreError`,
`StoreRateLimited` (429, with `retry_after`) or `StoreSchemaChanged` (payload no longer
has the shape we parse), the pipeline logs `<store>_fetch_failed` with the class and
status, and keeps the deals from the stores that did answer.

## Runtime state

Every writable file goes through `src/config/paths.py`:

```
data_file("config.json")  ->  $NEKO_DATA_DIR/config.json  (default: <project>/data/config.json)
```

`main.py` creates the directory, then migrates state files left in the working
directory by older releases: copy, size-check, then move the original into
`data/backup-<timestamp>/`. `.env` is also resolved by absolute path, so
`cd /tmp && python /path/to/main.py` behaves exactly like the systemd unit.

## Extension loading

`NekoBot.setup_hook()` runs once at login and:

1. configures Discord logging when `ADMIN_CHANNEL_ID` is set;
2. sets the UI theme and loads the language catalogues;
3. `await self.load_cogs()` — every module in `src/cogs/` exposes
   `async def setup(bot)` and is loaded with `bot.load_extension`;
4. syncs the slash command tree and logs the command count.

A failing cog is logged and skipped: one broken module must not take the bot
offline. `tools/dump_commands.py` loads all cogs **without** connecting to
Discord and dumps the command tree — used as a regression check when
refactoring.

## Background work

Long-running tasks are owned by services, not cogs:

- `services/scheduler.py` — daily deal push loop, waits until `UPDATE_HOUR`
  (default 09:00) in the process timezone. The systemd unit pins
  `TZ=Asia/Jakarta`, so "09:00" means WIB.
- `services/notification_service.py` — subscription checks and wishlist hits.
- `services/notification_scheduler.py` — start/stop and the periodic loop.
- `services/notification_formatter.py` — embed layout for each notification type.
- `services/notification_sender.py` — per-channel send and its error handling.
- `services/price_history.py` — per-title price tracking for all-time-low flags.

Tasks are created inside an async context (cog load or `on_ready`), never at
import time.

## Settings writes

Cogs validate nothing beyond the shape of the argument: `services/user_preferences.py`
owns the rules (valid regions, 1..100 bounds, theme names) and the persistence, so
`/setregion`, `/setdiscount`, `/setscan` and `/settheme` share one implementation and
one set of tests. Changing the region clears the deal cache because prices are cached
with the currency baked in.

## State and configuration

Precedence: environment (`.env`) → `config.json` → `src/constants/defaults.py`.

| Path | Purpose | Committed |
|------|---------|-----------|
| `.env` | `DISCORD_TOKEN`, optional overrides | no (mode 600) |
| `config.json` | runtime settings, subscriptions, leaderboard | yes |
| `global_settings.json` | per-user notification subscriptions | yes |
| `user_settings.json`, `wishlists.json` | per-user preferences and wishlists | yes |
| `cache_data.xlsx` | deal cache (one sheet per cache key, TTL 1h) | no |
| `logs/bot.log` | rotating file log | no |

`DISCORD_TOKEN` is read from the environment only; an empty value aborts startup
with `No Discord token found in .env`.

## External APIs

| Store | Endpoint | Notes |
|-------|----------|-------|
| Steam | `store.steampowered.com/search/results/?specials=1` | `cc=<region>`; two sorts (`Discount_DESC`, `Reviews_DESC`) merged, plus `maxprice=free` for giveaways |
| Steam (fallback) | `store.steampowered.com/api/featuredcategories` | only 10 `specials` items and no review data; used when the search parser yields nothing |
| Epic | `store-site-backend-static.ak.epicgames.com/freeGamesPromotions` | free + upcoming |
| GOG | `catalog.gog.com/v1/catalog` | legacy `/games/ajax/filtered` returns HTTP 400; read in two slices (page 1 `sortBy=popularity`, page 2 `sortBy=discount`) merged round-robin |

GOG responses already carry a localized price string and a `-NN%` discount
field; the client uses those instead of converting USD manually.

The GOG catalog is read in **two slices** merged round-robin and deduped by product id
(`CATALOG_SLICES` in `src/api/gog_client.py`): page 1 sorted by popularity, page 2 by discount.
The sort key does not change which products GOG returns first — paging does — so the second slice
is a page fetch, not a second sort. A slice that stops parsing is logged
(`gog_catalog_slice_failed`) and the other still answers; only both failing raises
`StoreSchemaChanged`. `fetch_deals(..., sort=...)` still forces a single slice.

### Steam quality signal and tier

The Steam search row carries `data-ds-appid`, `data-discount`, `data-price-final`
and a review tooltip (`NN% of the N,NNN user reviews`). The client parses those
attributes — not inner text — and adds three keys to the deal dict: `review_count`,
`review_label`, `tier` (`S` ≥100k reviews, `A` ≥10k, `B` ≥1k, `C` below; a negative
label such as `Mixed` demotes one step). Rows formatted as `Rp 0` are recognised as
free by `is_free_deal`, and the `maxprice=free` probe only keeps rows that carry a
discount block, so free-to-play titles are not announced as giveaways.

`deal_pipeline` then applies `apply_quality_filter` (drops Steam rows below 500
reviews or of tier `C`, never touches stores without review data, never drops a live
giveaway) and `sort_by_tier_then_discount` (tier first, discount second). Steam is
capped at `STEAM_MAX_ROWS = 20` per multi-store result, because it enumerates its
whole discounted catalogue while GOG and Epic list one page.

The daily push shows the tier: `notification_formatter.format_tier_line` renders
`> ⭐ **Tier**: A · 12.5k reviews` (labels `field.tier` / `field.reviews`, both
localized; counts abbreviated by `compact_review_count`). It returns an empty string
for rows without review data, so GOG, Epic and giveaway entries keep their old
two-line layout byte for byte.

### Per-store tier scales

GOG's catalog also carries a quality signal — `reviewsCount` and `reviewsRating` (0-50,
stars × 10) — but its counts run one to two orders of magnitude below Steam's (max 16k
on a discounted page, median 1 173). `GogClient` now emits `review_count`,
`review_rating` and `tier`, ranked against GOG's own thresholds in
`src/models/tiers.py` (`S` ≥10k, `A` ≥2k, `B` ≥500; a rating below 35 demotes one step).
Steam keeps `S` ≥100k / `A` ≥10k / `B` ≥1k.

`apply_quality_filter` still judges Steam only. Extending it to GOG would drop most GOG
rows (its whole page fits in Steam's long tail), and GOG supplies the bulk of the push —
GOG's tier affects ordering and the embed line, never inclusion.

## Failure model

- Every API client catches its own exceptions and returns `[]` — one dead store
  degrades the result set, never the command.
- `commands.Bot` global error handlers reply with an ephemeral error embed and
  log the traceback.
- systemd restarts the process on crash (`Restart=always`, `RestartSec=10`) and
  an `OnFailure` hook can post to a Discord webhook (`scripts/notify-failure.sh`).
- Rate limiting (`src/utils/rate_limiter.py`) is per-user and global.
