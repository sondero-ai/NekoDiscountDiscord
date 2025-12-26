"""
Emoji constants for Discord embeds.

This module contains all emoji definitions used throughout the bot,
including category emojis, status emojis, and store-specific emojis.
Emojis are centralized here to ensure consistency across all bot messages.

Classes:
    Emojis: Main class containing all emoji constants and helper methods

Constants:
    DIVIDER: Standard divider line for embeds
    EMOJIS: Legacy dictionary of all emojis for backward compatibility

Example Usage:
    >>> from src.constants.emojis import Emojis, DIVIDER
    >>>
    >>> # Get store emoji
    >>> emoji = Emojis.get_store_emoji("steam")  # "🎮"
    >>>
    >>> # Get status emoji
    >>> emoji = Emojis.get_status_emoji("success")  # "✅"
    >>>
    >>> # Use divider in embed
    >>> description = f"Game List{DIVIDER}Item 1"
"""


class Emojis:
    """
    Emoji constants for Discord embeds.

    This class provides centralized emoji definitions for all Discord messages
    used by the bot. Emojis are organized by category for easy reference.

    Emoji Categories:
        - Category emojis: DEALS, WISHLIST, SETTINGS, etc.
        - Status emojis: SUCCESS, ERROR, WARNING
        - Feature emojis: STATS, FREE, DISCOUNT, etc.
        - Store emojis: STEAM, EPIC, GOG

    Attributes:
        DEALS: Game deals category emoji (🎮)
        WISHLIST: Wishlist category emoji (📝)
        SETTINGS: Settings category emoji (⚙️)
        NOTIFICATIONS: Notifications category emoji (🔔)
        INFO: Information category emoji (📊)
        ADMIN: Admin category emoji (👑)
        GUIDE: Guide/help category emoji (📚)
        SUCCESS: Success status emoji (✅)
        ERROR: Error status emoji (❌)
        WARNING: Warning status emoji (⚠️)
        STATS: Statistics emoji (📈)
        START: Start/launch emoji (🚀)
        FREE: Free games emoji (🎁)
        STORE: Generic store emoji (🏪)
        DISCOUNT: Discount emoji (💸)
        FEEDBACK: Feedback emoji (📨)
        TIME: Time/clock emoji (⏰)
        PRICE: Price/money emoji (💰)
        DURATION: Duration emoji (⏱️)
        STEAM: Steam store emoji (🎮)
        EPIC: Epic Games store emoji (🌟)
        GOG: GOG store emoji (🎲)
    """

    # Category emojis
    DEALS: str = "🎮"
    """Emoji for game deals category."""

    WISHLIST: str = "📝"
    """Emoji for wishlist category."""

    SETTINGS: str = "⚙️"
    """Emoji for settings category."""

    NOTIFICATIONS: str = "🔔"
    """Emoji for notifications category."""

    INFO: str = "📊"
    """Emoji for information/stats category."""

    ADMIN: str = "👑"
    """Emoji for admin commands category."""

    GUIDE: str = "📚"
    """Emoji for help/guide category."""

    # Status emojis
    SUCCESS: str = "✅"
    """Emoji for success messages."""

    ERROR: str = "❌"
    """Emoji for error messages."""

    WARNING: str = "⚠️"
    """Emoji for warning messages."""

    # Feature emojis
    STATS: str = "📈"
    """Emoji for statistics displays."""

    START: str = "🚀"
    """Emoji for start/launch actions."""

    FREE: str = "🎁"
    """Emoji for free games."""

    STORE: str = "🏪"
    """Generic emoji for stores."""

    DISCOUNT: str = "💸"
    """Emoji for discounts."""

    FEEDBACK: str = "📨"
    """Emoji for feedback."""

    TIME: str = "⏰"
    """Emoji for time-related info."""

    PRICE: str = "💰"
    """Emoji for price-related info."""

    DURATION: str = "⏱️"
    """Emoji for duration info."""

    # Store emojis
    STEAM: str = "🎮"
    """Emoji for Steam store."""

    EPIC: str = "🌟"
    """Emoji for Epic Games store."""

    GOG: str = "🎲"
    """Emoji for GOG store."""

    @classmethod
    def get_store_emoji(cls, store_name: str) -> str:
        """
        Get emoji for a specific store.

        Args:
            store_name: The name of the store (case-insensitive).
                       Supported: "steam", "epic", "epic games", "gog"

        Returns:
            Emoji string for the store. Returns generic STORE emoji for unknown stores.
        """
        store_emojis = {
            "steam": cls.STEAM,
            "epic": cls.EPIC,
            "epic games": cls.EPIC,
            "gog": cls.GOG,
        }
        return store_emojis.get(store_name.lower(), cls.STORE)

    @classmethod
    def get_status_emoji(cls, status: str) -> str:
        """
        Get emoji for a status type.

        Args:
            status: The status type (case-insensitive).
                   Supported: "success", "error", "warning"

        Returns:
            Emoji string for the status. Returns INFO emoji for unknown statuses.
        """
        status_emojis = {
            "success": cls.SUCCESS,
            "error": cls.ERROR,
            "warning": cls.WARNING,
        }
        return status_emojis.get(status.lower(), cls.INFO)

    @classmethod
    def as_dict(cls) -> dict:
        """
        Get all emojis as a dictionary.

        This method is provided for backward compatibility with code
        that expects emojis as a dictionary.

        Returns:
            Dictionary mapping emoji names to emoji strings.
        """
        return {
            "DEALS": cls.DEALS,
            "WISHLIST": cls.WISHLIST,
            "SETTINGS": cls.SETTINGS,
            "NOTIFICATIONS": cls.NOTIFICATIONS,
            "INFO": cls.INFO,
            "ADMIN": cls.ADMIN,
            "GUIDE": cls.GUIDE,
            "SUCCESS": cls.SUCCESS,
            "ERROR": cls.ERROR,
            "WARNING": cls.WARNING,
            "STATS": cls.STATS,
            "START": cls.START,
            "FREE": cls.FREE,
            "STORE": cls.STORE,
            "DISCOUNT": cls.DISCOUNT,
            "FEEDBACK": cls.FEEDBACK,
            "TIME": cls.TIME,
            "PRICE": cls.PRICE,
            "DURATION": cls.DURATION,
            "STEAM": cls.STEAM,
            "EPIC": cls.EPIC,
            "GOG": cls.GOG,
        }


# Standard divider for embeds
DIVIDER: str = "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
"""Standard horizontal divider line for Discord embeds."""

# Legacy compatibility - EMOJIS dict
EMOJIS = Emojis.as_dict()
"""Legacy dictionary of all emojis for backward compatibility."""
