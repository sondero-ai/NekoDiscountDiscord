"""
Discord embed color constants.

This module contains all color definitions used for Discord embeds,
including brand colors, status colors, and store-specific colors.
Colors are stored as RGB tuples and can be converted to Discord's
integer color format using helper methods.

Classes:
    EmbedColors: Main class containing all color constants and helper methods

Example Usage:
    >>> from src.constants.colors import EmbedColors
    >>>
    >>> # Get store color as RGB tuple
    >>> color = EmbedColors.get_store_color("steam")  # (0, 170, 255)
    >>>
    >>> # Get store color as list (for compatibility)
    >>> color_list = EmbedColors.get_store_color_list("epic")  # [66, 70, 77]
    >>>
    >>> # Convert to Discord color integer
    >>> discord_color = EmbedColors.to_discord_color(EmbedColors.SUCCESS)
    >>>
    >>> # Get Discord color by name
    >>> discord_color = EmbedColors.get_discord_color("error")
"""
from typing import List, Tuple


class EmbedColors:
    """
    Discord embed color constants.

    This class provides centralized color definitions for all Discord embeds
    used by the bot. Colors are defined as RGB tuples for flexibility and
    can be converted to Discord's integer format using helper methods.

    Color Categories:
        - Brand colors: Discord's official colors (BLURPLE)
        - Status colors: SUCCESS, ERROR, WARNING, INFO
        - Store colors: STEAM, EPIC, GOG

    Attributes:
        BLURPLE: Discord's brand color (114, 137, 218)
        SUCCESS: Green color for success messages (87, 242, 135)
        ERROR: Red color for error messages (237, 66, 69)
        WARNING: Yellow color for warnings (254, 231, 92)
        INFO: Blue color for info messages (88, 101, 242)
        STEAM: Steam's brand color (0, 170, 255)
        EPIC: Epic Games' brand color (66, 70, 77)
        GOG: GOG's brand color (133, 20, 143)
    """

    # Discord brand colors (RGB tuples)
    BLURPLE: Tuple[int, int, int] = (114, 137, 218)
    """Discord's official brand color."""

    # Status colors
    SUCCESS: Tuple[int, int, int] = (87, 242, 135)
    """Green color for success messages and confirmations."""

    ERROR: Tuple[int, int, int] = (237, 66, 69)
    """Red color for error messages and failures."""

    WARNING: Tuple[int, int, int] = (254, 231, 92)
    """Yellow color for warning messages."""

    INFO: Tuple[int, int, int] = (88, 101, 242)
    """Blue color for informational messages."""

    # Store colors
    STEAM: Tuple[int, int, int] = (0, 170, 255)
    """Steam's brand blue color."""

    EPIC: Tuple[int, int, int] = (66, 70, 77)
    """Epic Games Store's dark gray color."""

    GOG: Tuple[int, int, int] = (133, 20, 143)
    """GOG's purple brand color."""

    # Store colors as lists (for compatibility with existing code)
    STEAM_LIST: List[int] = [0, 170, 255]
    """Steam color as list for backward compatibility."""

    EPIC_LIST: List[int] = [66, 70, 77]
    """Epic color as list for backward compatibility."""

    GOG_LIST: List[int] = [133, 20, 143]
    """GOG color as list for backward compatibility."""

    DEFAULT_LIST: List[int] = [114, 137, 218]
    """Default color (BLURPLE) as list for backward compatibility."""

    @classmethod
    def get_store_color(cls, store_name: str) -> Tuple[int, int, int]:
        """
        Get color tuple for a specific store.

        Args:
            store_name: The name of the store (case-insensitive).
                       Supported: "steam", "epic", "epic games", "gog"

        Returns:
            RGB tuple for the store color. Returns BLURPLE for unknown stores.
        """
        store_colors = {
            "steam": cls.STEAM,
            "epic": cls.EPIC,
            "epic games": cls.EPIC,
            "gog": cls.GOG,
        }
        return store_colors.get(store_name.lower(), cls.BLURPLE)

    @classmethod
    def get_store_color_list(cls, store_name: str) -> List[int]:
        """
        Get color as list for a specific store (for compatibility).

        This method is provided for backward compatibility with code
        that expects colors as lists instead of tuples.

        Args:
            store_name: The name of the store (case-insensitive)

        Returns:
            RGB list [R, G, B] for the store color
        """
        store_colors = {
            "steam": cls.STEAM_LIST,
            "epic": cls.EPIC_LIST,
            "epic games": cls.EPIC_LIST,
            "gog": cls.GOG_LIST,
        }
        return store_colors.get(store_name.lower(), cls.DEFAULT_LIST)

    @classmethod
    def to_discord_color(cls, rgb: Tuple[int, int, int]) -> int:
        """
        Convert RGB tuple to Discord color integer.

        Discord expects colors as integers in the format 0xRRGGBB.
        This method converts an RGB tuple to that format.

        Args:
            rgb: RGB tuple (r, g, b) with values 0-255

        Returns:
            Integer color value for Discord embeds
        """
        return (rgb[0] << 16) + (rgb[1] << 8) + rgb[2]

    @classmethod
    def get_discord_color(cls, color_name: str) -> int:
        """
        Get Discord color integer by name.

        Args:
            color_name: Name of the color (case-insensitive).
                       Supported: "blurple", "success", "error", "warning",
                                 "info", "steam", "epic", "gog"

        Returns:
            Integer color value for Discord embeds
        """
        color_map = {
            "blurple": cls.BLURPLE,
            "success": cls.SUCCESS,
            "error": cls.ERROR,
            "warning": cls.WARNING,
            "info": cls.INFO,
            "steam": cls.STEAM,
            "epic": cls.EPIC,
            "gog": cls.GOG,
        }
        rgb = color_map.get(color_name.lower(), cls.BLURPLE)
        return cls.to_discord_color(rgb)
