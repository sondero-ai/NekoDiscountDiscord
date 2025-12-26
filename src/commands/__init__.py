"""
Commands module for Neko Discount Discord Bot.

This module contains all Discord slash commands organized by functionality.
Commands are registered with the bot via their respective setup functions.
"""

# Note: Commands are loaded dynamically by the bot via cog loading
# This module exports command module names for reference

COMMAND_MODULES = [
    "about",
    "admin_commands",
    "deal_commands",
    "discount_commands",
    "feedback_commands",
    "free_games",
    "generic_commands",
    "genre_commands",
    "help_command",
    "info_commands",
    "notification_commands",
    "settings_commands",
    "status_command",
    "store_commands",
    "wishlist_commands",
]

__all__ = [
    "COMMAND_MODULES",
]
