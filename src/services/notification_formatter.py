"""Embed construction for notifications.

Split out of ``notification_service`` so the service owns channels, state and sending,
while the message layout — which is what gets tweaked most often — lives here.
"""

from __future__ import annotations

import datetime
from collections.abc import Sequence
from typing import Any

import discord

from src.constants.colors import EmbedColors
from src.locales import get_message
from src.models.deal import Deal


def _field(key: str, lang: str, value: Any, emoji: str) -> str:
    return f"> {emoji} **{get_message(f'field.{key}', lang)}**: {value}\n"


def compact_review_count(count: int) -> str:
    """Render a review count the way Steam does: ``950``, ``2.5k``, ``123k``, ``1.2M``."""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M".replace(".0M", "M")
    if count >= 100_000:
        return f"{round(count / 1000)}k"
    if count >= 1_000:
        return f"{count / 1000:.1f}k".replace(".0k", "k")
    return str(count)


def format_tier_line(deal: dict[str, Any] | Deal, lang: str) -> str:
    """`⭐ **Tier**: A · 123k reviews`, or ``""`` when the store reports no review data.

    Only Steam rows carry ``tier``/``review_count``; GOG, Epic and giveaway rows get
    an empty string so their output stays byte-identical to before the tier gate.
    """
    tier = _deal_value(deal, "tier")
    if not tier:
        return ""

    line = f"> ⭐ **{get_message('field.tier', lang)}**: {tier}"
    review_count = int(_deal_value(deal, "review_count") or 0)
    if review_count:
        line += f" · {compact_review_count(review_count)} {get_message('field.reviews', lang)}"
    return line


def _deal_value(deal: dict[str, Any] | Deal, key: str, default: Any = None) -> Any:
    """Read a field from either a deal dict or a ``Deal`` (which lacks the Steam-only ones)."""
    if isinstance(deal, Deal):
        return getattr(deal, key, default)
    return deal.get(key, default)


def normalize_deal(deal: dict[str, Any] | Deal, lang: str) -> dict[str, Any]:
    """Read a deal into plain values, accepting both dicts and ``Deal`` objects."""
    if isinstance(deal, Deal):
        return {
            "title": deal.title,
            "store": deal.store,
            "price": deal.price,
            "thumbnail": deal.thumbnail,
            "genres": deal.genres,
            "duration": deal.duration,
            "is_free": deal.is_free,
        }
    return {
        "title": deal.get("title", get_message("misc.unknown", lang)),
        "store": deal.get("store", get_message("misc.unknown", lang)),
        "price": deal.get("price", get_message("misc.unknown", lang)),
        "thumbnail": deal.get("thumbnail", ""),
        "genres": deal.get("genres", get_message("misc.unknown", lang)),
        "duration": deal.get("duration", ""),
        "is_free": deal.get("is_free", False),
    }


def free_games_embed(free_games: Sequence[dict[str, Any] | Deal], lang: str) -> discord.Embed:
    """Embed listing the currently free games (at most ten fields)."""
    from src.constants.emojis import Emojis

    embed = discord.Embed(
        title=f"{Emojis.FREE} {get_message('embed.free_games_title', lang)}",
        description=get_message("embed.free_games_desc", lang, count=len(free_games)),
        color=discord.Color.from_rgb(*EmbedColors.SUCCESS),
        timestamp=datetime.datetime.now(),
    )

    for game in free_games[:10]:
        normalized = normalize_deal(game, lang)
        duration = normalized["duration"] or get_message("misc.limited_time", lang)
        original_price = None if normalized["is_free"] else normalized["price"]

        value = _field("store", lang, normalized["store"], Emojis.STORE)
        value += _field("duration", lang, duration, Emojis.DURATION)
        if original_price:
            value += _field("original_price", lang, original_price, Emojis.PRICE)

        embed.add_field(name=f"__**{normalized['title']}**__", value=value, inline=False)

    embed.set_footer(text=get_message("footer.notification_free", lang))

    if free_games:
        thumbnail = normalize_deal(free_games[0], lang)["thumbnail"]
        if thumbnail:
            embed.set_thumbnail(url=thumbnail)

    return embed


def wishlist_discount_embed(deal: dict[str, Any] | Deal, lang: str) -> discord.Embed:
    """Embed for a discount on a wishlisted game."""
    from src.constants.emojis import Emojis

    normalized = normalize_deal(deal, lang)

    embed = discord.Embed(
        title=f"{Emojis.PRICE} {get_message('embed.wishlist_discount_title', lang)}",
        description=get_message("embed.wishlist_discount_desc", lang),
        color=discord.Color.from_rgb(*EmbedColors.SUCCESS),
        timestamp=datetime.datetime.now(),
    )

    value = _field("price", lang, normalized["price"], Emojis.PRICE)
    value += _field("store", lang, normalized["store"], Emojis.STORE)
    if normalized["genres"]:
        value += _field("genre", lang, normalized["genres"], "🏷️")

    embed.add_field(name=f"__**{normalized['title']}**__", value=value, inline=False)
    embed.set_footer(text=get_message("footer.notification_wishlist", lang))

    if normalized["thumbnail"]:
        embed.set_thumbnail(url=normalized["thumbnail"])

    return embed


def all_time_low_embed(
    deal: dict[str, Any] | Deal,
    price_history: list[dict[str, Any]],
    lang: str,
) -> discord.Embed:
    """Embed for a price that beats every recorded price so far."""
    from src.constants.emojis import Emojis

    normalized = normalize_deal(deal, lang)

    embed = discord.Embed(
        title=f"{Emojis.DISCOUNT} {get_message('embed.all_time_low_title', lang)}",
        description=get_message("embed.all_time_low_desc", lang),
        color=discord.Color.from_rgb(*EmbedColors.ERROR),  # red: this is urgent
        timestamp=datetime.datetime.now(),
    )

    previous_lowest = _previous_lowest(price_history)

    value = _field("store", lang, normalized["store"], Emojis.STORE)
    value += _field("current_price", lang, normalized["price"], Emojis.PRICE)
    if previous_lowest is not None:
        value += _field("previous_lowest", lang, f"${previous_lowest}", "📉")
    if normalized["duration"]:
        value += _field("duration", lang, normalized["duration"], Emojis.DURATION)
    if normalized["genres"]:
        value += _field("genre", lang, normalized["genres"], "🏷️")

    embed.add_field(name=f"__**{normalized['title']}**__", value=value, inline=False)
    embed.set_footer(text=get_message("footer.notification_all_time_low", lang))

    if normalized["thumbnail"]:
        embed.set_thumbnail(url=normalized["thumbnail"])

    return embed


def _previous_lowest(price_history: list[dict[str, Any]]) -> float | None:
    lowest = None
    for price_point in price_history:
        price = price_point.get("price", float("inf"))
        if lowest is None or price < lowest:
            lowest = price
    return lowest
