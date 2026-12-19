# NekoDiscount

[![License](https://img.shields.io/github/license/sondero-ai/NekoDiscountDiscord?color=blue)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![discord.py](https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white)
![Tests](https://img.shields.io/badge/tests-886%20passing-brightgreen)
![Ruff](https://img.shields.io/badge/style-ruff-261230)
[![Last commit](https://img.shields.io/github/last-commit/sondero-ai/NekoDiscountDiscord)](https://github.com/sondero-ai/NekoDiscountDiscord/commits/main)

A self-hosted Discord bot that tracks game discounts and free giveaways across **Steam**,
**Epic Games Store** and **GOG**, ranks them by quality, and serves them through 39 slash
commands, wishlist alerts and a daily channel digest.

```
🎁 Game Gratis                                   Region: US

PlateUp!
> 🎁 Gratis · 🌟 Epic Games
> ⏱️ Gratis sampai 19 Des 2026

Train Sim World® 7: Metrolink Holiday Train Pack
> 🎁 Gratis · 🎮 Steam
> ⭐ C
```

Shown with the Indonesian locale (`id`); the same rows render in English with `/language en`.
`/cek` adds a summary page, discount sections and a pagination view.

## Why it is not just a scraper

- **Three stores behind one pipeline.** Steam (search + free-to-keep probe), Epic
  (giveaways) and GOG (two catalog pages) all return the same `Deal`, so a failing store
  degrades the result set instead of breaking the command.
- **Ranked, not just listed.** Every row gets a review-based tier (`S` → `C`, thresholds per
  store), the cheapest and the reviewed titles are merged, one store cannot fill the whole
  page, and Steam rows under 500 reviews are dropped.
- **Cached on disk.** Listings live in SQLite (`data/deals_cache.sqlite3`) with a
  configurable `CACHE_TTL`; the cache entry is the full ranked list, so any limit is served
  from one hit. The daily digest warms that entry for the region it just scanned.
- **Price history.** Every scan records a point per game per day (`data/price_history.json`,
  180-day window), which is what powers the `📉 all-time low` badge and its notification.
- **Quiet about failures, loud about real ones.** Store fetch and the readiness probe retry
  the host's flaky egress; a watchdog re-probes before it pages, and a network-only blip is
  never reported as a dead bot.
- **Deterministic tests, no network.** 886 tests replay recorded store payloads from
  `tests/fixtures/`, compare the slash-command tree with a recorded baseline and keep every
  writable file inside a temp directory.

## Features

- **Deal scanning** across Steam, Epic Games Store and GOG with a minimum-discount filter.
- **Store and genre listings** with pagination (8 rows per page) and tier badges.
- **Free-game detection** for titles currently 100% off, plus a 30-minute giveaway watcher.
- **Wishlists** per user (up to 20 entries) with discount notifications.
- **Personal subscriptions**: free games, wishlist discounts and all-time-low prices.
- **Channel subscriptions**: a daily digest per region and language.
- **Localized pricing** (`us` USD, `id` IDR, `jp` JPY) and localized GOG catalogue prices.
- **English and Indonesian** UI strings, stored per user.
- **Webhook fan-out** for big deals (75%+ off) to other Discord channels.
- **Leaderboard and personal stats** for deal-hunting activity.
- **Per-user and global rate limiting** with command cooldowns.
- **Privacy controls**: `/privacy` summary and `/remove_my_data` deletion.
- **Operations support**: `/status` health metrics, file and Discord-channel logging,
  systemd restart policy, an `OnFailure` alert hook and a standalone healthcheck.

## Command reference

39 slash commands. Admin commands require `ADMIN_IDS` or a Discord
`Manage Server` / `Administrator` permission.

### Deals and stores

| Command | What it does |
| --- | --- |
| `/cek [limit] [tier]` | Latest deals from every store, ranked by tier then discount. |
| `/diskon [min_percent] [store] [limit]` | Deals at or above a discount threshold. |
| `/gratis [limit]` | Games currently 100% off. |
| `/filtergenre <genre> [limit]` | Deals in one genre, with autocomplete. |
| `/listgenres` | Genres available to `/filtergenre`. |
| `/steam`, `/epic`, `/gog` `[limit]` | Deals from a single store. |

### Wishlist and notifications

| Command | What it does |
| --- | --- |
| `/wishlist` | View your wishlist. |
| `/addgame <game_name>`, `/removegame <game_name>`, `/clearwishlist` | Manage it. |
| `/subscribe <free\|wishlist\|all_time_low\|all>` | Personal notifications. |
| `/unsubscribe <type>`, `/notification_status` | Stop one, or inspect what is active. |
| `/channel_subscribe [region] [language]` | Daily digest for the current channel. |
| `/channel_unsubscribe` | Stop the channel digest. |

### Settings

| Command | What it does |
| --- | --- |
| `/language id\|en` | Interface language. |
| `/setregion us\|id\|jp` | Price region. |
| `/setdiscount <percent>` | Minimum discount for listings. |
| `/setscan <limit>` | Results per store (max 100). |
| `/settheme colorful\|dark\|minimal` | Embed theme (admin). |
| `/reload_config` | Reload `config.json` (admin). |

### Community, admin and info

| Command | What it does |
| --- | --- |
| `/leaderboard`, `/mystats` | Deal-hunting leaderboard and your stats. |
| `/status [detail]` | Bot health, CPU, memory and disk metrics. |
| `/webhook_add`, `/webhook_remove`, `/webhook_list`, `/webhook_test` | Deal webhooks. |
| `/test_scheduler` | Run the daily digest immediately. |
| `/viewfeedback`, `/exportfeedback` | Review or export user feedback (admin). |
| `/help`, `/about`, `/ping`, `/privacy`, `/remove_my_data`, `/feedback [message]` | Info and feedback. |

## Quick start

Requirements: Linux, Python 3.12, [uv](https://docs.astral.sh/uv/), and a Discord
application with a bot user.

```bash
git clone https://github.com/sondero-ai/NekoDiscountDiscord.git /opt/neko-discount
cd /opt/neko-discount

make install                                    # .venv + runtime and dev dependencies
cp config.example.json data/config.json         # then edit ADMIN_IDS / ADMIN_CHANNEL_ID

sudo cp deploy/neko-discount.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now neko-discount

./setup.sh                                      # asks for DISCORD_TOKEN, restarts, waits for login
```

`setup.sh` writes the token to `.env` (mode `600`), restarts the unit, and only reports
success once the bot has logged in (`./setup.sh --force` replaces an existing token). The
service templates pin `User=neko` and `/opt/neko-discount`; edit both if your host differs.

For a foreground run without systemd, put `DISCORD_TOKEN=...` in `.env` and run `make run`.

### Inviting the bot

The bot is self-hosted, so there is no public invite link. In the
[Discord Developer Portal](https://discord.com/developers/applications), open the
application → **OAuth2 → URL Generator**, tick `bot` and `applications.commands`, and grant
View Channels, Send Messages, Send Messages in Threads, Embed Links, Attach Files, Read
Message History, Add Reactions and Use Slash Commands. Enable the **Message Content**,
**Server Members** and **Presence** intents on the Bot page.

## Configuration

The token lives only in `.env` (`DISCORD_TOKEN`, mode `600`). Everything else lives in
`data/config.json`, created on first start from `src/constants/defaults.py`; subscriptions,
webhooks, wishlists and price history sit in the same `data/` directory (`NEKO_DATA_DIR`).

| Key | Default | What it does |
| --- | --- | --- |
| `MIN_DISCOUNT` | `50` | Minimum discount for `/cek`, `/diskon`, store and genre listings. |
| `SCAN_LIMIT` | `20` | Rows fetched per store per command. |
| `CACHE_TTL` | `3600` | Seconds a cached listing is valid (read at boot). |
| `UPDATE_HOUR` | `9` | Hour (WIB) of the daily digest. |
| `ADMIN_IDS` | `[]` | Users allowed to change global settings. |
| `ADMIN_CHANNEL_ID` | `null` | Channel that receives WARNING+ log embeds. |
| `SUBSCRIBED_CHANNELS` | `{}` | Daily digest subscriptions per channel. |

Every key, its default, which command changes it and which keys are inert leftovers is in
[docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## Deployment

Production runs under systemd: `neko-discount.service` for the bot,
`neko-free-giveaway.timer` for the 30-minute giveaway watcher, and
`neko-discount-alert.service` (`OnFailure=`) for the crash alert. Templates are in
`deploy/`; the upgrade and rollback procedure is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
A `Dockerfile` is included for other hosts — systemd remains the supported production path.

## Development

```bash
make install     # .venv
make check       # ruff lint + format check, mypy, pytest
make run         # run the bot in the foreground (needs .env)
make coverage    # pytest with coverage on src/
make fmt         # ruff format and autofix
```

`make check` is the gate: 886 tests, `ruff`, `mypy`. Two more checks guard data quality:

```bash
.venv/bin/python tools/update_store_golden.py --check     # replayed fixtures match the golden baseline
git diff --exit-code tools/baseline_commands.json         # regenerate with tools/dump_commands.py
```

The suite needs no network and no Discord connection: store payloads are replayed from
`tests/fixtures/`, the slash-command tree is compared against `tools/baseline_commands.json`,
and `NEKO_DATA_DIR` plus `NEKO_LOG_DIR` point at a temporary directory per test so a run
never touches live state or the live log.

## Architecture

```mermaid
flowchart LR
    U[Slash command] --> C[src/cogs]
    C --> P[services.deal_pipeline.fetch_deals]
    P --> S[api: Steam / Epic / GOG]
    P --> K[(deals_cache.sqlite3)]
    P --> H[(price_history.json)]
    P --> F[notification_formatter]
    T[scheduler: daily digest] --> P
    G[tools/free_giveaway_watch] --> V[gateway API / webhook]
    F --> D[Discord embeds]
    SCH[systemd timers] --> G
    SCH --> T
```

```
main.py            entry point: dotenv, logging, run_bot()
src/bot.py         NekoBot: extension loading, tree sync, error handlers
src/cogs/          one Cog per command group
src/services/      fetching, scheduling, notifications, price history, cache
src/api/           Steam, Epic and GOG clients over a shared HTTP base
src/models/        Deal / WishlistItem dataclasses and the tier rules
src/ui/            pagination, autocomplete, views, embeds
src/content/       static copy (help text)
src/config/        runtime paths (NEKO_DATA_DIR, legacy migration)
src/utils/         config, logging, rate limiting, security
src/locales/       en / id message catalogues
tools/             offline probes, golden baseline, giveaway watcher
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the request path, extension loading,
background tasks and the failure model.

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Request path, background tasks, failure model |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every config key, env var and reload rule |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Runbook: restart, logs, healthcheck, alerts, backups |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | systemd install, upgrade, rollback |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Layout rules and the gates a change must pass |
| [docs/design/](docs/design/) | Historical design notes: refactor blueprint, Steam source rework |
| [SECURITY.md](SECURITY.md) | How to report a vulnerability |

## Contributing

Issues and pull requests are welcome. Read [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)
first: commands stay in `src/cogs/`, store parsing only in `src/api/`, user-facing strings in
`src/locales/`, and `make check` must pass. Never commit `.env`, `data/` or `logs/`.

## Security

Report vulnerabilities through GitHub's private vulnerability reporting (Security tab).
Never paste a token, webhook URL or user data into an issue. Details in
[SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2025-2026 Sondero.

## Credits

Built on [discord.py](https://github.com/Rapptz/discord.py) and
[aiohttp](https://github.com/aio-libs/aiohttp); the cache is SQLite from the standard
library. Deal data comes from the public Steam, Epic Games Store and GOG catalogue
endpoints. This project is not affiliated with, endorsed by or sponsored by any of those
stores; all names and prices belong to their respective owners.
