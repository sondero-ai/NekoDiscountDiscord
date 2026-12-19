# Changelog

All notable changes to Neko Discount Discord Bot will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- **The repo is ready to be public.** History rewritten (`git filter-repo`) to drop runtime
  state that the first commit had carried — `config.json`, `global_settings.json`,
  `user_settings.json`, `wishlists.json`, `logs/bot.log`, `cache_data.xlsx` and every
  `__pycache__/*.pyc` — so the old commits no longer publish user and channel IDs. Tracked
  files use `/opt/neko-discount` and `User=neko` instead of a personal home directory, the
  giveaway unit carries a placeholder channel id, and the README, `LICENSE`, `SECURITY.md`
  and the docs index were rewritten. `clear_cache.py` now calls `deal_cache.clear_all()`
  (it still imported the removed Excel cache), `configuration_guide.md` is gone (it described
  the Excel cache and `.env` keys nothing reads), the design notes live under `docs/design/`,
  and the Dockerfile no longer copies state files that are not in the repo.
- **`/cek` serves every limit from one cache entry, and the daily scan warms it.** The cache
  key carried the region, discount floor and tier but not the limit, while the pipeline stored
  the list after the caller's limit slice: `/cek limit=20` cached 20 rows under
  `all_deals_us_min50_tierall`, so a `/cek limit=50` inside the 15 minute TTL got 20. The
  pipeline now caches the ranked list before the slice and applies the limit on the read; the
  key layout lives in `deal_pipeline.deal_cache_key`. `CACHE_TTL` from the config (3600) was
  never read — the singleton kept its 15 minute default — so `setup_hook` now applies it, and
  `scheduler` writes the `/cek` listing for each region from the rows the daily scan already
  holds (one filter pass, no extra store request), which turns the first `/cek` after the push
  into a cache hit (`browse_cache_warmed`). `ADMIN_CHANNEL_ID` is set to the cron-jobs channel,
  so WARNING and above now reach Discord instead of only the journal.
- **A dropped connection is retried, and the watchdog re-checks before it pages.** The host's
  egress drops 36% of new outbound connections in bursts of 2-12s (measured 2026-11-12, at both
  the routing and the resolver layer), so a store fetch and the readiness probe both failed at
  random and the watchdog reported `gog_store: StoreError: no usable answer after 3 attempts
  (status=None)` for a bot that was working. `API_RETRY_COUNT` is now 4 with a 0.5s base,
  `healthcheck._probe_store` retries a transient failure up to 3 attempts 5s apart
  (`healthcheck_probe_retry`), and every check reports `transient` with a document-level
  `network_trouble_only` flag. `scripts/neko-watchdog.sh` probes a pure network failure a second
  time after 25s and only reports the ones that survive; a parse failure is still reported on the
  first sighting.
- **The Epic giveaway window is localized at render time.** `EpicClient` used to emit the
  sentence `Gratis sampai 18 Nov 2026` inside the deal, so English readers saw Indonesian, and the
  date format was fixed at `%d %b %Y`. The client now reports the promo window as data
  (`free_until` / `promo_until`, ISO dates) and `notification_formatter.format_duration` builds
  the line on the way out: `Free until Nov 5, 2026` for `en`, `Gratis sampai 5 Nov 2026` for `id`,
  month names from a table rather than `strftime` (the process locale is C).
- **Steam deals come from the store search, not the featured carousel.**
  `SteamClient` now queries `store.steampowered.com/search/results/?specials=1` for both
  `sort_by=Discount_DESC` and `sort_by=Reviews_DESC`, merges them round-robin (deduped by
  app id) and falls back to `featuredcategories` only when the search payload stops parsing
  (`steam_fallback_featured`). Measured effect for `region=id`: Steam contributed 1 deal per
  scan before, 20 after the cap (`steam_search_ok rows=193 discount_ge50=89 tier_a_or_s=61`).
- **Deals carry a quality tier.** Steam rows parse `data-discount`, `data-price-final` and the
  review tooltip into `review_count`, `review_label` and `tier` (S ≥100k reviews, A ≥10k,
  B ≥1k, C below; a negative label demotes one step). `deal_pipeline` drops Steam tier-C /
  sub-500-review rows via `apply_quality_filter`, orders the result with
  `sort_by_tier_then_discount` (tier first, discount second), and caps Steam at
  `STEAM_MAX_ROWS = 20` so it cannot bury GOG and Epic.
- **100%-off giveaways are detected.** A third search request with `maxprice=free` keeps only
  rows carrying a discount block (free-to-play titles are rejected) and reports them with
  `is_free=True`, `discount_percent=100`, `price="Gratis!"`. `is_free_deal` now recognises a
  zero price in the local currency (`Rp 0`, `Rp0`, `IDR 0`), not just `$0`.

- **GOG deals carry a tier too, on GOG's own scale.** `GogClient` parses `reviewsCount` and
  `reviewsRating` into `review_count`, `review_rating` and `tier` (`src/models/tiers.py`: GOG
  `S` ≥10k / `A` ≥2k / `B` ≥500, a rating below 35 demoting one step; Steam keeps its 100k/10k/1k
  scale). Ordering and the embed tier line now cover GOG; `apply_quality_filter` still judges
  Steam only, because GOG's entire page sits inside Steam's long tail and it supplies most of the
  push. Live check: `region=id` push field 4 became a GOG title
  (`Painkiller Black Edition — A · 2.5k ulasan`).
- **The GOG catalog is read in two slices, not one.** `GogClient.fetch_deals` merges page 1
  (`sortBy=popularity`) with page 2 (`sortBy=discount&page=2`) round-robin, deduped by product id.
  Measured: the sort key does not move GOG's page (popularity and discount start with the same 50
  products and the same 14 discounted rows); paging does — page 2 adds 22 discounted products.
  GOG deals per region went 14 → 36 (`gog_catalog_parsed slice=popularity:p1 deals=14`,
  `slice=discount:p2 deals=22`, `gog_fetch_ok deals=36 slices=2 failed=0`); a slice that stops
  parsing is logged as `gog_catalog_slice_failed` and the other still answers.
- **The daily push shows the Steam tier.** `format_tier_line` appends
  `> ⭐ **Tier**: A · 12.5k reviews` to Steam entries (review counts abbreviated;
  `field.tier` / `field.reviews` localized in `en` and `id`). Rows without review data
  produce no line, so the GOG/Epic/giveaway layout is unchanged. Verified against live
  data: `region=id` top field `Rust — S · 534k ulasan`, `region=us` top field
  `Borderlands 2 — S · 123k ulasan`; `make check` = 700 passed.

### Removed
- **SteamSpy transport.** Unused `SteamClient._fetch_steamspy_deals`, the `endpoint=` parameter on
  `fetch_deals` / `fetch_steam_deals`, `steam_endpoint` in the pipeline, the `SteamSpyAPI` dataclass
  and its export, two SteamSpy tests and the `steam_top100_us.json` fixture are gone. Store search
  is the only Steam source now.
- **Stale command baseline format.** `tools/baseline_commands.json` stored bare command names while
  `tools/dump_commands.py` emits full objects, so the documented `diff` gate failed on `main`. The
  baseline now holds the full objects (39 commands; descriptions and parameters included).

### Added
- **One message layout for every deal row.** `notification_formatter.deal_row` builds the
  `(name, value)` pair shared by `/cek`, the daily push and the notification embeds: a linked
  bold title, then `> 💰 **$1.49** · 🔥 **-85%** · 🎲 GOG` and a quality line
  (`> ⭐ **A** · 2.5k ulasan · 🏷️ Action, Horror`). Prices use one shape across stores
  (`clean_price_text` strips Steam's embedded `Diskon 90% - ` prefix and evens the currency
  spacing, so `Rp164.500` prints as `Rp 164.500`), placeholder lines (`Tidak ada info`) are
  dropped instead of printed, every title links to its store page, and the push strings moved
  from `scheduler.py` into `src/locales`.
- **`/cek` is sectioned and denser.** A summary embed (counts, region, tier filter, tier spread,
  image of the top deal) precedes `🎁 Game Gratis` and `💸 Promo Diskon` sections at
  `ROWS_PER_PAGE = 8`, so 50 deals take 9 embeds instead of 11. Page numbers count detail embeds
  only — the summary no longer claims to be "page 1". Colours: green for a free page, red for a
  page with an S-tier row or a ≥80% discount.
- **Counts inflect.** `get_count_message` picks the `<key>_one` variant when the language defines
  one, which fixes the English "1 free games"; Indonesian keeps its plural key.
- **`/cek` can be narrowed to a quality tier.** The command gained an optional `tier` choice —
  `all` (default), `S`, `A`, `B` — which keeps rows at or above that tier
  (`apply_tier_filter`). Rows from stores that publish no review count (Epic, live giveaways) are
  never dropped, so a giveaway cannot be hidden by asking for tier `S`. The choice is part of the
  cache key (`all_deals:{region}:min{N}:tier{X}`) and the summary embed shows the active tier.
  `tools/dump_commands.py` now records each parameter's `choices`, so the 39-command baseline
  catches a dropped option as well as a rename.
- `tools/free_giveaway_watch.py` — polls Steam's `specials=1&maxprice=free` search for `id` and
  `us`, dedupes by app id in `data/free_giveaway_state.json` (atomic write, 120-day prune) and
  announces each 100%-off promotion once. Dry run by default (prints, writes nothing); `--live`
  posts as NekoDiscount into `#promoneko`, or through `$FREE_GIVEAWAY_WEBHOOK` when that is set.
  Installed as `neko-free-giveaway.service` + `neko-free-giveaway.timer` (every 30 minutes).
- **Discord REST needs a real `User-Agent`.** The API edge answers HTTP 403 `error code: 1010` to
  `Python-urllib/3.x`, so the watcher's HTTP calls send a `DiscordBot (...)` one — the first live
  tick failed until it did.
- `tests/test_free_giveaway_watch.py` — 27 cases covering state loading, pruning, dedupe across
  regions, dry-run purity, delivery selection, the User-Agent header, and the retry-on-failure
  state.
- `tests/fixtures/steam_search_*.json` — recorded search payloads for `id`/`us`
  (`Discount_DESC`, `Reviews_DESC`, `maxprice=free`) plus `steam_free_*` and
  `steam_featured_*` scenarios in the golden baseline.
- `tools/probe_steam_source.py` — re-runnable comparison of the featured endpoint against the
  store search (the measurement behind `docs/STEAM_SOURCE_BLUEPRINT.md`).

### Fixed
- **A GOG catalogue entry with a null `price` no longer kills the store.** `product.get("price", {})`
  returns `None` — not `{}` — when the key exists with a null value, so `_parse_discount` raised
  `AttributeError: 'NoneType' object has no attribute 'get'`, the page failed, and every deal from
  that page was lost (the watchdog caught it as `gog_store: AttributeError`). The parser now rejects
  a non-dict price block per product, tolerates a null `finalMoney`, and catches `AttributeError` /
  `KeyError` in the per-product guard so one bad entry cannot take the whole store down.
- **The log rotates, and the tests no longer write into it.** `logs/bot.log` was a plain
  `FileHandler` that had reached 20 MiB with no rotation and no cap, on a host that bills per GiB
  written. It is a `RotatingFileHandler` now (5 MiB, five files). The test suite and
  `tools/update_store_golden.py` also opened the live log — importing `src.utils.logger` writes a
  start-up line — so `NEKO_LOG_DIR` was added and both point it at a temporary directory.
- **The price history is actually written, and the all-time-low badge means something.**
  `data/price_history.json` never existed: points were only appended from `/cek` and flushed every
  *tenth* point *per game*, so a game seen once was never persisted, and `is_all_time_low` returned
  `True` for a game with no history at all while returning `False` for a genuine new low (the
  current price was already inside the history it was compared against). Now `fetch_deals` records
  every scan — `/cek`, the daily push and the four-hourly check all pass through it — one write per
  scan, at most one point per game per day, 50 points per game, 180 days before a game is
  forgotten. The flag is decided before the point is appended: an all-time low needs a cheaper
  non-free point to exist, so a new low is flagged and a repeated low is not. Price parsing learned
  the Indonesian convention (`Rp164.500` is 164500, not 164.5) and strips Steam's embedded
  `Diskon 50% - ` prefix.
- **Notification dedupe survives a restart.** `services/notification_state.py` persists what was
  already announced (free-game titles per region, wishlist timestamps, all-time-low markers) to
  `data/notification_state.json`, written atomically and loaded at construction. Previously the
  state was in-memory only and the check loop runs immediately at startup, so every restart
  re-announced the same free game — measured on 2026-11-05: six identical
  `New Free Games Available!` messages for `Sorry We're Closed`, each pinging the subscriber. The
  per-region free-game set is also fixed: one shared set let the last region checked overwrite the
  others. A missing or corrupt file resets the state rather than raising.

## [2.1.0] - 2026-11-04

### Changed
- **Each store has a row budget in a multi-store result.** GOG read two 100-product pages and
  filled 46 of the listing's 50 slots, leaving Epic and Steam a handful. `STORE_MAX_ROWS` caps every
  store the same way (`Steam: 20`, `GOG: 28`), keeping the best-ranked rows — the deals are ordered
  before the cap, so a store loses its worst rows, not an arbitrary slice. A single-store request
  (`/cek store:gog`) skips the budget.
- **GOG catalog pages are read at the endpoint's maximum page size.** The two slices were
  `limit=50` pages (`popularity` page 1 + `discount` page 2); the sort key moves nothing — a raw
  check shows `popularity` and `discount` return the same 100 ids in the same order — while a bigger
  page does. `CATALOG_PAGE_SIZE = 100` (the endpoint rejects `limit=150` with HTTP 400) and
  `CATALOG_SLICES = (("discount", 1), ("discount", 2))`: same two requests per region, 90 discounted
  candidates instead of 33 (page 1: 14 -> 33, page 2: 19 -> 57, no overlap). `limit` on
  `fetch_deals` still means how many deals come back.
- **One parser per store**: store parsing now lives only in
  `src/api/{steam,epic,gog}_client.py`. The duplicated implementations in
  `src/services/fetch_deals.py` are gone; orchestration moved to
  `src/services/deal_pipeline.py` and the free/genre/search/discount predicates to
  `src/services/deal_filters.py`. The old import paths are gone, not aliased.
- **Golden store baseline**: `tests/test_store_golden.py` replays recorded Steam, Epic
  and GOG payloads for `us` and `id` through the whole pipeline and compares the output
  byte-for-byte against `tests/fixtures/expected_deals.json`. Regenerate with
  `python tools/update_store_golden.py`, verify with `--check`.
- **Cache is SQLite, not Excel**: `src/services/cache.py` replaces the pandas workbook
  with a `CacheBackend`/`SqliteCacheBackend` pair (one row per key with its own TTL,
  hit/miss counters, `aget`/`aset` wrappers, quarantine-and-rebuild on a corrupt file).
  `/cek` and friends no longer pay a full workbook load on every cache hit.
  `src/utils/excel_cache.py` is deleted and `pandas` / `openpyxl` moved to the `dev`
  extra - they are no longer imported at runtime.
- **Feedback CSV export** uses the standard library `csv` module instead of a pandas
  DataFrame.
- **Failures are no longer silent**: store clients raise `StoreError` /
  `StoreRateLimited` / `StoreSchemaChanged` instead of returning an empty list, the
  pipeline logs `<store>_fetch_failed` with the error class and HTTP status and still
  returns the deals from the stores that answered, and `fetch_deals(..., failures=[])`
  reports which stores failed.
- **Greppable log events**: `src/utils/logger.py` gained `log_event()` and emits
  `event key=value` lines with no emoji for every store fetch, cache hit/miss, filter
  and command failure; the log file now resolves under the project root.
- **Readiness probe + watchdog**: `python -m src.healthcheck` checks token, data
  directory, cache workbook, gateway heartbeat and one request per store (exit 0/1,
  `--json` prints a single `HEALTHCHECK_JSON {...}` line, `--no-network` skips the
  probes); `on_ready` writes `data/gateway_heartbeat.json` and refreshes it every five
  minutes; `scripts/neko-watchdog.sh` now reports a running-but-unhealthy bot, not just
  a dead unit.
- **Runtime state has one home**: `src/config/paths.py` resolves `config.json`,
  `user_settings.json`, `global_settings.json`, `wishlists.json`, `feedback.json`,
  `cache_data.xlsx` and `price_history.json` inside `NEKO_DATA_DIR` (default
  `<project>/data`), so the bot behaves the same whatever the working directory is.
  On start it migrates state files left in the working directory, keeping a copy under
  `data/backup-<timestamp>/`, and `.env` is loaded by absolute path.
  Operational note: if a file exists in both places the `NEKO_DATA_DIR` copy wins and
  the journal logs `kept the data copy`.

- **Names and file sizes (R5)**: `src/cogs/test_scheduler.py` became
  `scheduler_commands.py` (`/test_scheduler` unchanged), `help_command.py` keeps only the
  command wiring with the copy in `src/content/help.py`, and
  `notification_service.py` split into `notification_scheduler.py` (start/stop/loop),
  `notification_sender.py` (per-channel send) and `notification_formatter.py` (embeds).
  Discord-facing helpers moved to `src/ui/` (autocomplete, wishlist views, theme
  preview, error embed) and preference validation/persistence to
  `src/services/user_preferences.py`. No module in `src/` exceeds 350 lines.
- **One `format_price_by_region`**: the duplicate price formatter is gone; only
  `BaseAPIClient` formats prices.

### Security
- **The bot token can no longer be written to disk**: `config.json` is no longer
  seeded with `DISCORD_TOKEN`, a leftover value is stripped on load, and every
  runtime state file (`config.json`, `user_settings.json`, `global_settings.json`,
  `wishlists.json`, `feedback.json`, `cache_data.xlsx`, `data/`) is now git-ignored
  and untracked.
- **Bot-wide admin gating**: commands that mutate process-global state
  (`/webhook_add`, `/webhook_remove`, `/webhook_list`, `/webhook_test`,
  `/setdiscount`, `/setscan`, `/settheme`, `/reload_config`) now require the caller
  to be listed in `ADMIN_IDS` instead of accepting any guild administrator.
- **Credential redaction in `/reload_config`**: token, webhook and secret values are
  masked in the change summary.
- **Webhook URL validation**: only canonical
  `https://discord.com/api/webhooks/<id>/<token>` URLs are accepted, and
  `/webhook_add` reports a rejected URL instead of silently storing it.
- Privacy policy no longer claims encryption and points at the real
  `/remove_my_data` command.

### Fixed
- The free-game notification no longer uses a hardcoded 80% discount threshold; it reads
  the operator setting (`MIN_DISCOUNT`) like every other command.
- `/reload_config` actually reloads: the loaders' return values are assigned back
  instead of being discarded.
- `/setdiscount` now drives the minimum discount used by `/cek`, `/toko` and the
  genre listing; cache keys include the threshold so a change is not served from a
  stale entry.
- The daily update no longer raises
  `RuntimeError: dictionary changed size during iteration` when more than one
  subscribed channel is missing.
- The wishlist cog shares the single `WishlistManager` singleton with the
  notification service, so both read and write the same data.
- `/gratis` only lists real giveaways: Epic returns every running sale in
  `promotionalOffers`, so a promotion block alone is no longer treated as free —
  only a 0% `discountPercentage` (or a zero `discountPrice`) qualifies. Not-yet-
  started giveaways are dropped at the source, `is_free_deal` replaces four
  separate string checks, and live promos show their window
  (`Gratis sampai 05 Nov 2026`, `Promo sampai 10 Nov 2026`).

### Changed
- One shared `ExcelCache` instance replaces the four per-module ones, every cache
  read/write runs off the event loop via `asyncio.to_thread`, and expired sheets
  are pruned once per scheduler cycle (`clear_expired` was never called and its
  implementation never persisted the deletions).
- The rate limiter prunes idle per-user buckets, so `user_limits` no longer grows
  with every user that ever ran a command.

---

## [2.0.0] - 2026-11-04

### Added
- **CI pipeline** (`.github/workflows/ci.yml`): ruff lint and format check, mypy,
  pytest with coverage, and a Docker image build.
- **Build and container tooling**: `Dockerfile`, `.dockerignore`, and a `Makefile`
  with `install`, `fmt`, `lint`, `type`, `test`, `coverage`, `check`, `run` and
  `clean` targets.
- **Deployment assets**: `deploy/neko-discount.service` systemd unit and
  `scripts/notify-failure.sh`, wired through `OnFailure`, to post crash alerts
  to a Discord webhook.
- **Documentation**: `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md` and
  `CONTRIBUTING.md`.
- **Command-tree regression check**: `tools/dump_commands.py` loads every cog
  without connecting to Discord, and `tools/baseline_commands.json` pins the
  39 slash commands.
- **`.gitignore`** covering the virtualenv, `.env`, bytecode and log files.

### Changed
- **`pyproject.toml` rewritten** from the python-template stub into real project
  metadata for `neko-discount-bot` 2.0.0, with runtime dependencies, ruff, mypy,
  pytest and coverage configuration, and a `dev` extra.
- **Dependencies upgraded**: discord.py 2.5.2 → 2.7.1, pandas 2.1.4 → 3.1.0,
  aiohttp 3.9.1 → 3.14.5, pillow 10.1 → 13.0, psutil 5.9.5 → 7.2.2,
  python-dotenv 1.0 → 1.2.4, beautifulsoup4 4.12.2 → 4.15.0, plus openpyxl 3.1.5,
  aiolimiter 1.3.0, colorlog 6.12.0 and pytz 2025.2.
- **Command layer moved to cogs**: command modules under `src/commands/` became
  one Cog per command group in `src/cogs/`; `NekoBot` moved to `src/bot.py` and
  `main.py` is now a thin entry point.
- **GOG parsing consolidated** in `src/api/gog_client.py`; `services/fetch_deals.py`
  no longer carries a second GOG parser.
- **Repository hygiene**: `__pycache__/`, `logs/` and `cache_data.xlsx` are no
  longer tracked.

### Fixed
- **GOG integration migrated off the dead legacy endpoint**
  (`www.gog.com/games/ajax/filtered`, HTTP 400) to `catalog.gog.com/v1/catalog`.
  The client uses the catalog's localized pricing (IDR for region `id`) instead
  of converting USD manually.
- **GOG discounts no longer reported as 0%**: parsing the display price string
  overwrote the computed discount. The store-reported discount is kept and price
  parsing is only a fallback.
- **Daily scheduler no longer crashes on the last day of a month**: the next run
  was built with `now.replace(day=now.day + 1)` and is now computed with
  `timedelta`.

### Removed
- Duplicated GOG request and parsing code in `src/services/fetch_deals.py`.
- Placeholder python-template metadata from `pyproject.toml`.

---

## [1.3.0] - 2025-12-26

### Added
- **New `src/constants/` module** - Centralized all constant values
  - `api_endpoints.py` - All API URLs for Steam, Epic Games, GOG, and SteamSpy
  - `colors.py` - Discord embed colors with `EmbedColors` class and `get_store_color()` method
  - `emojis.py` - All emoji definitions with `Emojis` class and `get_store_emoji()` method
  - `defaults.py` - Default configuration values with `DefaultConfig` dataclass

- **New `src/locales/` module** - Multi-language support system
  - `en.py` - English language messages (100+ message keys)
  - `id.py` - Indonesian language messages (100+ message keys)
  - `get_message()` function with string interpolation support

- **New `src/models/` module** - Data models with type hints
  - `deal.py` - `Deal` dataclass for game deals with `to_dict()` and `from_dict()` methods
  - `wishlist_item.py` - `WishlistItem` dataclass for wishlist entries

- **New `src/api/` module** - Dedicated API client wrappers
  - `base_client.py` - `BaseAPIClient` with retry logic and error handling
  - `steam_client.py` - `SteamClient` for Steam Store and SteamSpy APIs
  - `epic_client.py` - `EpicClient` for Epic Games Store API
  - `gog_client.py` - `GogClient` for GOG Store API

- **Property-based tests** using Hypothesis library
  - Locale completeness and interpolation tests
  - Data model round-trip consistency tests
  - Rate limiter configuration tests
  - Store color and emoji consistency tests
  - Default values application tests

### Changed
- **Refactored `src/utils/embed_styles.py`** - Now imports colors and emojis from constants module
- **Refactored `src/services/fetch_deals.py`** - Uses new API clients and Deal model
- **Refactored `src/services/wishlist.py`** - Uses WishlistItem model and defaults from constants
- **Refactored `src/utils/rate_limiter.py`** - Reads rate limit values from constants/defaults
- **Refactored `src/utils/config_manager.py`** - Uses defaults from constants module
- **Refactored `src/services/notification_service.py`** - Uses constants and locales
- **Updated all command files** to use `get_message()` for user-facing text:
  - `deal_commands.py`
  - `wishlist_commands.py`
  - `settings_commands.py`
  - `help_command.py`
- **Updated `main.py`** - Imports from new module structure
- **Updated all `__init__.py` files** - Proper exports for public interfaces

### Removed
- Hardcoded API URLs from `fetch_deals.py` (moved to `api_endpoints.py`)
- Hardcoded colors from `embed_styles.py` (moved to `colors.py`)
- Hardcoded emojis from `embed_styles.py` (moved to `emojis.py`)
- Hardcoded default values scattered across files (moved to `defaults.py`)
- Hardcoded messages from command files (moved to locales)

### Technical Improvements
- All new modules have comprehensive docstrings
- Type hints added to all new functions and classes
- Consistent import structure using absolute imports
- No circular import dependencies
- Better separation of concerns between modules

---

## [1.2.0] - 2025-01-XX

### Added
- Multi-language support (English & Indonesian)
- Personal notification system (`/subscribe`, `/unsubscribe`)
- Channel subscription for daily updates (`/channel_subscribe`)
- All-time low price detection
- Price history tracking
- Webhook integration for big deals
- Rate limiting system
- Excel-based caching system
- Theme customization (colorful, dark, minimal)
- Privacy controls (`/privacy`, `/remove_my_data`)
- Feedback system (`/feedback`)

### Changed
- Improved embed styling with consistent colors
- Better error handling and logging
- Enhanced pagination for deal listings

### Fixed
- Various bug fixes and performance improvements

---

## [1.1.0] - 2024-XX-XX

### Added
- Wishlist functionality (`/wishlist`, `/addgame`, `/removegame`)
- Store-specific commands (`/steam`, `/epic`, `/gog`)
- Genre filtering (`/filtergenre`)
- Region-based pricing (`/setregion`)
- Discount filtering (`/diskon`)

### Changed
- Improved deal fetching from multiple stores
- Better price formatting for different regions

---

## [1.0.0] - 2024-XX-XX

### Added
- Initial release
- Basic deal checking (`/cek`)
- Free games listing (`/gratis`)
- Help command (`/help`)
- About command (`/about`)
- Basic configuration system

---

## Legend

- **Added** - New features
- **Changed** - Changes in existing functionality
- **Deprecated** - Soon-to-be removed features
- **Removed** - Removed features
- **Fixed** - Bug fixes
- **Security** - Security improvements

## Release notes

2.1.0 is the refactor release: one parser per store behind a golden gate, runtime state in
`NEKO_DATA_DIR`, a healthcheck the watchdog can read, a SQLite cache, typed store errors,
and no module over 350 lines. The 39 slash commands keep their names, descriptions and
parameters.
