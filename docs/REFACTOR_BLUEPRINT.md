# Refactor Blueprint — NekoDiscount Bot

Status: proposed (not started)
Baseline: `main` @ `e6efea5`, 571 tests passing, 39 slash commands, service `neko-discount` active
Owner: Sondero · Author: Kukuru

---

## 1. Purpose and scope

Make the codebase cheap to change and cheap to debug. This is a **structural** refactor:
no new user-facing features, no dependency swap beyond the cache backend, no rewrite of
the cog layer.

In scope:

- one implementation per store adapter (no duplicated fetch/parse code)
- data directory and configuration resolution independent of the current working directory
- logging, error handling and health checks designed for troubleshooting
- cache backend that cannot corrupt itself
- file and module naming that does not mislead

Out of scope:

- changing any slash command name, description or parameter (39 commands stay byte-identical)
- changing UI/embed design or user-facing copy
- migrating the deal dicts to the `Deal` dataclass (see §12)
- adding stores or features

---

## 2. Baseline invariants

Every phase must preserve all of these. They are the gates, not suggestions.

| Invariant | Check |
| --- | --- |
| 39 slash commands, identical names/descriptions/parameters | `DISCORD_TOKEN=dummy .venv/bin/python tools/dump_commands.py` vs `tools/baseline_commands.json` |
| Full test suite green | `.venv/bin/python -m pytest -q` |
| Lint and format clean | `.venv/bin/ruff check src tests main.py tools` + `ruff format --check` |
| Types clean | `.venv/bin/mypy` |
| Service boots offline and online | `sudo systemctl restart neko-discount` → `journalctl -u neko-discount -n 50` |
| Runtime state files untouched by tests | `git status --porcelain` after a test run |

---

## 3. Findings this blueprint fixes

Numbers are measured on the current tree.

**F1 — Two implementations per store.**
`src/api/steam_client.py` (250 LOC), `src/api/epic_client.py` (209), `src/api/gog_client.py` (173)
exist, but `src/services/fetch_deals.py` carries its own `fetch_steam_deals` (`:435`) and
`fetch_epic_deals` (`:567`). Only GOG delegates to its client (`:685`). Consequence already
observed: the "Segera Gratis" bug and the "any promotion equals free" bug both had to be fixed
twice, in two files.

**F2 — One file, seven responsibilities.**
`fetch_deals.py` is 694 LOC and mixes: HTTP for three stores, payload parsing, price
formatting (duplicated with `BaseAPIClient.format_price_by_region` at `base_client.py:128`),
cache read/write, filtering, sorting, and result shaping (`:204-246`).

**F3 — Silent failures.**
175 `except Exception` blocks (`notification_service.py`: 18, `settings_commands.py`: 15,
`discord_webhook.py`: 11). The dominant pattern returns `[]` after logging, so a broken store
looks identical to a store with no deals — exactly how a wrong free-games list survived
unnoticed.

**F4 — Logs are not machine-readable.**
282 of 390 `logger.*` calls use Indonesian sentences with emoji. `journalctl | grep -i error`
matches nothing; alerting on messages is impossible without pinning emoji.

**F5 — Working-directory dependence.**
Ten runtime paths are relative: `config.json`, `user_settings.json`, `global_settings.json`,
`wishlists.json`, `feedback.json`, `cache_data.xlsx`. It only works because systemd sets
`WorkingDirectory`. A different CWD silently starts from empty state.

**F6 — Misleading name.**
`src/cogs/test_scheduler.py` is the `/test_scheduler` command, not a test module. It collides
with pytest's `test_*.py` discovery conventions.

**F7 — Cache backend is heavy and fragile.**
`ExcelCache` serialises every cache key into an Excel sheet via pandas + openpyxl, 15-minute
TTL, whole-file rewrite per save. It is synchronous (already offloaded with `asyncio.to_thread`),
needs two heavy deps at runtime, and a crash mid-save leaves a truncated workbook.

---

## 4. Target architecture

```
src/
  api/               # HTTP + payload parsing, one client per store
    base_client.py   #   shared session, retry, timeout, price formatting
    steam_client.py
    epic_client.py
    gog_client.py
  services/
    deal_pipeline.py #   orchestration only: call clients -> filter -> enrich -> sort -> limit
    deal_filters.py  #   genre/search/discount predicates + is_free_deal
    cache.py         #   TTL cache interface (SQLite backend after R4)
    scheduler.py
    notification_service.py
    ...
  config/
    paths.py         #   DATA_DIR resolution, file paths, legacy migration
  utils/
    logging.py       #   logger factory + structured fields
  healthcheck.py     #   python -m src.healthcheck --json
```

### 4.1 Deal contract (canonical dict)

Every store client returns dicts with these keys. Keys beyond the canonical set are allowed
and preserved.

| Key | Type | Notes |
| --- | --- | --- |
| `title` | str | required |
| `store` | str | `Steam` / `Epic Games` / `GOG` |
| `price` | str | display string, already region formatted |
| `discount_percent` | int | 0-100, from API not from string parsing |
| `thumbnail` | str | may be empty; pipeline fills the default |
| `genres` | str | comma separated, `Unknown` when absent |
| `is_free` | bool | only true for a live 100% giveaway |
| `duration` | str | promo window when the store provides one |
| `app_id` | str/int | store specific id, optional |
| `store_link` | str | optional |

Pipeline adds `store_icon`, `store_color` and the default `duration`; no client does presentation.

### 4.2 Store client protocol

```python
class StoreClient(Protocol):
    store_name: str
    async def fetch(self, region: str, limit: int, *, endpoint: str | None = None) -> list[DealDict]: ...
```

`BaseAPIClient.get()` keeps ownership of session, timeout and retry. A non-200 or a parse
failure raises `StoreError` (§6.3), it does not return `[]`.

### 4.3 Pipeline signature

```python
async def fetch_deals(
    *,
    region: str = "us",
    store_filter: str | None = None,
    genre_filter: str | None = None,
    search_term: str | None = None,
    discount_filter: int | None = None,
    limit: int = 20,
    cache_key: str | None = None,
) -> list[DealDict]: ...
```

All current call sites use keyword arguments except `fetch_deals(region, discount_filter=80, limit=50)`
in `notification_service.py:255`, which becomes keyword-only in the same commit.

---

## 5. Work packages

Each package is one commit series, ends green, and is independently revertable.

### R1 — Single source of truth per store

**Status:** done. Golden fixtures landed first (`6f9e6b0`, `b3a4729`), then the parsers moved:
`src/services/deal_pipeline.py` (orchestration), `src/services/deal_filters.py`
(predicates), `src/api/epic_client.py` (Epic parsing + promotion classifier).
`tests/test_store_golden.py` stayed byte-identical across the move for 12 scenarios,
and `tools/update_store_golden.py --check` reports the baseline is current.
The shim is 67 lines instead of 40 because it also keeps the deprecated
`fetch_*_deals` wrappers alive for one release.

**Why:** F1, F2. Removes ~250 LOC of duplicated parsing and the double-fix class of bug.

**Changes**

1. Add `tests/fixtures/{steam_featured,steam_top100,epic_free,gog_catalog}.json` and a
   `tests/test_store_golden.py` that replays them through the *current* code and stores the
   normalised output as `tests/fixtures/expected_deals.json`.
2. `src/api/steam_client.py`: absorb `_process_steam_featured_categories`; keep `endpoint`
   support (`featuredcategories` and `top100in2weeks` via SteamSpy).
3. `src/api/epic_client.py`: absorb `parse_epic_promotion`, `_first_offer*`, `_format_iso_date`
   behaviour (0% promotion = free, paid promotion falls through to price parsing, `soon` skipped).
4. `src/api/gog_client.py`: unchanged except the shared price formatter.
5. New `src/services/deal_pipeline.py` = old `fetch_deals()` orchestration only.
6. New `src/services/deal_filters.py` = `is_free_deal`, `get_discount_percentage`,
   `apply_genre_filter`, `apply_search_filter`, `apply_discount_filter`.
7. `src/services/fetch_deals.py` becomes a compatibility shim re-exporting
   `fetch_deals`, `is_free_deal`, `get_discount_percentage`, `sanitize_cache_key` for one
   release, then is deleted.
8. Update `src/services/__init__.py` exports.

**Acceptance**

- `tests/test_store_golden.py` output for the fixtures is identical before and after.
- `fetch_deals.py` ≤ 40 LOC (shim) or deleted.
- Full suite green; command tree identical.

**Risk:** parsing drift. **Mitigation:** golden fixtures recorded before the change; the
comparison runs in CI. **Rollback:** revert the single commit series; the shim keeps imports working.

**Effort:** 2-3 h.

### R2 — Data directory and config resolution

**Status:** done. `src/config/paths.py` resolves every state file through
`data_file()`/`NEKO_DATA_DIR`, `main.py` creates the directory and runs the migration
(copy → size-check → move original into `data/backup-<timestamp>/`), and `load_dotenv`
now reads the project `.env` by absolute path. Gate: started from `/tmp` with
`NEKO_DATA_DIR` set, the process reported `MIN_DISCOUNT: 50`, 1 notification
subscription and 1 wishlist — the same state the systemd unit loads. A stale scaffold
copy that a local run had left in `data/` was caught by the "kept the data copy"
warning and reconciled from the backup; that log line is the operational tripwire.

**Why:** F5.

**Changes**

1. New `src/config/paths.py`:

   ```python
   DATA_DIR = Path(os.getenv("NEKO_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
   def data_file(name: str) -> Path: ...
   def migrate_legacy_files() -> list[tuple[str, str]]: ...
   ```

2. `config_manager` reads/writes through `data_file()`, one lock (`threading.RLock`) around
   read-modify-write of each JSON file.
3. Startup calls `migrate_legacy_files()` once: if `./config.json` exists and
   `data/config.json` does not, move it and log `config_migrated`.
4. `.gitignore` already covers the files; add `data/`.
5. systemd unit: add `Environment=NEKO_DATA_DIR=/home/boxd/projects/neko-discount/data`.

**Acceptance**

- Bot started from `/tmp` uses the same state as from the project directory.
- `data/` contains the four JSON files plus the cache database after first boot.
- Tests still redirect state into `tmp_path` (conftest patched to `NEKO_DATA_DIR`).

**Risk:** losing live state during migration. **Mitigation:** copy-then-verify-then-delete, and a
backup under `data/backup-<timestamp>/`.

**Effort:** 1 h.

### R3 — Troubleshooting surface

**Status:** done, in two commits. `src/api/errors.py` carries the store taxonomy,
clients raise instead of returning an empty list, `deal_pipeline._fetch_store()` logs
`<store>_fetch_failed` with class and status and keeps the other stores' deals while
recording failures in an optional `failures` list. `log_event()` writes
`event key=value` lines (no emoji) and the log file resolves under the project root.
`python -m src.healthcheck` covers token, data dir, cache, gateway heartbeat and one
request per store, with `--json` (sentinel line) and `--no-network` modes, and
`scripts/neko-watchdog.sh` uses it so a degraded bot is reported as unhealthy rather
than only when the unit dies. Gate evidence: a stale heartbeat produced
`🟠 ... gateway_heartbeat: stale: last heartbeat 10800s ago (pid 46486)`, and the live
journal shows `steam_fetch_started/steam_fetch_ok/epic_fetch_ok/gog_fetch_ok`.

**Why:** F3, F4.

**Changes**

1. `src/utils/logging.py`: `get_logger(name)` returning a JSON-ish formatter
   (`time level logger event key=value ...`), plus `log_event(logger, "deals_fetched", store="epic", count=2, duration_ms=412)`.
2. Event naming convention: snake_case, past tense, no emoji, one event per outcome
   (`steam_fetch_ok`, `steam_fetch_failed`, `cache_hit`, `cache_miss`, `deal_filter_applied`).
   User-facing strings stay Indonesian and live in `src/locales/`.
3. Error taxonomy in `src/api/errors.py`:

   ```python
   class StoreError(Exception): store: str; status: int | None; detail: str
   class StoreRateLimited(StoreError): retry_after: float
   class StoreSchemaChanged(StoreError): ...
   ```

   Clients raise; `deal_pipeline` catches per store, logs `*_fetch_failed` with status, and
   returns partial results plus a `failures` list.
4. Boundary policy: cogs do not swallow. `NekoCommandTree.on_error` logs `command_failed`
   with `exc_info=True` and shows the user a generic message.
5. `python -m src.healthcheck --json` → checks token present, `DATA_DIR` writable, cache
   reachable, each store reachable (HEAD/short GET), gateway connected (from a heartbeat file
   written by `on_ready`). Exit 0/1. `scripts/neko-watchdog.sh` switches to this when present.

**Acceptance**

- `journalctl -u neko-discount | grep -c '❌'` decreases to near zero for non-user-facing paths.
- `grep 'store_fetch_failed'` finds a failing store immediately (test by pointing a client at a
  bad host in a fixture).
- `/status` unchanged for users; healthcheck returns valid JSON.

**Risk:** touching 175 call sites at once. **Mitigation:** phase it — infrastructure + 3 stores +
scheduler first, cogs in a second commit; behaviour-preserving rewrites only.

**Effort:** 1.5 h.

### R4 — Cache backend

**Status:** done. `src/services/cache.py` defines `CacheBackend` and
`SqliteCacheBackend` (`key, payload, created_at, ttl_seconds`, one row per key) with
sync methods plus `aget`/`aset`/`aclear_expired`/`aclear_all` wrappers and hit/miss
counters. A corrupt or truncated file is quarantined as `<file>.corrupt-<timestamp>` and
rebuilt (`cache_recovered`), and the healthcheck reports `entries/hits/misses` from the
same counters. `ExcelCache` is a deprecated shim; every call site uses `deal_cache`.
`pandas` and `openpyxl` moved to the `dev` extra - `python -c "import src.bot"` with both
blocked from `sys.meta_path` imports cleanly, and the TTL matrix (fresh, boundary
inside/outside, expired, missing, corrupt, truncated) lives in
`tests/test_cache_backend.py`.

**Why:** F7.

**Changes**

1. `src/services/cache.py` defines `CacheBackend` (`get`, `set`, `clear_expired`, `clear_all`,
   async wrappers) and `SqliteCacheBackend` using stdlib `sqlite3` with
   `(key TEXT PRIMARY KEY, payload TEXT, created_at REAL, ttl_seconds INTEGER)`.
2. `ExcelCache` keeps its class but delegates to the new backend for one release; call sites
   switch to the injected backend. `fetch_deals` uses the interface only.
3. Remove `pandas` and `openpyxl` from runtime dependencies once nothing else imports them
   (check: `pytest` suite must still pass; they may move to `dev` for fixtures).
4. Add hit/miss counters, exposed through the healthcheck.

**Acceptance**

- `/cek` twice in a row: second call logs `cache_hit`, latency drops.
- A truncated or corrupt cache file is recovered by deleting the file at startup instead of
  crashing (`cache_recovered` event).
- `pandas` no longer imported at runtime (`python -c "import src.bot"` with pandas uninstalled
  in a scratch venv).

**Risk:** subtle TTL differences. **Mitigation:** the SQLite backend is tested against the same
TTL matrix as the old one (fresh, expired, missing, corrupt).

**Effort:** 1.5 h.

### R5 — Names and file sizes

**Why:** F6, plus two files over 450 LOC.

**Changes**

1. `src/cogs/test_scheduler.py` → `src/cogs/scheduler_commands.py` (`/test_scheduler` command
   unchanged; pytest excludes `src/` anyway, but the name keeps confusing tooling and readers).
2. `src/services/notification_service.py` (600 LOC) → `notification_scheduler.py` (loop, state)
   + `notification_formatter.py` (embeds, deal selection).
3. `src/cogs/help_command.py` (464 LOC) → content moved to `src/content/help.py`, cog keeps
   the command and the view.
4. Keep `src/cogs/*` otherwise untouched.

**Status:** done.

**Acceptance**

- No module over 350 LOC (`settings_commands.py` 347, `wishlist_commands.py` 336,
  `notification_service.py` 316); `git grep -n "from src.cogs.test_scheduler"` empty.
- Command tree identical (39 commands, same order); suite green
  (`tests/test_cogs_test_scheduler.py` renamed to match).
- Both compatibility shims deleted: `src/services/fetch_deals.py`, `src/utils/excel_cache.py`.

**Effort:** 1 h.

---

## 6. Logging, error and health specifications

### 6.1 Log events (examples)

```
2026-11-04T21:31:02Z INFO  neko.api.epic      epic_fetch_ok      region=us count=2 duration_ms=418
2026-11-04T21:31:02Z WARN  neko.api.steam     steam_fetch_failed status=503 detail=html_body duration_ms=2011
2026-11-04T21:31:02Z INFO  neko.cache        cache_hit          key=all_deals:us:min50 age_s=42
2026-11-04T21:31:02Z ERROR neko.commands     command_failed     command=cek user=6190… exc=TimeoutError
```

Rules: one line per outcome, snake_case event, no emoji, secrets never logged (webhook URLs and
tokens are redacted by the formatter as a safety net).

### 6.2 What stays Indonesian

Embeds, embed field labels, command descriptions, user-facing errors. Those live in
`src/locales/{en,id}.py` and are not touched by this refactor.

### 6.3 Error flow

```
client.fetch()  -> raises StoreError/StoreRateLimited/StoreSchemaChanged
deal_pipeline   -> catches per store, records failure, keeps partial results
cog             -> no blanket except; tree.on_error handles anything unexpected
```

---

## 7. Sequencing and gates

| Order | Package | Gate before moving on |
| --- | --- | --- |
| 1 | Golden fixtures (part of R1, committed first) | fixture replay green on untouched code |
| 2 | R1 store adapters | done — golden output identical, 39 commands, suite green |
| 3 | R2 data dir | done — bot runs from `/tmp`, state intact, suite green |
| 4 | R3 logging/errors/healthcheck | done — healthcheck JSON valid, failing store visible, suite green |
| 5 | R4 cache backend | done — TTL matrix green, pandas not imported at runtime |
| 6 | R5 names and file sizes | done — no module over 350 LOC, 39 commands identical, suite green |
| 7 | Documentation | done — OPERATIONS/CONFIGURATION/CONTRIBUTING written, README de-duplicated, version 2.1.0 |

After every gate: `sudo systemctl restart neko-discount` + journal check + smoke test
`/status`, `/cek`, `/gratis`, `/epic`.

---

## 8. Test strategy

- Keep the 571 tests as-is; they are the regression net.
- Add, in this order:
  1. `tests/test_store_golden.py` — recorded payloads → normalised deals, byte-compared.
  2. `tests/test_deal_pipeline.py` — store selection, filter composition, partial-failure
     behaviour (one store raises, others still return).
  3. `tests/test_paths.py` — DATA_DIR resolution, legacy migration, read-only dir handling.
  4. `tests/test_healthcheck.py` — JSON shape and exit codes with fakes.
  5. `tests/test_cache_backend.py` — TTL matrix, corrupt file recovery, concurrency.
- Coverage floor: keep ≥85% overall; no module below 70%.

---

## 9. Documentation plan (after R5) — done

1. `docs/ARCHITECTURE.md` — rewritten around the target module map, one sequence diagram for
   `/cek` (cache → clients → pipeline → embed) and one for the daily scheduler.
2. `docs/OPERATIONS.md` — runbook: restart, where logs live, the exact log events to grep for
   each failure class, healthcheck usage, watchdog wiring, how to rotate the token.
3. `docs/CONFIGURATION.md` — every config key, type, default, where it is persisted, what
   command changes it.
4. `docs/CONTRIBUTING.md` — add the "no second store implementation" rule and the log event
   naming rule.
5. `README.md` — quickstart + pointers, no duplicated content.

---

## 10. Definition of done

- All six phases merged, each with its own gate evidence.
- 39 commands identical, suite green, ruff/mypy clean.
- `fetch_deals.py` gone or a ≤40 LOC shim; no module above 350 LOC.
- Bot starts correctly from any working directory.
- `python -m src.healthcheck --json` is what the watchdog runs.
- Docs describe the code as it is, not as it was.

---

## 11. Risk register

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Store parsing drift during R1 | wrong prices/deals | golden fixtures recorded before refactor, compared in CI |
| Live state lost during R2 migration | user settings, wishlists | copy → verify → delete, timestamped backup |
| Partial log migration leaves mixed styles | harder grep | migrate per subsystem, keep a `log_style_legacy` counter until done |
| SQLite cache differs from Excel TTL semantics | stale or missing data | TTL matrix tests, one-release dual-run behind the interface |
| Renames break imports | boot failure | renames are last, suite + import smoke test |

---

## 12. Explicitly rejected

- Migrating all deal dicts to the `Deal` dataclass: high churn, no troubleshooting benefit.
  If typing is wanted, add a `DealDict(TypedDict)` in `src/models` and annotate clients only.
- Rewriting cogs into a different command framework: current cog layout is idiomatic and tested.
- New stores or features: separate decision after the refactor lands.

---

## 13. Per-phase checklist

```
[ ] golden fixtures green before touching code (R1 only)
[ ] ruff check + ruff format --check clean
[ ] mypy clean (59 source files)
[ ] pytest green, coverage >= 85%
[ ] dump_commands diff vs baseline_commands.json empty
[ ] systemctl restart + journal clean (no traceback, no new warnings)
[ ] smoke: /status /cek /gratis /epic
[ ] CHANGELOG entry under [Unreleased]
[ ] single commit series, message states the finding it closes
```
