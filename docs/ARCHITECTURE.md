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

### Store clients emit data, not sentences

A client never builds text a user reads. Epic reports a promo end date, so the deal carries
`free_until` / `promo_until` as ISO dates and the row builds the sentence at render time, in the
reader's language (`notification_formatter.format_duration` / `format_date`, month names from a
table because the process locale is C). The same applies to genres, prices and tiers: anything
already worded by a store belongs to that store's language, not to the operator's.

### Price history and the all-time low

`data/price_history.json` is `{region: {store: {title: [point, ...]}}}`; one point per game per
day (`{price, date, discount, currency, is_free}`), 50 points per game, 180 days before a game is
forgotten. **`fetch_deals` is the only writer**: every scan that reached the stores appends its
points and saves the file once (`price_history_recorded`), off the event loop. `/cek`, the daily
push and the four-hourly notification check all go through that one path, so history accrues even
if nobody runs a command.

`record_scan` also decides each deal's `is_all_time_low` — **before** appending the current point,
so the price being judged is never part of the baseline it is judged against. The rule: the deal
is an all-time low when a cheaper non-free point already exists; a price that merely repeats a
previous low, or the first price ever seen for a game, is not. The flag lives on the deal row, and
the badge (`📉`) and the notification both read it — nothing recomputes it later, because by then
the current price is in the history.

Numbers are parsed from the price text when the store gives no numeric field, handling both
`$1,234.56` and the Indonesian convention the Steam/Epic clients print (`Rp164.500`, no decimals).

State files that must outlive a restart, all JSON written atomically (`tmp` + `os.replace`):

| File | Holds | Written by |
| --- | --- | --- |
| `notification_state.json` | what was already announced: free-game titles per region, wishlist notification timestamps, all-time-low markers | `services/notification_state.py`, on every change |
| `free_giveaway_state.json` | Steam app ids already announced by the free-to-keep watcher | `tools/free_giveaway_watch.py` |
| `gateway_heartbeat.json` | last gateway heartbeat (read by the healthcheck) | `utils/heartbeat.py` |

Anything a user is told twice is a defect, and a process restart happens on every deploy, so
dedupe state never lives in memory: `NotificationService` keeps it in
`data/notification_state.json`. Before this file existed, each boot treated the currently free
games as new — six identical `New Free Games Available!` pings in one morning, one per restart
(the check loop runs immediately at startup, before its first sleep). A missing or corrupt state
file resets the dedupe instead of raising: losing the record must never stop a real notification.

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
| `data/config.json` | runtime settings, subscriptions, leaderboard | no |
| `data/global_settings.json` | per-user notification subscriptions | no |
| `data/user_settings.json`, `data/wishlists.json` | per-user preferences and wishlists | no |
| `data/deals_cache.sqlite3` | deal cache (one row per key, `CACHE_TTL`) | no |
| `logs/bot.log` | rotating file log | no |

`DISCORD_TOKEN` is read from the environment only; an empty value aborts startup
with `No Discord token found in .env`.

## External APIs

| Store | Endpoint | Notes |
|-------|----------|-------|
| Steam | `store.steampowered.com/search/results/?specials=1` | `cc=<region>`; two sorts (`Discount_DESC`, `Reviews_DESC`) merged, plus `maxprice=free` for giveaways |
| Steam (fallback) | `store.steampowered.com/api/featuredcategories` | only 10 `specials` items and no review data; used when the search parser yields nothing |
| Epic | `store-site-backend-static.ak.epicgames.com/freeGamesPromotions` | free + upcoming |
| GOG | `catalog.gog.com/v1/catalog` | legacy `/games/ajax/filtered` returns HTTP 400; read as two catalog pages (`limit=100`, the largest the endpoint accepts) merged round-robin |

GOG responses already carry a localized price string and a `-NN%` discount
field; the client uses those instead of converting USD manually.

The GOG catalog is read as **two pages of one sort** merged round-robin and deduped by product id
(`CATALOG_SLICES` in `src/api/gog_client.py`). The sort key is a decoy: `sortBy=popularity` and
`sortBy=discount` return the same products in the same order (verified raw, 100 of 100 ids), so a
second sort is one wasted request — the page is what moves the catalogue, and a bigger page beats a
second sort. Each request asks for `CATALOG_PAGE_SIZE = 100` products, the largest page the endpoint
accepts (`limit=150` → HTTP 400); measured on one snapshot: page 1 carries 14 discounted products at
`limit=50` but 33 at `limit=100`, page 2 another 57, with no overlap — 90 candidates for the same two
requests. `limit` on `fetch_deals` is how many deals come back, not how many products are read. A
slice that stops parsing is logged (`gog_catalog_slice_failed`) and the other still answers; only both
failing raises `StoreSchemaChanged`. `fetch_deals(..., sort=...)` still forces a single slice.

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
giveaway) and `sort_by_tier_then_discount` (tier first, discount second). Each store is then
trimmed to a row budget (`STORE_MAX_ROWS`: Steam 20, GOG 28) in a multi-store result, keeping the
best-ranked rows, because both enumerate far more of their catalogue than one listing can hold
(Steam ~200 rows per region, GOG 90 at the current page size) and the deepest catalogue would
otherwise fill all 50 slots. A single-store request skips the budget: its depth is the answer.
Epic's handful always fits.

The tier shows up in both surfaces through one function: `notification_formatter.deal_row`
returns the `(field_name, field_value)` pair every message uses, so a `/cek` row and a push row
for the same game read identically.

```
/cek row                          push row
**Alan Wake**  (linked)           🎲 [**Alan Wake**](https://www.gog.com/en/game/alan_wake)
> 💰 **$1.49** · 🔥 **-85%** · 🎲 GOG      > 💰 **$1.49** · 🔥 **-85%** · 🎲 GOG
> ⭐ **A** · 2.5k ulasan · 🏷️ Action, Horror            > ⭐ **A** · 2.5k ulasan
```

Rules the layout follows:

- **One price shape for every store.** `clean_price_text` strips the discount prefix a store
  embeds in its price string (`Diskon 90% - Rp164.500` → `Rp 164.500`) and evens out the currency
  spacing, so Steam (`Rp164.500`) and GOG (`Rp 21.000`) render the same way. The percentage is
  printed once, as its own token.
- **Nothing a store did not report is printed.** `is_placeholder` drops `Tidak ada info`,
  `Unknown` and friends, so a GOG row without a duration is one line instead of two.
- **Quality line** (`format_quality_line`): `⭐ **A** · 60.4k ulasan`, counts abbreviated by
  `compact_review_count`, labels `field.tier` / `field.reviews`. Empty for rows without review
  data.
- **`/cek` is sectioned**: a summary embed (counts, region, active tier filter, tier spread,
  big image of the top deal) then `🎁 Game Gratis` and `💸 Promo Diskon` pages of
  `ROWS_PER_PAGE = 8` rows. Page numbers count detail embeds only, so the summary is not
  "page 1" of a set it does not belong to.
- **Colours signal content**: green for a free page, red for a page holding an S-tier row or one
  at `BIG_DISCOUNT = 80`% off, blurple otherwise.
- **Counts inflect**: `get_count_message` in `src/locales` picks `<key>_one` when the language
  defines it, which is how English stops saying "1 free games"; Indonesian keeps the plural key.
- **Every string is localized.** The push reads `embed.daily_title`, `embed.daily_desc`,
  `footer.daily_more`, `footer.daily_region`, `footer.daily_hint` — no hardcoded `Harga` /
  `Diskon` left in `scheduler.py`.
- **Limits checked with live data**: 8 rows per embed is well inside Discord's 25-field and
  6000-character budget (measured: ≤ 1 503 characters per embed over 50 live deals).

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
