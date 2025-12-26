"""
Localization module for Neko Discount Discord Bot.

This module provides centralized message management with support for
multiple languages (English and Indonesian). All user-facing messages
are stored here to ensure consistency and enable easy translation.

Functions:
    get_message(key, lang, **kwargs): Get a localized message with interpolation
    get_available_languages(): Get list of supported language codes
    has_message(key, lang): Check if a message key exists

Constants:
    LOCALES: Dictionary mapping language codes to message dictionaries
    DEFAULT_LANGUAGE: Default language code ("en")

Example Usage:
    >>> from src.locales import get_message, get_available_languages
    >>>
    >>> # Get message in English (default)
    >>> msg = get_message("success.game_added", game_name="Cyberpunk 2077")
    >>> # "Game **Cyberpunk 2077** has been added to your wishlist!"
    >>>
    >>> # Get message in Indonesian
    >>> msg = get_message("success.game_added", "id", game_name="Cyberpunk 2077")
    >>> # "Game **Cyberpunk 2077** berhasil ditambahkan ke wishlist!"
    >>>
    >>> # Get available languages
    >>> langs = get_available_languages()  # ["en", "id"]
"""
from typing import Dict, Any

# Import locale modules
from src.locales import en
from src.locales import id as id_locale

# Available locales mapping
LOCALES: Dict[str, Dict[str, str]] = {
    "en": en.MESSAGES,
    "id": id_locale.MESSAGES,
}
"""Dictionary mapping language codes to their message dictionaries."""

# Default language
DEFAULT_LANGUAGE = "en"
"""Default language code used when requested language is not available."""


def get_message(key: str, lang: str = DEFAULT_LANGUAGE, **kwargs: Any) -> str:
    """
    Get a localized message with optional string interpolation.

    This function retrieves a message from the appropriate language dictionary
    and optionally replaces placeholders with provided values.

    Args:
        key: The message key to look up (e.g., "success.game_added").
             Keys use dot notation for organization (category.message_name).
        lang: Language code ("en" or "id"), defaults to English.
        **kwargs: Values to interpolate into the message template.
                 Placeholders in messages use {placeholder_name} syntax.

    Returns:
        The localized message string with placeholders replaced by kwargs values.
        Falls back to English if the key is not found in the requested language.
        Returns the key itself if not found in any language.

    Examples:
        >>> get_message("success.game_added", "en", game_name="Cyberpunk 2077")
        'Game **Cyberpunk 2077** has been added to your wishlist!'

        >>> get_message("error.wishlist_full", "id", max_size=20)
        'Wishlist kamu sudah penuh (maksimal 20 game).'

        >>> get_message("nonexistent.key")
        'nonexistent.key'
    """
    # Get the messages dictionary for the requested language
    messages = LOCALES.get(lang, LOCALES[DEFAULT_LANGUAGE])

    # Try to get the message from the requested language
    message = messages.get(key)

    # Fall back to English if not found
    if message is None:
        message = LOCALES[DEFAULT_LANGUAGE].get(key)

    # Return the key itself if not found in any language
    if message is None:
        return key

    # Apply string interpolation if kwargs provided
    if kwargs:
        try:
            return message.format(**kwargs)
        except KeyError:
            # Return message without interpolation if placeholder is missing
            return message

    return message


def get_available_languages() -> list:
    """
    Get list of available language codes.

    Returns:
        List of supported language codes (e.g., ["en", "id"]).
    """
    return list(LOCALES.keys())


def has_message(key: str, lang: str = DEFAULT_LANGUAGE) -> bool:
    """
    Check if a message key exists in the specified language.

    Args:
        key: The message key to check.
        lang: Language code to check.

    Returns:
        True if the key exists in the specified language, False otherwise.
    """
    messages = LOCALES.get(lang, {})
    return key in messages


__all__ = [
    "get_message",
    "get_available_languages",
    "has_message",
    "LOCALES",
    "DEFAULT_LANGUAGE",
]
