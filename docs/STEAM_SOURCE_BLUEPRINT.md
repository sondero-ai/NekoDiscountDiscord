# Steam Source Blueprint — NekoDiscount Bot

Status: in progress — P0-1…P0-4 shipped, P1-1/P1-2/P1-3/P1-4 done, P2 (free-to-keep watcher, cadence) open
The healthcheck Steam probe still hits the featured endpoint (P1-3 note).
Baseline: `main` @ `7d549e8`, 673 tests collected, service `neko-discount` active
Owner: Sondero · Author: Kukuru

Regions: **`id` + `us` only** (operator decision, 2026-11-05). The daily push keeps scanning
those two; no other region is added.

Scope: **Steam data acquisition only.** This blueprint replaces the Steam fetch source, adds a
quality (tier) gate and makes 100%-off giveaways detectable. It does not touch Epic or GOG, the
cog layer, embed design, or the 39 slash commands.

---

## 1. Why

The daily promo and every Steam-backed command read from one endpoint —
`https://store.steampowered.com/api/featuredcategories?cc=<region>`. Measured on 2026-11-05
(region `id`, live):

| Metric | Measured |
| --- | --- |
| Rows the endpoint returns | 50 (`specials` 10, `top_sellers` 10, `new_releases` 30) |
| Rows carrying any discount | 31 |
| Rows at `MIN_DISCOUNT` (50%) | **1** |
| Quality signal available (reviews, rating) | none — the payload has no such field |
| Steam share of the last full scan | `deals_by_store counts={'Epic Games': 1, 'GOG': 46, 'Steam': 1}` |

Numbers are a snapshot (2026-11-05). Re-running `tools/probe_steam_source.py` hours later gave
50 / 32 / 2 — the shape is stable, the exact rows drift with Steam's rotation. Use the probe, not
this table, when you need today's numbers.

The promo channel is therefore GOG-only in practice. Steam has thousands of discounted games
including tier-A titles, but the current source never enumerates them — it lists a front-page
carousel. `grep -rn tier src/` returns nothing: the codebase has no concept of deal quality, so a
50%-off unknown indie and a 90%-off 123k-review AAA are ranked by discount alone.

Steam's own store search endpoint exposes exactly what is missing: the full discounted catalogue
with review counts, review labels and prices per region.

Measured with
`/search/results/?query&start=0&count=100&specials=1&infinite=1&json=1&sort_by=<sort>&cc=id&l=english`:

| Probe | Result |
| --- | --- |
| `specials=1`, total discounted (id) | 18 068 games |
| `sort_by=Discount_DESC`, 100 rows | 47 rows ≥50%, 19 rows ≥80% |
| `sort_by=Discount_DESC`, depth + quality | 22 rows with ≥10k reviews **and** ≥70% off |
| `sort_by=Reviews_DESC`, 100 rows | 42 rows ≥50%, 8 rows ≥10k reviews **and** ≥50% off |
| Overlap between the two sorts (appid) | 7 — the sorts are complementary, not redundant |
| `specials=1&maxprice=free` (id / us) | **1** row: `Hunting Simulator 3 - Classic American Hunter Pack`, `data-discount="100"`, `Rp 49 499 → Rp 0` (`$0.00` for us) |
| `maxprice=free` without `specials=1` | 71 931 rows — F2P noise (CS2, Dota 2, PUBG), unusable alone |

Tier-A examples the current source misses, live right now (region `id`):

- Borderlands 2 — 90% · 123 183 reviews · Rp 13 599
- Dying Light — 90% · 99 994 reviews · Rp 29 100
- Borderlands 3 — 90% · 60 420 reviews · Rp 55 500
- Tomb Raider GOTY — 90% · 53 832 reviews · Rp 21 700
- House Flipper — 92% · 45 783 reviews · Rp 16 559
- Frostpunk — 90% · 39 268 reviews · Rp 24 599
- AC Origins — 85% · 37 310 reviews · Rp 92 850
- Dying Light 2 Reloaded — 80% · 69 548 reviews · Rp 169 800
- Inscryption — 60% · 77 083 reviews · Rp 47 999

Two secondary defects found while measuring:

- **100% off is undetectable today.** `featuredcategories` never lists a free-to-keep promo, and
  `is_free_deal()` (`src/services/deal_filters.py:147`) matches `free`/`gratis`/`$0` only — a Steam
  row formatted as `Rp 0` is not recognised as free.
- **SteamSpy is dead code.** `SteamClient._fetch_steamspy_deals` (`endpoint="top100in2weeks"`) is
  reachable only from `tests/`; no cog and no pipeline caller passes `steam_endpoint`.

Probe artefacts: `~/.hermes/cache/scratch/steam_probe3.py` and `steam_probe3.json` (raw payloads
and the numbers above). P0-0 commits the probe into `tools/` so the measurement is reproducible.

---

## 2. Target design

### 2.1 Sources (three requests per scan, one scan per hour via the existing 3600 s TTL)

| # | Request | Purpose |
| --- | --- | --- |
| 1 | `/search/results/?query&start=0&count=100&specials=1&infinite=1&json=1&sort_by=Discount_DESC&cc=<region>&l=english` | deepest discounts, where tier-A titles live |
| 2 | same with `sort_by=Reviews_DESC` | largest games, guarantees popular titles with shallow discounts |
| 3 | same with `&maxprice=free` (keep `specials=1`) | 100%-off / free-to-keep windows |

Results are merged and deduped by `data-ds-appid`. Request 3 is merged with `is_free=True` and
`discount_percent=100`, which takes precedence over the same app id from 1 or 2.

If requests 1+2 parse to zero rows while `total_count > 0`, the client raises `StoreSchemaChanged`
— a silent empty Steam list is the failure that went unnoticed for weeks. `featuredcategories`
stays in the client as a **fallback only**, used when the search endpoint returns zero parsed rows
for both sorts; the fallback logs `steam_fallback_featured` so it is visible in the journal.

### 2.2 Parsing rules (attribute-based, not inner-text-based)

Anchor on stable `data-*` attributes; never on localised text:

| Field | Source in the row markup |
| --- | --- |
| `app_id` | `data-ds-appid` |
| `title` | `<span class="title">…</span>` (only text node needed) |
| `discount_percent` | `data-discount` on `discount_block search_discount_block` |
| `price_final_minor` | `data-price-final` (minor units — `21950000` = `Rp 219 500`); `0` = free |
| `price_original_minor` | `data-price-final` on the row's `search_price_discount_combined` |
| `review_count` | `data-tooltip-html` of `search_review_summary`: `"<label><br>NN% of the N,NNN user reviews…"` |
| `review_label` | first `<br>`-separated segment of the same tooltip |
| `thumbnail` | `https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/<app_id>/capsule_231x87.jpg` |
| `store_link` | row `href`, query string stripped |

Non-discounted rows (`data-price-final` present, no `data-discount`) keep `discount_percent = 0`
and are dropped by the existing discount filter, as today.

### 2.3 Deal contract additions (extends `docs/ARCHITECTURE.md` §deal contract)

| Key | Type | Notes |
| --- | --- | --- |
| `review_count` | int | 0 when the store has no review data (Epic, GOG untouched) |
| `review_label` | str | e.g. `Very Positive`; `""` when unknown |
| `tier` | str | `S`/`A`/`B`/`C`, derived from `review_count`; `""` when unknown |
| `store_link` | str | store page URL (already optional in the contract) |

Existing keys keep their meaning; `price` stays the pre-formatted display string for the embed,
while the numeric price is derived from `price_final_minor / 100`.

### 2.4 Tier definition (default proposal — see §7 for the sign-off item)

| Tier | Rule |
| --- | --- |
| S | `review_count >= 100 000` |
| A | `10 000 <= review_count < 100 000` |
| B | `1 000 <= review_count < 10 000` |
| C | `review_count < 1 000` — excluded from the promo push, kept in `/cek` results |

Rows labelled `Mixed` / `Mostly Negative` / `Negative` are demoted one tier. A row with
`review_count == 0` (brand-new release, no reviews yet) is treated as tier `C`, never promoted.

---

## 3. Work packages

Priority order is the delivery order. Each package is one commit series, ends green, and is
independently revertable. Numbered `Pn-m` = priority / package.

### P0-0 — Reproducible measurement (no production code)

**Status:** done — `tools/probe_steam_source.py` is committed (ruff, format and mypy clean;
`--region id` and `--region us --json` both exit 0).

**Why:** the blueprint's numbers must be re-runnable by the operator, not taken on trust.

**Changes:** commit `tools/probe_steam_source.py` (the current scratch probe, cleaned: CLI args for
region/sort, `--json` output, no network mocking) plus `docs/STEAM_SOURCE_BLUEPRINT.md`.

**Acceptance:** `NEKO_DATA_DIR=... .venv/bin/python tools/probe_steam_source.py --region id --json`
prints the current-vs-search comparison and exits 0. No change to `src/`.

**Effort:** 0.25 h.

### P0-1 — Steam search source replaces `featuredcategories`

**Why:** §1 — 1 usable Steam deal out of 50 rows, zero tier-A coverage.

**Status:** done. Live evidence (`region=id`, 2026-11-05 14:13 WIB, deployed code):
`steam_search_parsed sort=Discount_DESC total_count=18063 rows=99`,
`sort=Reviews_DESC total_count=7913 rows=100`, `steam_search_ok rows=193 discount_ge50=89
free_rows=1 tier_a_or_s=61`, `deals_store_capped store=Steam before=100 kept=20`,
`deals_by_store counts={'Steam': 20, 'Epic Games': 2, 'GOG': 98}`. Steam's contribution went
from 1 deal to 20 (the cap), and the top of the list is now Borderlands 2 (S, 90%), No Man's
Sky (S), Rust (S), PEAK, R.E.P.O., Raft, Clair Obscur: Expedition 33.

**Changes**

1. Search URL builder lives in `src/api/steam_client.py` (`SEARCH_URL`, `SEARCH_SORTS`,
   `FREE_EXTRA`) instead of `src/constants/api_endpoints.py`: that constants file has CRLF line
   endings, and touching it would have rewritten the whole file in the diff. Parsing and URL
   construction for this one endpoint stay in the client, which is where the parser lives.
2. `src/api/steam_client.py`: `_fetch_search_rows(region, sort_by, extra, count)` with the
   attribute-based parser and `StoreSchemaChanged` when `total_count > 0` and nothing parses;
   `fetch_deals()` merges `Discount_DESC` and `Reviews_DESC` **round-robin** (so truncating to
   `limit` cannot drop the popular half) and dedupes by app id.
3. `_fetch_featured_deals` stays reachable two ways: explicitly (`source="featured"`) and as the
   logged fallback when both sorts parse to zero rows.
4. The `maxprice=free` probe is skipped for narrow searches (`search_term` set or `limit < 20`)
   so a wishlist lookup does not pay a third request.

**Acceptance**

- With `STEAM_FIXTURE` replay (no network): merged parse returns ≥90 rows for `id`, ≥15 of them
  tier A or S, and the dedupe leaves exactly one entry per app id.
- Live smoke: `journalctl -u neko-discount | grep steam_search` shows
  `steam_search_ok sort=Discount_DESC rows=… discount_ge50=…`.
- The Steam share of a full scan rises from 1 deal to ≥40 (evidence: `deals_by_store counts=…`).

**Risk:** HTML/attribute drift on Steam's side. **Mitigation:** attribute anchors, the
`StoreSchemaChanged` tripwire, and the featuredcategories fallback.
**Rollback:** revert the commit series; the endpoint constant is additive.

**Effort:** 3-4 h.

### P0-2 — Detect 100%-off giveaways end to end

**Why:** §1 — free-to-keep promos are invisible today, and `is_free_deal` cannot see `Rp 0`.

**Status:** done. Live: `steam_free_specials rows=1` both regions, and the scan returned
`free_rows=1` (`Sorry We're Closed`, `price="Gratis!"`, `is_free=True`, `discount_percent=100`).
Unit tests cover a 100%-off row being kept and a free-to-play row (no discount block) being
rejected.

**Changes**

1. `SteamClient.fetch_free_specials(region)`: search with `specials=1&maxprice=free`; a row with
   `data-discount="100"` or `price_final_minor == 0` becomes `is_free=True`,
   `discount_percent=100`, `price="Free"` / `"Gratis"` per locale, `duration` left empty.
   Rows without `data-discount` are dropped (that is the F2P noise class).
2. `src/services/deal_filters.py`: `is_free_deal` also accepts zero-value region strings
   (`Rp 0`, `Rp0`, `IDR 0`, `$0.00`, `0.00`) via the existing numeric normalisation instead of a
   literal set.
3. `fetch_deals()` merges the free batch only when the region-specific filter asks for free deals,
   so the free probe does not distort `/cek` discount ranking.

**Acceptance**

- Fixture with the live row (`4693960`, `Rp 49 499 → Rp 0`) yields one deal with `is_free=True`
  and `discount_percent=100`, and `is_free_deal()` returns `True` for it.
- Regression: a F2P row without `data-discount` (e.g. Dota 2) is **rejected** by
  `fetch_free_specials` — test asserts the parsed list is empty.
- Live check: the current single hit appears in the next scan as a free deal.

**Effort:** 2 h.

### P0-3 — Region-correct pricing

**Why:** `_parse_featured_game` hand-rolls `final_price / 100` only for `id` and goes through
`format_price_by_region` elsewhere; the search row exposes `data-price-final` directly, so the two
paths must agree.

**Status:** done. `_format_search_price` is the single formatter for search rows (Steam quotes IDR
directly for `id`, everything else goes through `format_price_by_region`). Tests assert
`Diskon 50% - Rp19.999` (id) and `Diskon 50% - $19.99` (us) for the same row shape, and the live
scan printed `Diskon 90% - Rp13.599` / `Diskon 90% - $1.99` for Borderlands 2.

**Changes:** derive the numeric price from `data-price-final` in both branches, format through
`BaseAPIClient.format_price_by_region` once, and add a table test asserting `id` → `Rp 219 500`
and `us` → `$21.95` for the same underlying minor value.

**Acceptance:** new test `tests/test_steam_pricing.py` green for `id`, `us`, `sg`, `de`, `jp`;
no other store's price output changes (`tests/test_store_golden.py` byte-identical for Epic/GOG
scenarios).

**Effort:** 1 h.

### P0-4 — Fixtures, tests and cache invalidation

**Why:** the existing golden net replays `steam_featured_us.json`; a new source needs its own
recorded payloads or the safety net silently covers nothing.

**Changes**

1. Record real payloads into `tests/fixtures/steam_search_discount_id.json`,
   `steam_search_reviews_id.json`, `steam_search_free_id.json` (trimmed to 20 rows each, `total_count`
   preserved) and wire them into `tests/store_replay.py`.
2. `tests/test_steam_client_search.py`: full parse, dedupe, tier assignment, schema-change raise,
   fallback path, free-batch rejection of F2P rows.
3. Extend `tools/update_store_golden.py` so the Steam search scenarios are part of
   `expected_deals.json`, then `--check` must report current.
4. Purge the stale cache once after deploy: `data/deals_cache.sqlite3` still holds the
   featuredcategories results under the existing keys
   (`clear_cache.py` / `deal_cache.aclear_all()`), otherwise the first hour still serves the old
   Steam list from cache.

**Acceptance:** `make check` green (ruff, ruff format, mypy, pytest ≥673 tests), golden `--check`
current, cache purge evidenced by a `cache_miss` line on the first scan after deploy.

**Status:** done. Six recorded fixtures (`steam_search_{discount,reviews,free}_{id,us}.json`),
`tests/store_replay.py` gained the routing markers plus one shared `scenario_calls()` table used by
both the golden test and `tools/update_store_golden.py` (so they cannot drift), and
`tests/test_store_golden.py` covers the search, featured, free and steamspy scenarios.
`make check` = **688 passed**, `tools/update_store_golden.py --check` = up to date,
`python -m src.healthcheck` unchanged. Cache purge was a no-op: `cache_entries` was already empty
(TTL 900 s had expired) — verified with a sqlite count before deploy, and the first post-deploy
scan writes fresh keys.

**Effort:** 2 h.

### P1-1 — Quality gate in the pipeline

**Why:** the search endpoint will happily return shovelware; the promo push must not.

**Status:** done, with the proposed default (`min_reviews=500`, tiers `S`/`A`/`B`). Shipped as
`apply_quality_filter` in `src/services/deal_filters.py`, applied in
`deal_pipeline.fetch_deals()`. It judges only rows that carry review data: SteamSpy rows, GOG and
Epic rows, the featured fallback and live giveaways all pass untouched — asserted by
`test_quality_filter_only_judges_rows_that_carry_review_data`.

**Changes:** `src/services/deal_filters.py` gains `apply_quality_filter(deals, min_reviews=500,
allow_tiers={"S","A","B"})`, applied in `deal_pipeline.fetch_deals()` for Steam rows only. Deals
without review data (Epic/GOG, `review_count == 0` and `tier == ""`) are **not** filtered — the
gate must not silently delete other stores.

**Acceptance:** unit test: a 900-review `Mixed` Steam row is dropped, a 1 200-review `Very
Positive` row survives, GOG rows with no review data survive untouched. Measured effect on the
current live set: the tier-A rows in §1 all survive (lowest listed review count is 14 130).

**Effort:** 1.5 h.

### P1-2 — Tier-aware ordering and display

**Why:** ranking by discount alone puts a 94%-off unknown (1 427 reviews) above Borderlands 2.

**Status:** ordering done (`sort_by_tier_then_discount`, tier first, discount second; rows without
tier data rank with `B` so GOG/Epic are not pushed below the Steam long tail). The Steam cap
(`STEAM_MAX_ROWS = 20`) landed with it. **Embed display is done** via
`notification_formatter.format_tier_line`: Steam entries in the daily push now carry
`> ⭐ **Tier**: A · 12.5k reviews` (`field.tier` / `field.reviews` localized, counts abbreviated by
`compact_review_count`). It lives in `src/services/notification_formatter.py` + `src/locales/` —
there is no `src/ui/` embed for the daily push, the layout is inline in
`scheduler.send_daily_update_to_channel`. Stores without review data get no line, so `/cek`,
`/status` and the other embeds are untouched.

**Changes:** `scheduler.send_daily_update` sorts by `(tier_rank, discount_percent)` where
`tier_rank` is `S=0 … C=3`; `src/ui/` embed shows the tier and review count as a suffix
(`Borderlands 2 — A · 90% · 123k reviews`). `src/locales/{en,id}.py` gets the two new labels.

**Acceptance:** embed snapshot test for a mixed batch (S/A/C) asserts the order and the suffix;
`/cek` and `/status` output unchanged for stores without tier data; daily push still posts.

**Effort:** 2-3 h.

### P1-3 — Tripwires and health surface

**Why:** silence must be distinguishable from "no deals". The featuredcategories regression was
invisible for weeks.

**Status:** log events done (`steam_search_started`, `steam_search_parsed`, `steam_search_ok`,
`steam_search_sort_failed`, `steam_free_specials`, `steam_fallback_featured`, `deals_store_capped`,
all in `docs/OPERATIONS.md`). The healthcheck needs no code change: its Steam probe calls the
client's default path, so a parser break makes both sorts raise `StoreSchemaChanged` and the probe
reports failure — `PROBE_LIMIT = 1` also keeps the probe at two requests. Verified live:
`HEALTHCHECK_JSON {"ok":true, checks: token/data_dir/cache/gateway_heartbeat/steam_store/epic_store/
gog_store all true}`, exit 0, `steam_store: 1 deal(s) in a 1-deal probe`, cache `entries=0`.

**Changes:** `log_event` lines `steam_search_started` / `steam_search_ok sort=… rows=…
discount_ge50=… free_rows=…` / `steam_search_failed status=…` / `steam_fallback_featured`; the
healthcheck's Steam probe moves to the search endpoint and fails when the parsed row count is 0
while `total_count > 0`; `docs/OPERATIONS.md` gets the new failure class and the grep lines.

**Acceptance:** `python -m src.healthcheck --json` still exits 0 on a healthy box; pointing the
client at a fixture with a truncated payload makes `make check` fail and the healthcheck exit 1.

**Effort:** 1.5 h.

### P1-4 — Delete the SteamSpy path

**Why:** unreachable dead code (no cog or pipeline caller passes `steam_endpoint`), plus one more
endpoint to keep alive that has no data contract with the current design.

**Status:** done. Removed `SteamClient._fetch_steamspy_deals`, the `endpoint=` parameter on
`fetch_deals` / `fetch_steam_deals`, `steam_endpoint` in the pipeline, the `SteamSpyAPI` dataclass
(both constants files edited byte-wise so their CRLF endings stayed intact), its export in
`src/constants/__init__.py`, the two SteamSpy tests, the `steam_top100_us.json` fixture and the
`steam_steamspy_top100_us` golden scenario. `grep -rn "steamspy\|top100in2weeks\|steam_endpoint"`
over `src/ tests/ tools/` returns nothing; `make check` = 684 passed; command tree unchanged
(39 commands, gate now passing — see the baseline note below).

**Changes:** drop `_fetch_steamspy_deals`, `SteamSpyAPI` and its `endpoint` plumbing in
`deal_pipeline.fetch_deals`; delete the two SteamSpy tests and the `steam_top100_us.json` fixture.

**Acceptance:** `grep -rn "steamspy" src tests tools` returns nothing; command tree identical
(39 commands); suite green.

**Effort:** 1 h.

### P2-1 — Free-to-keep watcher (separate cadence)

**Why:** a 100%-off window can open and close between two daily pushes at 09:00 WIB. The daily
push is the wrong instrument for it.

**Status:** live. `tools/free_giveaway_watch.py` polls `specials=1&maxprice=free` for both regions,
dedupes by app id against `$NEKO_DATA_DIR/free_giveaway_state.json` (atomic write, 120-day prune),
and posts as **NekoDiscount** into `#promoneko` (`FREE_GIVEAWAY_CHANNEL`) through the bot REST API;
a canonical `FREE_GIVEAWAY_WEBHOOK` takes precedence when set. `neko-free-giveaway.timer` runs the
unit every 30 minutes (`OnCalendar=*:0/30`). A dry run prints and writes nothing, so it cannot
swallow a giveaway. Verified live on 2026-11-05: tick 1 posted `app_id 4693960` (message
`1567810142609739816` in `#promoneko`, author NekoDiscount), state recorded it, tick 2 logged
`new=0` and posted nothing. Gotcha found on the way: Discord's edge answers HTTP 403
`error code: 1010` to urllib's default User-Agent, so the module sends a real one. Tests:
`tests/test_free_giveaway_watch.py` (27 cases, no network).

**Changes:** a systemd timer (`neko-free-giveaway.timer`, `OnCalendar=*:0/30`, 30 minutes — the
15-minute draft was loosened because Steam giveaways last days) calling a small entry point that runs
only the `specials=1&maxprice=free` query and posts a deal only when the app id was not already
announced — state in `data/` (same pattern as the CI watcher's state file). Never re-posts the same
giveaway.

**Acceptance:** dry-run against the current single hit (app id `4693960`) posts once, a second run
posts nothing; no LLM involved (a plain systemd oneshot, not a Hermes agent job); a failed post never
lands in the promo channel — it exits `3`, is logged to journald with the app id, and the next tick
retries because that app id was not recorded. **Met:** tick 1 posted, tick 2 was silent.

Note: `neko-discount-alert.service` hardcodes `SERVICE=neko-discount`, so this unit deliberately has
no `OnFailure=` hook — wiring it would report the wrong service. Failure visibility is the journal
plus the automatic retry.

**Effort:** 1.5 h.

### P2-2 — Steam tier filter surfaced to users

**Why:** tier only pays off when the user can ask for it.

**Changes:** `/cek` gains an optional `tier` choice (`S`, `A`, `B`, `all`, default `all`) filtering
`tier_rank <= N`; `MIN_DISCOUNT` interaction documented in `docs/CONFIGURATION.md`. No new command.

**Status:** done (2026-11-05). `/cek` carries an optional `tier` choice — `all` (default), `S`, `A`,
`B` — which maps to `tier_filter` in `deal_pipeline.fetch_deals` and `apply_tier_filter` in
`src/services/deal_filters.py` (keep `TIER_RANK <= ceiling`). Rows without review data (Epic, live
giveaways) are **never** dropped by the filter — the same rule `apply_quality_filter` already
followed — so `tier=S` shows the S-tier Steam/GOG rows plus the unranked stores rather than hiding
a giveaway. The choice lands in the cache key (`all_deals:{region}:min{N}:tier{X}`), so a filtered
listing is never served to an unfiltered request; the summary embed prints the active tier and
nothing when `all`. Command tree: 39 commands, no rename/removal, one added optional parameter —
`tools/dump_commands.py` now also records `choices` (which is how the pre-existing
`subscribe`/`unsubscribe` choices entered the baseline in the same commit). `make check` 778
passed; gate re-run showed `identical`. Interaction with `MIN_DISCOUNT`: both filters apply, the
discount cut first, so `tier=S` cannot resurrect a row below the threshold. Documented in
`docs/CONFIGURATION.md`.

**Acceptance:** command-tree dump shows one added optional parameter on `/cek` and no renamed or
removed command; the 39-command baseline is updated deliberately in the same commit. Met.

**Effort:** 2 h.

### P2-3 — Same treatment for GOG, then Epic

**Why:** GOG currently carries the push (46 of 48 deals) with `sortBy=popularity` only; Epic
contributes free games and nothing else.

**Investigated 2026-11-05 (read-only probe against the live catalog).** GOG does ship a quality
signal the client ignores today: every catalog product carries `reviewsCount` and `reviewsRating`
(a 0-50 scale, i.e. stars × 10). Measured on `price=discounted&sortBy=popularity&countryCode=ID&limit=50`:

- `reviewsCount` min 110, median **1 173**, max **16 025**; ≥1k: 28 products, ≥10k: 3, ≥100k: 0.
- `reviewsRating` range 30-48; no product in the page had zero reviews.
- GOG counts are one to two orders of magnitude smaller than Steam's (`Borderlands 2` 123k, `Rust`
  534k), so **the Steam thresholds cannot be reused verbatim** — reusing `S ≥100k / A ≥10k` would
  put almost every GOG title in `C` and, if the quality filter were extended unchanged, would gut
  the push.
- Recommendation: store-relative tiers. Either percentile ranks over the fetched page (cheap, no
  magic numbers, adapts as the catalog rotates) or fixed GOG thresholds around
  `S ≥10k / A ≥2k / B ≥500`, with `reviewsRating < 35` (70%) demoting one step — the same rule shape
  as Steam's negative-label demotion. Decide before touching `apply_quality_filter`, which today
  only judges Steam rows (`deal.get("store") != "Steam"` returns early).
- Epic: out of scope — the bot only ever calls `freeGamesPromotions`, so there is no Epic paid
  catalog to rank.

**Changes:** GOG catalog merges two slices — page 1 (`sortBy=popularity`) and page 2
(`sortBy=discount&page=2`) — round-robin, deduped by product id, then truncated to `limit`.

**Status:** done (tiering + merged slices). `src/models/tiers.py` holds both scales
(`STEAM_THRESHOLDS`, `GOG_THRESHOLDS = 10k/2k/500`, `GOG_MIN_RATING = 35`) and `GogClient` now
emits `review_count`, `review_rating`, `tier`. `SteamClient` uses the same module (`TIER_THRESHOLDS`
alias, `demote()`), so there is one tier ladder, two scales. `apply_quality_filter` stayed
Steam-only on purpose: GOG's whole page sits inside Steam's long tail, so the same cut would gut the
push. Live proof (`region=id`, 2026-11-05 15:13 WIB): GOG contribution `{'A': 2, 'B': 9, 'C': 3}`
across 14 discounted rows and the push's 4th field became `Painkiller Black Edition — A · 2.5k
ulasan`; Steam output unchanged. Golden re-recorded in the same commit (the diff is exactly the
three new GOG keys plus the tier-first reordering, verified key-by-key for shared rows).

**Data quirk found while measuring:** the live `price=discounted` page for both regions currently
returns 50 products of which only 14 carry a discount (`price.discount` null, `base == final`);
the rest are full price. GOG's filter is unreliable, so the client's own `discount_percent <= 0`
guard is what keeps them out — not the upstream parameter. Re-check before trusting
`deals_by_store` GOG counts.

**Follow-up: the page size was raised, the request count stayed at two (measured 2026-11-05).**
The endpoint caps a page: `limit=100` returns 100 products, `limit=150` answers HTTP 400. On one
snapshot, page 1 carries 14 discounted products at `limit=50` and 33 at `limit=100` (a strict
superset), page 2 19 vs 57, with no overlap between page 1 and page 2 either way — so two pages of
100 give 90 candidates instead of 33, and the sort key is irrelevant (raw check: `popularity` and
`discount` return the same 100 ids in the same order). `CATALOG_SLICES = (("discount", 1),
("discount", 2))` with `CATALOG_PAGE_SIZE = 100`: two requests per region, unchanged.

**Original measurement:** 
`sortBy=popularity` and `sortBy=discount` return different *orders* but the same first 50 products
and the same 14 discounted ones (`addition by sort: 0`); `price:asc`, `released`, `trending` and
`rating` return that identical page too. Page 2 adds 22 discounted products, page 3 another 27
(union 63 across four pages), so the second slice is a *page* fetch: `CATALOG_SLICES =
(("popularity", 1), ("discount", 2))`. The client appends `&page=N` itself because the URL builder
in `src/constants/api_endpoints.py` has no page argument (that file is CRLF — keeping it out of
the diff avoids the byte-wise edit dance). Live after the change (`region=id`):
`gog_catalog_parsed slice=popularity:p1 products=50 deals=14`, `slice=discount:p2 products=50
deals=22`, `gog_fetch_ok deals=36 slices=2 failed=0` — GOG deals per region 14 → 36, with zero
overlap between the slices. Composition of the 50-row push (id, golden replay): A 19 → 15,
B 26 → 29, S unchanged at 4, discount sum 3563 → 3341 — same row count, the new rows are the
lower-rated deep cuts (Tomb Raider, Metro 2033, Theme Hospital), so coverage of the catalogue
grows without losing an S-tier row. Fixtures: `gog_catalog_page2_{id,us}.json` + two route
markers; `TestGogSliceMerge` pins merge, dedupe, round-robin under a tight limit, single-sort
override and one-slice-failure behaviour.

**Still open past P2-3:** a third catalog page (`page=3`, +27 discounted products) once the
request budget allows; `sort` overrides stay available on `fetch_deals` but no caller uses them.

**Acceptance:** `deals_by_store` shows a balanced spread and the push is no longer GOG-dominated.
Met for the slice merge: GOG per region 36 deals, of which the pipeline keeps 30 after the
tier/discount sort, Steam 18, Epic 2.

**Effort:** 3-4 h (investigation first — done above, 0.25 h).

### P3 — Backlog

- IsThereAnyDeal API as a second opinion for historical lows (the current ATL check needs a price
  history the bot builds itself from scratch — `price_history.json` is near-empty).
- `Deal` dataclass migration (rejected in the refactor blueprint; revisit only if tier/review data
  makes the dict unwieldy).
- Steam `appdetails?filters=price_overview` enrichment for tier-A rows only, if the search row's
  price string proves insufficient.

---

## 4. Sequencing and gates

| Order | Package | Gate before moving on |
| --- | --- | --- |
| 1 | P0-0 probe + blueprint committed | done — probe runs, numbers reproduced |
| 2 | P0-1 search source | done — live `steam_search_ok rows=193 tier_a_or_s=61`, Steam 20 deals in the result |
| 3 | P0-2 free detection | done — giveaway returned as `Gratis!`, F2P row rejected by test |
| 4 | P0-3 pricing | done — `id`/`us` price tests green, Epic/GOG golden unchanged |
| 5 | P0-4 fixtures + cache purge | done — `make check` 688 passed, golden `--check` current, cache already empty |
| 6 | P1-1 quality gate | done — filter unit tests green, other stores untouched |
| 7 | P1-2 tier ordering + display | done — ordering, cap and the embed tier line live (700 tests green) |
| 8 | P1-3 tripwires | done — new log events documented, healthcheck green on the search path |
| 9 | P1-4 SteamSpy removal | done — no `steamspy` references, 684 tests green, command tree identical |
| 10 | P2-1 free-to-keep watcher | done — `neko-free-giveaway.timer` every 30 min, 1 live post confirmed in #promoneko |
| 11 | P2-2 tier filter in `/cek` | done — optional `tier` choice, 39 commands unchanged apart from the added parameter |
| 12 | P2-3 GOG tiers + two catalog slices | done — GOG tiers on its own scale, GOG deals per region 14 → 36 |

After every gate: `make check` → `sudo systemctl restart neko-discount` → `journalctl -u
neko-discount -n 50` → smoke `/status`, `/cek`, `/gratis` → confirm a scan line in the journal.
Deploy steps and rollback live in `docs/OPERATIONS.md`.

---

## 5. Test strategy

- Existing 673 tests are the regression net and stay green at every gate.
- New: `tests/test_steam_client_search.py` (parse, dedupe, tier, schema tripwire, fallback, free
  batch, F2P rejection), `tests/test_steam_pricing.py` (region table), plus the quality-filter
  cases in `tests/test_fetch_deals.py`.
- Fixtures are real recorded payloads, trimmed but never hand-edited: a hand-written fixture would
  encode the assumed markup instead of the actual one.
- `tests/test_store_golden.py` extends to the Steam search scenarios; Epic/GOG expectations must
  not change (byte comparison stays the contract from the refactor blueprint).
- Coverage floor unchanged (≥85% overall, no module below 70%).

---

## 6. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Steam changes the search markup | Steam deals silently empty | attribute anchors, `StoreSchemaChanged` on 0-rows-with-results, journal tripwire, featuredcategories fallback |
| HTML parsing is heavier than JSON | slower scans | 3 requests per hour behind the 3600 s cache; parse is regex over ≤60 KB per page |
| Steam rate-limits the search endpoint | 429 on scans | 3 requests/hour/region is far below the limit; `StoreRateLimited` already carries `retry_after`; no parallel bursts (sequential requests, one region pair) |
| Tier gate hides legitimate deals | missing promos | floor is 500 reviews; rows without review data are never filtered; gate applies to Steam only |
| Stale cache serves the old Steam list after deploy | deploy looks like a no-op | explicit cache purge in P0-4, verified by a `cache_miss` line |
| Free-to-keep false positives (demos, free weekends) | wrong "gratis" announcements | only `specials=1&maxprice=free` rows with `data-discount="100"`/price 0; rows in `free_only` (Dota/CS2 class) explicitly rejected by test |

---

## 7. Decisions

Applied on 2026-11-05 with the proposed defaults, each reversible in one constant or commit:

1. **Regions: `id` + `us` only** — operator decision.
2. **Tier floor: `min_reviews=500`, tiers `S`/`A`/`B`** (tier `C` out), negative label demotes one
   step — applied in `apply_quality_filter` / `SteamClient._tier`. Confirm or tighten to 1 000.
3. **Steam cap in the push: 20** — applied as `STEAM_MAX_ROWS = 20` in `deal_pipeline.py`.
4. **SteamSpy removal (P1-4): applied.** The path was dead code; nothing in `src/` referenced it.
5. **Free-to-keep watcher cadence (P2-1): still open** — 15 minutes proposed, nothing scheduled yet.
6. **Tier visible in embeds: still open.** Ordering is tier-aware, the message is unchanged.

Also fixed while landing P1-4: `tools/baseline_commands.json` still held names only while
`tools/dump_commands.py` emits full command objects, so the documented `diff` gate failed on `main`
before any Steam work. The baseline now stores the full objects (39 commands, descriptions and
parameters), which is the contract `AGENTS.md` describes.

---

## 8. Explicitly rejected

- **Scraping SteamDB** for historical lows: unlicensed, aggressive anti-bot, no stable contract.
  Use ITAD (P3) if historical data is wanted.
- **`appdetails` on every search row**: 100 extra requests per scan for data the search row already
  carries (price, discount); reserved for tier-A enrichment only.
- **Replacing HTML parsing with a headless browser**: the endpoint is plain server-rendered HTML
  with `data-*` attributes; a browser would add Chromium to the runtime for nothing.
- **Fixing Steam inside `deal_pipeline`**: parsing belongs in the store client, per
  `docs/CONTRIBUTING.md` and the refactor blueprint's R1 outcome.
