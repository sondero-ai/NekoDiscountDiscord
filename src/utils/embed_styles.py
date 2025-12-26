"""
Discord embed styling utilities.

This module provides standardized embed creation functions with consistent styling.
All colors and emojis are imported from the constants module.
"""
import discord

# Import colors and emojis from constants module
from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis, DIVIDER

# Create Discord Color objects from constants
DISCORD_BLURPLE = discord.Color.from_rgb(*EmbedColors.BLURPLE)
DISCORD_GREEN = discord.Color.from_rgb(*EmbedColors.SUCCESS)
DISCORD_RED = discord.Color.from_rgb(*EmbedColors.ERROR)
DISCORD_YELLOW = discord.Color.from_rgb(*EmbedColors.WARNING)

# Re-export EMOJIS dict for backward compatibility
EMOJIS = Emojis.as_dict()

# Standard footer
BOT_ICON_URL = "https://i.imgur.com/your-bot-icon.png"  # Replace with actual icon


def create_embed(title, description, color=None, footer_text=None):
    """
    Create a standardized embed with consistent styling

    Args:
        title (str): The embed title
        description (str): The embed description
        color (discord.Color): The embed color (default: Blurple)
        footer_text (str, optional): Custom footer text

    Returns:
        discord.Embed: A styled embed
    """
    if color is None:
        color = DISCORD_BLURPLE

    embed = discord.Embed(
        title=title,
        description=f"{description}\n\n{DIVIDER}",
        color=color
    )

    if footer_text:
        embed.set_footer(text=footer_text, icon_url=BOT_ICON_URL)

    return embed


def success_embed(title, description, footer_text=None):
    """Create a success-styled embed"""
    return create_embed(
        f"{Emojis.SUCCESS} {title}",
        description,
        DISCORD_GREEN,
        footer_text
    )


def error_embed(title, description, footer_text=None):
    """Create an error-styled embed"""
    return create_embed(
        f"{Emojis.ERROR} {title}",
        description,
        DISCORD_RED,
        footer_text
    )


def warning_embed(title, description, footer_text=None):
    """Create a warning-styled embed"""
    return create_embed(
        f"{Emojis.WARNING} {title}",
        description,
        DISCORD_YELLOW,
        footer_text
    )


def info_embed(title, description, footer_text=None):
    """Create an info-styled embed"""
    info_color = discord.Color.from_rgb(*EmbedColors.INFO)
    return create_embed(
        f"{Emojis.INFO} {title}",
        description,
        info_color,
        footer_text
    )


def store_embed(title, description, store_name, footer_text=None):
    """
    Create a store-specific styled embed

    Args:
        title (str): The embed title
        description (str): The embed description
        store_name (str): The store name (steam, epic, gog)
        footer_text (str, optional): Custom footer text

    Returns:
        discord.Embed: A styled embed with store-specific color and emoji
    """
    store_color = EmbedColors.get_store_color(store_name)
    store_emoji = Emojis.get_store_emoji(store_name)
    color = discord.Color.from_rgb(*store_color)

    return create_embed(
        f"{store_emoji} {title}",
        description,
        color,
        footer_text
    )


def add_fields_from_dict(embed, fields_dict, inline=False):
    """
    Add multiple fields to an embed from a dictionary

    Args:
        embed (discord.Embed): The embed to add fields to
        fields_dict (dict): Dictionary of field names and values
        inline (bool): Whether fields should be inline

    Returns:
        discord.Embed: The embed with added fields
    """
    for name, value in fields_dict.items():
        embed.add_field(name=name, value=value, inline=inline)

    return embed
