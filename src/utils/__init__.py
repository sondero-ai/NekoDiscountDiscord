"""
Utilities module for Neko Discount Discord Bot.

This module provides utility functions and classes including configuration
management, embed styling, rate limiting, and logging.
"""

from src.utils.config_manager import ConfigManager, config_manager
from src.utils.embed_styles import (
    create_embed,
    success_embed,
    error_embed,
    warning_embed,
    info_embed,
    store_embed,
    DISCORD_BLURPLE,
    DISCORD_GREEN,
    DISCORD_RED,
    DISCORD_YELLOW,
    EMOJIS,
)
from src.utils.rate_limiter import RateLimiter, rate_limiter
from src.utils.logger import logger

__all__ = [
    # Config
    "ConfigManager",
    "config_manager",
    # Embed styles
    "create_embed",
    "success_embed",
    "error_embed",
    "warning_embed",
    "info_embed",
    "store_embed",
    "DISCORD_BLURPLE",
    "DISCORD_GREEN",
    "DISCORD_RED",
    "DISCORD_YELLOW",
    "EMOJIS",
    # Rate limiter
    "RateLimiter",
    "rate_limiter",
    # Logger
    "logger",
]
