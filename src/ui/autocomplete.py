"""Autocomplete choices for game title inputs."""

import asyncio

import discord
from discord import app_commands

from src.services.deal_pipeline import fetch_deals
from src.services.wishlist import wishlist_manager
from src.utils.logger import logger

# Common game titles for autocomplete
_GAME_CACHE: set[str] = set()


async def get_game_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Provide autocomplete for game titles"""
    # Get user's wishlist first
    user_id = str(interaction.user.id)
    wishlist = wishlist_manager.get_wishlist(user_id)
    user_games = [game["title"] for game in wishlist]

    # Combine with popular games cache
    global _GAME_CACHE
    if len(_GAME_CACHE) < 10:
        # Initial popular games if cache is empty
        _GAME_CACHE.update(
            [
                "Grand Theft Auto V",
                "The Witcher 3",
                "Red Dead Redemption 2",
                "Cyberpunk 2077",
                "Elden Ring",
                "Baldur's Gate 3",
                "Counter-Strike 2",
                "Minecraft",
                "Fortnite",
                "Call of Duty",
                "FIFA 23",
                "Assassin's Creed",
                "Destiny 2",
            ]
        )
        # Populate in background
        asyncio.create_task(populate_game_cache(interaction.client))

    # Filter by current input
    all_games = list(_GAME_CACHE) + user_games
    filtered_games = [game for game in all_games if current.lower() in game.lower()] if current else all_games[:25]

    # Convert to choices format
    choices = [
        app_commands.Choice(name=game, value=game)
        for game in sorted(set(filtered_games))[:25]  # Remove duplicates and limit to 25
    ]

    return choices


async def populate_game_cache(bot):
    """Populate game cache with popular games from the API"""
    try:
        # Fetch games from multiple regions to get a diverse set
        regions = ["us", "gb", "de"]
        all_games = set()

        for region in regions:
            deals = await fetch_deals(region=region, limit=30)
            game_titles = [deal["title"] for deal in deals if "title" in deal]
            all_games.update(game_titles)

        # Update global cache
        global _GAME_CACHE
        _GAME_CACHE.update(all_games)
        logger.info(f"✅ Game cache updated with {len(_GAME_CACHE)} titles")
    except Exception as e:
        logger.error(f"❌ Error populating game cache: {e}")


async def language_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Provide autocomplete suggestions for languages"""
    languages = {"en": "English 🇺🇸", "id": "Indonesian 🇮🇩"}

    if current:
        # Filter based on current input
        filtered_langs = {
            code: name
            for code, name in languages.items()
            if current.lower() in code.lower() or current.lower() in name.lower()
        }
    else:
        filtered_langs = languages

    # Convert to choices format
    choices = [app_commands.Choice(name=name, value=code) for code, name in filtered_langs.items()]

    return choices[:25]  # Discord limits to 25 choices
