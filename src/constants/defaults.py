"""
Default configuration values.

This module contains all default values used throughout the bot,
including region settings, scan limits, cache settings, and rate limits.
All defaults are centralized here to make it easy to adjust bot behavior
without searching through the codebase.

Classes:
    DefaultConfig: Frozen dataclass containing all default values

Constants:
    DEFAULTS: Singleton instance of DefaultConfig for easy access
    COMMAND_COOLDOWNS: Dictionary of command-specific cooldown values
    GLOBAL_RATE_LIMITS: Dictionary of global rate limits per command
    USER_RATE_LIMITS: Dictionary of per-user rate limits per command

Example Usage:
    >>> from src.constants.defaults import DEFAULTS, COMMAND_COOLDOWNS
    >>>
    >>> # Access default values
    >>> limit = DEFAULTS.SCAN_LIMIT  # 20
    >>> region = DEFAULTS.REGION  # "us"
    >>>
    >>> # Get command cooldown
    >>> cooldown = COMMAND_COOLDOWNS.get("diskon", COMMAND_COOLDOWNS["default"])
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DefaultConfig:
    """
    Default configuration values for the bot.

    This frozen dataclass contains all default values used when
    configuration is missing or invalid. Values are organized by category.

    Categories:
        - Region settings: Default region and language
        - Scan settings: Limits and thresholds for deal scanning
        - Cache settings: TTL and cleanup intervals
        - UI settings: Theme and pagination
        - Rate limit settings: Cooldowns and request limits
        - Wishlist settings: Size limits
        - Notification settings: Check intervals
        - Currency settings: Conversion rates

    Attributes:
        REGION: Default region code for pricing ("us")
        LANGUAGE: Default language code ("en")
        SCAN_LIMIT: Default number of deals to fetch (20)
        MAX_SCAN_LIMIT: Maximum allowed scan limit (100)
        MIN_DISCOUNT: Minimum discount percentage to show (50)
        CACHE_TTL_SECONDS: Cache time-to-live in seconds (3600)
        CACHE_CLEANUP_DAYS: Days before cache cleanup (7)
        EXCEL_CACHE_FILE: Excel cache filename ("cache_data.xlsx")
        THEME: Default UI theme ("colorful")
        ITEMS_PER_PAGE: Items per pagination page (5)
        GLOBAL_REQUESTS_PER_MINUTE: Global rate limit (30)
        USER_REQUESTS_PER_MINUTE: Per-user rate limit (10)
        COMMAND_COOLDOWN_SECONDS: Default command cooldown (3)
        MAX_WISHLIST_SIZE: Maximum wishlist entries (20)
        NOTIFICATION_CHECK_INTERVAL_HOURS: Notification check interval (4)
        USD_TO_IDR_RATE: USD to IDR conversion rate (15000)
        USD_TO_JPY_RATE: USD to JPY conversion rate (140)
    """

    # Region settings
    REGION: str = "us"
    """Default region code for game pricing."""

    LANGUAGE: str = "en"
    """Default language code for bot messages."""

    # Scan settings
    SCAN_LIMIT: int = 20
    """Default number of deals to fetch per store."""

    MAX_SCAN_LIMIT: int = 100
    """Maximum allowed scan limit."""

    MIN_DISCOUNT: int = 50
    """Minimum discount percentage to display."""

    # Cache settings
    CACHE_TTL_SECONDS: int = 3600
    """Cache time-to-live in seconds (1 hour)."""

    CACHE_CLEANUP_DAYS: int = 7
    """Days before old cache entries are cleaned up."""

    EXCEL_CACHE_FILE: str = "cache_data.xlsx"
    """Filename for Excel-based cache storage."""

    # UI settings
    THEME: str = "colorful"
    """Default UI theme for embeds."""

    ITEMS_PER_PAGE: int = 5
    """Number of items per pagination page."""

    # Rate limit settings - Global
    GLOBAL_REQUESTS_PER_MINUTE: int = 30
    """Maximum requests per minute globally."""

    # Rate limit settings - User
    USER_REQUESTS_PER_MINUTE: int = 10
    """Maximum requests per minute per user."""

    # Rate limit settings - Command cooldowns (seconds)
    COMMAND_COOLDOWN_SECONDS: int = 3
    """Default cooldown between command uses."""

    DISKON_COOLDOWN_SECONDS: int = 10
    """Cooldown for /diskon command."""

    GRATIS_COOLDOWN_SECONDS: int = 10
    """Cooldown for /gratis command."""

    CEK_COOLDOWN_SECONDS: int = 10
    """Cooldown for /cek command."""

    STATUS_COOLDOWN_SECONDS: int = 30
    """Cooldown for /status command."""

    # Rate limit settings - Command-specific global limits (per minute)
    DISKON_GLOBAL_LIMIT: int = 20
    """Global rate limit for /diskon command."""

    GRATIS_GLOBAL_LIMIT: int = 20
    """Global rate limit for /gratis command."""

    CEK_GLOBAL_LIMIT: int = 20
    """Global rate limit for /cek command."""

    STATUS_GLOBAL_LIMIT: int = 10
    """Global rate limit for /status command."""

    # Rate limit settings - Command-specific user limits (per minute)
    DISKON_USER_LIMIT: int = 5
    """Per-user rate limit for /diskon command."""

    GRATIS_USER_LIMIT: int = 5
    """Per-user rate limit for /gratis command."""

    CEK_USER_LIMIT: int = 5
    """Per-user rate limit for /cek command."""

    STATUS_USER_LIMIT: int = 2
    """Per-user rate limit for /status command."""

    # Wishlist settings
    MAX_WISHLIST_SIZE: int = 20
    """Maximum number of games in a user's wishlist."""

    # Notification settings
    NOTIFICATION_CHECK_INTERVAL_HOURS: int = 4
    """Hours between notification checks."""

    # Currency conversion rates (approximate)
    USD_TO_IDR_RATE: int = 15000
    """Approximate USD to Indonesian Rupiah conversion rate."""

    USD_TO_JPY_RATE: int = 140
    """Approximate USD to Japanese Yen conversion rate."""


# Singleton instance for easy access
DEFAULTS = DefaultConfig()
"""Singleton instance of DefaultConfig for convenient access to default values."""


# Command cooldowns dictionary (for compatibility with rate_limiter.py)
COMMAND_COOLDOWNS = {
    "diskon": DEFAULTS.DISKON_COOLDOWN_SECONDS,
    "gratis": DEFAULTS.GRATIS_COOLDOWN_SECONDS,
    "cek": DEFAULTS.CEK_COOLDOWN_SECONDS,
    "status": DEFAULTS.STATUS_COOLDOWN_SECONDS,
    "default": DEFAULTS.COMMAND_COOLDOWN_SECONDS,
}
"""Dictionary mapping command names to their cooldown values in seconds."""

# Global rate limits dictionary (for compatibility with rate_limiter.py)
GLOBAL_RATE_LIMITS = {
    "diskon": DEFAULTS.DISKON_GLOBAL_LIMIT,
    "gratis": DEFAULTS.GRATIS_GLOBAL_LIMIT,
    "cek": DEFAULTS.CEK_GLOBAL_LIMIT,
    "status": DEFAULTS.STATUS_GLOBAL_LIMIT,
    "default": DEFAULTS.GLOBAL_REQUESTS_PER_MINUTE,
}
"""Dictionary mapping command names to their global rate limits per minute."""

# User rate limits dictionary (for compatibility with rate_limiter.py)
USER_RATE_LIMITS = {
    "diskon": DEFAULTS.DISKON_USER_LIMIT,
    "gratis": DEFAULTS.GRATIS_USER_LIMIT,
    "cek": DEFAULTS.CEK_USER_LIMIT,
    "status": DEFAULTS.STATUS_USER_LIMIT,
    "default": DEFAULTS.USER_REQUESTS_PER_MINUTE,
}
"""Dictionary mapping command names to their per-user rate limits per minute."""
