# NekoDiscount

[![CI](https://github.com/sondero-ai/NekoDiscountDiscord/actions/workflows/ci.yml/badge.svg)](https://github.com/sondero-ai/NekoDiscountDiscord/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

A self-hosted Discord bot that tracks game discounts and free giveaways across
Steam, Epic Games and GOG, caches the results, and serves them through slash
commands, wishlist alerts and a scheduled daily push.

NekoDiscount is a single-process [discord.py](https://github.com/Rapptz/discord.py)
bot. Every command is a thin Cog: it parses input, calls a service and renders
a paginated embed. Store clients live behind one interface, so a failing store
degrades the result set instead of breaking the command.

## Features

- **Deal scanning** across Steam, Epic Games and GOG, filtered by minimum discount.
- **Store-specific and genre-filtered** listings with pagination and a 5-item page size.
- **Free game detection** for titles that are currently 100% off.
- **Wishlists** per user (up to 20 entries) with discount notifications.
- **Personal subscriptions** for free games, wishlist discounts and all-time-low prices.
- **Channel subscriptions** for a daily promo digest, configurable per region and language.
- **Localized pricing** (`us` USD, `id` IDR, `jp` JPY) and localized GOG catalog prices.
- **English and Indonesian** UI strings, stored per user.
- **Webhook fan-out** for big deals (75%+ off) to external Discord channels.
- **Leaderboard and personal stats** for deal hunting activity.
- **Excel-backed cache** (openpyxl/pandas) with TTL and periodic cleanup.
- **Per-user and global rate limiting**, plus command cooldowns.
- **Privacy controls**: `/privacy` summary and `/remove_my_data` deletion.
- **Operations support**: `/status` health metrics, file and Discord-channel
  logging, systemd restart policy and an `OnFailure` Discord alert hook.

## Commands

39 slash commands, grouped by purpose. Admin commands require `ADMIN_IDS` or
Discord `Manage Server`/`Administrator` permissions.

**Deals**
- `/cek [limit]` — latest deals from every store.
- `/diskon [min_percent] [store] [limit]` — deals at or above a discount threshold.
- `/gratis [limit]` — games currently free to claim.
- `/filtergenre <genre> [limit]` — deals filtered by genre, with autocomplete.
- `/listgenres` — genres available to `/filtergenre`.

**Stores**
- `/steam [limit]` — Steam deals.
- `/epic [limit]` — Epic Games Store deals.
- `/gog [limit]` — GOG deals.

**Wishlist**
- `/wishlist` — view your wishlist.
- `/addgame <game_name>` — add a game.
- `/removegame <game_name>` — remove a game.
- `/clearwishlist` — remove every entry.

**Settings**
- `/language en|id` — interface language.
- `/setregion us|id|jp` — price region.
- `/setdiscount <percent>` — personal minimum discount.
- `/setscan <limit>` — results per store (max 100).
- `/settheme colorful|dark|minimal` — embed theme (admin).
- `/reload_config` — reload `config.json` (admin).

**Notifications**
- `/subscribe free|wishlist|all_time_low|all` — personal notifications.
- `/unsubscribe <type>` — stop a personal subscription.
- `/notification_status` — current subscription state.
- `/channel_subscribe [region] [language]` — daily digest for the channel.
- `/channel_unsubscribe` — stop the channel digest.

**Community**
- `/leaderboard` — top deal hunters.
- `/mystats` — your own activity stats.

**Admin**
- `/status` — bot health, CPU, memory and disk metrics.
- `/webhook_add`, `/webhook_remove`, `/webhook_list`, `/webhook_test` — manage deal webhooks.
- `/test_scheduler` — trigger the daily push immediately.
- `/viewfeedback`, `/exportfeedback` — review or export user feedback.

**Info**
- `/help`, `/about`, `/ping`, `/privacy`, `/remove_my_data`, `/feedback [message]`.

## Quick start

Requirements: Linux, Python 3.12, [uv](https://docs.astral.sh/uv/), and a
Discord application with a bot user.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh      # if uv is missing
git clone https://github.com/sondero-ai/NekoDiscountDiscord.git
cd NekoDiscountDiscord

make install                                          # .venv + runtime and dev dependencies
cp config.example.json config.json                    # then edit ADMIN_IDS / ADMIN_CHANNEL_ID

sudo cp deploy/neko-discount.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now neko-discount

./setup.sh                                            # prompts for DISCORD_TOKEN, restarts, waits for login
```

`setup.sh` stores the token in `.env` with mode 600, restarts the unit and
reports success only after the bot logs in. Use `./setup.sh --force` to replace
an existing token.

For a foreground run without systemd, create `.env` yourself
(`DISCORD_TOKEN=...`) and run `make run`.

### Inviting the bot

There is no public invite link: the bot is self-hosted. In the
[Discord Developer Portal](https://discord.com/developers/applications), open
**OAuth2 → URL Generator**, select `bot` and `applications.commands`, then grant
View Channels, Send Messages, Send Messages in Threads, Embed Links, Attach
Files, Read Message History, Add Reactions and Use Slash Commands. Enable the
Message Content, Server Members and Presence intents on the Bot page.

## Configuration

Settings resolve as environment (`.env`) → `config.json` → `src/constants/defaults.py`.
Only the token belongs in `.env`; everything else lives in `config.json`.

| Key | Default | Purpose |
|---|---|---|
| `DISCORD_TOKEN` | — (required, `.env`) | Bot token. Startup aborts with `No Discord token found in .env` when empty. |
| `MIN_DISCOUNT` | `50` | Minimum discount percentage considered a deal. |
| `SCAN_LIMIT` | `100` | Results requested per store per scan (hard cap 100). |
| `CACHE_TTL` | `3600` | Seconds a cache entry stays valid before a re-scan. |
| `UPDATE_HOUR` | `9` | Hour (0–23, process timezone) of the daily channel push. `AUTO_PROMO_TIME` (`"09:00"`) is kept for compatibility and is not read by the scheduler. |
| `DEFAULT_REGION` | `us` | Fallback price region until a user sets one with `/setregion`. |
| `ADMIN_CHANNEL_ID` | `null` | Channel that receives log mirrors and feedback. Logging stays file-only when unset. |
| `ADMIN_IDS` | `[]` | Discord user IDs allowed to run admin commands outside a guild context. |
| `UI_THEME` | `colorful` | Embed theme: `colorful`, `dark` or `minimal`. |

`config.json` also holds runtime state written by the bot: `SUBSCRIBED_CHANNELS`,
`WEBHOOKS`, `LEADERBOARD`, `USER_LANGUAGES`, `RATE_LIMIT`, `CACHE_CLEANUP_DAYS`
and `LOG_LEVEL`. Per-user preferences and wishlists live in
`user_settings.json`, `global_settings.json` and `wishlists.json`.

## Development

```bash
make check      # ruff lint + format check, mypy, pytest — same as CI
make run        # run the bot in the foreground (needs .env)
make coverage   # pytest with coverage on src/
make fmt        # ruff format and autofix
```

The suite has 40 unit tests covering models, locales, config defaults, the rate
limiter and scheduler time math; no network or Discord connection is required.
Command-tree regressions are pinned in `tools/baseline_commands.json` and
refreshed with `tools/dump_commands.py`.

## Deployment

Production runs under systemd on a VPS. The unit, its `TZ=Asia/Jakarta` pin,
the crash-alert hook and the upgrade/rollback procedure are documented in
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). A `Dockerfile` is included for other
hosts and is built in CI; systemd remains the supported production path.

## Architecture

```
main.py            entry point: dotenv, logging, run_bot()
src/bot.py         NekoBot: extension loading, tree sync, error handlers
src/cogs/          one Cog per command group
src/services/      fetching, scheduling, notifications, price history
src/api/           Steam, Epic and GOG clients over a shared HTTP base
src/models/        Deal / WishlistItem dataclasses
src/ui/            embed pagination
src/utils/         config, logging, cache, rate limiting, security
src/locales/       en / id message catalogues
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the request path, extension
loading, background tasks and the failure model.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md)
first: commands stay in `src/cogs/`, store logic in `src/api/`, user-facing
strings in `src/locales/`, and `make check` must pass.

## License

MIT.

## Credits

Built on [discord.py](https://github.com/Rapptz/discord.py),
[aiohttp](https://github.com/aio-libs/aiohttp), [pandas](https://pandas.pydata.org/)
and [openpyxl](https://openpyxl.readthedocs.io/). Deal data comes from the
public Steam, Epic Games Store and GOG catalog endpoints; this project is not
affiliated with any of those stores.
