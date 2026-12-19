# Configuration

Two files hold configuration and they are not interchangeable:

- `.env` — secrets only (`DISCORD_TOKEN`). Mode `600`, never committed, loaded by
  absolute path from the project root.
- `data/config.json` (inside `NEKO_DATA_DIR`) — everything else. Created from defaults on
  first start, rewritten by the commands in the table below.

Per-user state lives next to it in `data/user_settings.json` (region and language),
`data/wishlists.json`, `data/price_history.json`, `data/feedback.json`.

## Keys read at runtime

| Key | Type | Default | Read by | Change it with |
| --- | --- | --- | --- | --- |
| `ADMIN_IDS` | list of user ID strings | `[]` | `utils/security.check_global_permissions` | editing the file + `/reload_config` |
| `ADMIN_CHANNEL_ID` | channel ID or `null` | `null` | `bot.py`, `cogs/info_commands.py` | editing the file |
| `MIN_DISCOUNT` | int 1..100 | `50` | `config_manager.get_min_discount()`, deal pipeline | `/setdiscount` |
| `SCAN_LIMIT` | int 1..100 | `20` (runtime file may hold 100) | command handlers building `fetch_deals(limit=...)` | `/setscan` |
| `CACHE_TTL` | int seconds | `3600` | `bot.py` hands it to `deal_cache.ttl_seconds` at boot | editing the file (needs restart) |
| `UI_THEME` | `colorful` \| `dark` \| `minimal` | `colorful` | `utils/theme_manager` | `/settheme` |
| `UPDATE_HOUR` | int 0..23 (WIB) | `9` (absent from the file = 09:00) | `services/scheduler.py` daily push | editing the file + `/reload_config` |
| `SUBSCRIBED_CHANNELS` | map channel ID → `{region, language, subscribed_by, subscribed_at}` | `{}` | `services/scheduler.py`, `notification_service.py` | `/subscribe` / `/unsubscribe` |
| `WEBHOOKS` | map name → webhook URL | `{}` | `utils/discord_webhook.py` | `/webhook_add`, `/webhook_remove` |
| `CHANNEL_ID` | list of channel IDs (legacy broadcast list) | `[]` | `cogs/info_commands.py` | editing the file |
| `RATE_LIMIT` | map `GLOBAL_REQUESTS_PER_MINUTE`, `USER_REQUESTS_PER_MINUTE`, `COMMAND_COOLDOWN_SECONDS` | 30 / 10 / 3 | `utils/rate_limiter.py` | editing the file (needs restart) |
| `USER_LANGUAGES` | map user ID → `en` \| `id` | `{}` | `utils/language_manager.py` | `/language` |
| `LEADERBOARD` | map user ID → counters | `{}` | `services/leaderboard.py` | written by the bot |
| `VERSION` | string | package version | `cogs/info_commands.py` | releases only |

`MIN_DISCOUNT` is also honoured from the environment: if `MIN_DISCOUNT` is set in `.env`
it wins over the file and `/setdiscount` then only affects the in-memory value until a
restart. Leave it unset unless you want that pinning.

`/cek` also takes an optional `tier` choice (`all` default, `S`, `A`, `B`) and `/setdiscount`
plus the tier are both part of its cache key (`all_deals:{region}:min{N}:tier{X}`), so changing
either misses the cache instead of serving a stale listing. The two filters compose: `MIN_DISCOUNT`
cuts first, then the tier narrows further — `tier=S` cannot resurrect a row under the discount
threshold. Rows from stores without review data (Epic, live giveaways) always pass the tier filter.
The row limit is not part of the key: the entry holds the whole ranked list and `fetch_deals`
slices it on the way out, so one entry answers any limit. After the daily push the scheduler
writes that listing for each region itself (`browse_cache_warmed`), so the first `/cek` of the
morning is a cache hit.

`ADMIN_IDS` gates every command that mutates process-global state: `/webhook_*`,
`/setdiscount`, `/setscan`, `/settheme`, `/reload_config`. When the list is empty the
check falls back to the caller's guild permissions, and it fails closed in DMs.

## Keys present but inert

These keys still exist in `data/config.json` and nothing reads them. They are leftovers
from earlier versions; leave them alone or delete them (nothing breaks either way).

| Key | Status |
| --- | --- |
| `CACHE_CLEANUP_DAYS` | unused — `clear_expired()` prunes by each entry's own TTL |
| `DEFAULT_REGION` | unused — the default region is `DEFAULTS.REGION` (`us`); users pick theirs with `/setregion` |
| `AUTO_PROMO_TIME` | unused — the daily push uses `UPDATE_HOUR` |
| `DEBUG_MODE`, `DEBUG_INTERVAL` | unused |
| `LOG_LEVEL` | unused — the logger is fixed at `INFO` in `src/utils/logger.py` |

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DISCORD_TOKEN` | bot token, required, `.env` only |
| `NEKO_DATA_DIR` | directory for all runtime state; default `<project>/data`; set explicit in the unit |
| `MIN_DISCOUNT` | optional pin for the minimum discount (see above) |
| `TZ` | process timezone; the unit sets `Asia/Jakarta`, so `UPDATE_HOUR=9` is 09:00 WIB |

## Reloading

`/reload_config` re-reads `config.json` and `user_settings.json`, re-applies
`MIN_DISCOUNT`, and replies with a redacted diff (`token`, `webhook`, `secret`, `password`,
`api_key`, `private_key` values print as `<redacted>`). Values that are read once at start
— `RATE_LIMIT`, `ADMIN_CHANNEL_ID`, `NEKO_DATA_DIR` — still need a restart.