# Changelog

All notable changes to Neko Discount Discord Bot will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Nothing yet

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
