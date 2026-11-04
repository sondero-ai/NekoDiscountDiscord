"""Sending side of the notification service.

The service decides *what* to send; these functions own the per-channel send and its
error handling, so a Forbidden on one channel is logged where it happens.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import discord

from src.constants.defaults import DEFAULTS
from src.models.deal import Deal
from src.services.notification_formatter import (
    all_time_low_embed,
    free_games_embed,
    normalize_deal,
    wishlist_discount_embed,
)
from src.utils.config_manager import config_manager
from src.utils.logger import logger


async def send_free_games(
    bot: discord.Client, subscriptions: dict, user_id: str, free_games: Sequence[dict[str, Any] | Deal]
) -> None:
    """
    Send notification about new free games

    Args:
        user_id: User ID as string
        free_games: List of free game data (dict or Deal objects)
    """
    try:
        channel_id = subscriptions.get(user_id, {}).get("channel_id")
        if not channel_id:
            return

        channel = bot.get_channel(channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            logger.warning(f"⚠️ Could not find a messageable channel {channel_id} for notifications")
            return

        # Get user's language preference
        lang = config_manager.get_user_preference(user_id, "language", DEFAULTS.LANGUAGE)

        embed = free_games_embed(free_games, lang)

        # Send embed
        try:
            await channel.send(f"<@{user_id}>", embed=embed)
            logger.info(f"✅ Sent free games notification to user {user_id}")
        except Exception as e:
            logger.error(f"❌ Failed to send free games notification to user {user_id}: {e}")

    except Exception as e:
        logger.error(f"❌ Error sending free games notification: {e}")


async def send_wishlist_discount(
    bot: discord.Client, subscriptions: dict, user_id: str, deal: dict[str, Any] | Deal
) -> bool:
    """
    Send notification about discount on wishlist item

    Args:
        user_id: User ID as string
        deal: Game deal data (dict or Deal object)

    Returns:
        bool: True if notification was sent successfully
    """
    try:
        # Get user data
        if user_id not in subscriptions:
            logger.warning(f"⚠️ Cannot send wishlist notification: User {user_id} not found in subscribed users")
            return False

        user_data = subscriptions[user_id]
        channel_id = user_data.get("channel_id")

        if not channel_id:
            logger.warning(f"⚠️ Cannot send wishlist notification: No channel ID for user {user_id}")
            return False

        # Get channel
        channel = bot.get_channel(int(channel_id))
        if not isinstance(channel, discord.abc.Messageable):
            logger.warning(f"⚠️ Cannot send wishlist notification: Channel {channel_id} not found")
            return False

        # Get user's language preference
        lang = config_manager.get_user_preference(user_id, "language", DEFAULTS.LANGUAGE)

        game_title = normalize_deal(deal, lang)["title"]
        embed = wishlist_discount_embed(deal, lang)

        # Send embed
        try:
            await channel.send(f"<@{user_id}>", embed=embed)
            logger.info(f"✅ Sent wishlist discount notification to user {user_id} for {game_title}")
            return True
        except discord.Forbidden:
            logger.error(f"❌ Missing permissions to send wishlist notification to channel {channel_id}")
            return False
        except discord.HTTPException as http_error:
            logger.error(f"❌ Failed to send wishlist notification due to HTTP error: {http_error}")
            return False
        except Exception as e:
            logger.error(f"❌ Failed to send wishlist notification to user {user_id}: {e}")
            return False

    except Exception as e:
        logger.error(f"❌ Error preparing wishlist discount notification: {e}")
        import traceback

        logger.error(f"❌ Traceback: {traceback.format_exc()}")
        return False


async def send_all_time_low(
    bot: discord.Client,
    subscriptions: dict,
    user_id: str,
    deal: dict[str, Any] | Deal,
    price_history: list[dict[str, Any]],
):
    """
    Send notification about all-time low price

    Args:
        user_id: User ID as string
        deal: Game deal data (dict or Deal object)
        price_history: Price history data
    """
    try:
        channel_id = subscriptions.get(user_id, {}).get("channel_id")
        if not channel_id:
            return

        channel = bot.get_channel(channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            logger.warning(f"⚠️ Could not find a messageable channel {channel_id} for notifications")
            return

        # Get user's language preference
        lang = config_manager.get_user_preference(user_id, "language", DEFAULTS.LANGUAGE)

        game_title = normalize_deal(deal, lang)["title"]
        embed = all_time_low_embed(deal, price_history, lang)

        # Send embed
        try:
            await channel.send(f"<@{user_id}>", embed=embed)
            logger.info(f"✅ Sent all-time low notification to user {user_id} for {game_title}")
        except Exception as e:
            logger.error(f"❌ Failed to send all-time low notification to user {user_id}: {e}")

    except Exception as e:
        logger.error(f"❌ Error sending all-time low notification: {e}")
