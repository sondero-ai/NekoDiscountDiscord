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

from typing import Any

# Import locale modules
from src.locales import en
from src.locales import id as id_locale

# Available locales mapping
LOCALES: dict[str, dict[str, str]] = {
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


def get_count_message(key: str, lang: str = DEFAULT_LANGUAGE, count: int = 0, **kwargs: Any) -> str:
    """
    Pick the singular variant of a count message when the language defines one.

    Only English needs the ``<key>_one`` form: Indonesian says "1 game gratis" with the
    plural key, so falling back to the base key keeps that language intact instead of
    leaking an English singular through the missing-key fallback.

    Args:
        key: Base message key, e.g. ``field.free_games_count``.
        lang: Language code ("en" or "id").
        count: The number being rendered.
        **kwargs: Values to interpolate (``count`` is supplied automatically).

    Returns:
        The localized message for that count.
    """
    singular = f"{key}_one"
    if count == 1 and has_message(singular, lang):
        key = singular
    return get_message(key, lang, count=count, **kwargs)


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
