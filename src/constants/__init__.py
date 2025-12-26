"""
Constants module for Neko Discount Discord Bot.

This module centralizes all constant values used throughout the bot,
including API endpoints, colors, emojis, and default configurations.
By keeping all constants in one place, we ensure consistency and make
it easy to update values without searching through the codebase.

Submodules:
    - api_endpoints: API URLs for Steam, Epic Games, GOG, and SteamSpy
    - colors: Discord embed colors with EmbedColors class
    - emojis: Emoji definitions with Emojis class
    - defaults: Default configuration values with DefaultConfig dataclass

Example Usage:
    >>> from src.constants import EmbedColors, Emojis, DEFAULTS
    >>>
    >>> # Get store-specific color
    >>> color = EmbedColors.get_store_color("steam")  # (0, 170, 255)
    >>>
    >>> # Get store emoji
    >>> emoji = Emojis.get_store_emoji("epic")  # "🌟"
    >>>
    >>> # Access default values
    >>> limit = DEFAULTS.SCAN_LIMIT  # 20
"""

from src.constants.api_endpoints import (
    SteamAPI,
    SteamSpyAPI,
    EpicAPI,
    GogAPI,
    API_TIMEOUT_SECONDS,
    API_RETRY_COUNT,
    API_RETRY_DELAY_SECONDS,
    DEFAULT_THUMBNAIL_URL,
)
from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis, DIVIDER, EMOJIS
from src.constants.defaults import (
    DefaultConfig,
    DEFAULTS,
    COMMAND_COOLDOWNS,
    GLOBAL_RATE_LIMITS,
    USER_RATE_LIMITS,
)

__all__ = [
    # API Endpoints
    "SteamAPI",
    "SteamSpyAPI",
    "EpicAPI",
    "GogAPI",
    "API_TIMEOUT_SECONDS",
    "API_RETRY_COUNT",
    "API_RETRY_DELAY_SECONDS",
    "DEFAULT_THUMBNAIL_URL",
    # Colors
    "EmbedColors",
    # Emojis
    "Emojis",
    "DIVIDER",
    "EMOJIS",
    # Defaults
    "DefaultConfig",
    "DEFAULTS",
    # Rate limits
    "COMMAND_COOLDOWNS",
    "GLOBAL_RATE_LIMITS",
    "USER_RATE_LIMITS",
]
