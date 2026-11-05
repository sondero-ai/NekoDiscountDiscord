"""Embed construction for notifications.

Split out of ``notification_service`` so the service owns channels, state and sending,
while the message layout — which is what gets tweaked most often — lives here.

The row layout lives in :func:`deal_row` so ``/cek`` and the daily push render a deal the
same way: a linked bold title, one line for price/percentage/store, and one line for the
quality signal, genres and duration. Anything a store does not report is dropped instead of
printed as ``Tidak ada info``.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Sequence
from typing import Any

import discord

from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis
from src.locales import get_message
from src.models.deal import Deal
from src.services.deal_filters import is_free_deal

#: Values the stores use for "nothing to show"; the row builder drops those lines instead of
#: printing them. Kept in both languages because the callers pass localized placeholders.
_PLACEHOLDER_VALUES = frozenset({"", "-", "unknown", "tidak diketahui", "tidak ada info", "no info", "n/a", "none"})

#: A discount prefix some stores embed in the price string: ``Diskon 90% - $1.99``,
#: ``90% off - $1.99``. The percentage has its own field, and Steam rows that repeat it look
#: different from GOG rows that report the bare final price.
_DISCOUNT_PREFIX_RE = re.compile(
    r"^(?:(?:diskon|discount|rabatt)\s*\d{1,3}\s*%\s*(?:off)?|\d{1,3}\s*%\s*off)\s*[-–—:]\s*",
    re.IGNORECASE,
)

#: Letter currencies (``Rp``, ``IDR``) take a space before the amount; symbols (``$``, ``€``)
#: do not. Steam quotes ``Rp164.500`` where GOG quotes ``Rp 21.000`` for the same kind of amount.
_LETTER_CURRENCY_RE = re.compile(r"^(Rp|IDR|SGD|MYR|PHP|THB|VND)\s*(?=\d)", re.IGNORECASE)

#: Store emoji per store name, for the one-line row layout.
_STORE_EMOJI: dict[str, str] = {"Steam": Emojis.STEAM, "Epic Games": Emojis.EPIC, "GOG": Emojis.GOG}


def is_placeholder(value: Any) -> bool:
    """True for the "nothing here" strings the pipeline fills in (``Tidak ada info``)."""
    return str(value or "").strip().lower() in _PLACEHOLDER_VALUES


def clean_price_text(price: Any) -> str:
    """Normalize a price string: drop an embedded discount prefix, even out the currency spacing.

    ``Diskon 90% - Rp164.500`` becomes ``Rp 164.500``, matching the GOG spelling of the same
    amount, and ``$1.99`` / ``€9.99`` keep their symbol form (symbols take no space). The
    percentage is rendered once, by :func:`format_price_line`.
    """
    text = str(price or "").strip()
    text = _DISCOUNT_PREFIX_RE.sub("", text).strip() or text
    return _LETTER_CURRENCY_RE.sub(r"\1 ", text)


def store_emoji(store: Any) -> str:
    """Emoji for a store name, falling back to the generic store one."""
    return _STORE_EMOJI.get(str(store or ""), Emojis.STORE)


def format_price_line(deal: dict[str, Any] | Deal, lang: str) -> str:
    """``🎁 **Gratis**`` for a giveaway, else ``💰 **$1.99** · 🔥 **-90%**``.

    One shape for every store and region: the raw final price plus the discount percentage as
    a separate token, so two rows from different stores can be compared at a glance.
    """
    price = clean_price_text(_deal_value(deal, "price"))

    if is_free_deal({"is_free": _deal_value(deal, "is_free"), "price": price}):
        return f"{Emojis.FREE} **{get_message('field.free', lang)}**"

    line = f"{Emojis.PRICE} **{price}**"
    percent = int(_deal_value(deal, "discount_percent") or 0)
    if percent > 0:
        line += f" · 🔥 **-{percent}%**"
    return line


def compact_review_count(count: int) -> str:
    """Render a review count the way Steam does: ``950``, ``2.5k``, ``123k``, ``1.2M``."""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M".replace(".0M", "M")
    if count >= 100_000:
        return f"{round(count / 1000)}k"
    if count >= 1_000:
        return f"{count / 1000:.1f}k".replace(".0k", "k")
    return str(count)


def format_quality_line(deal: dict[str, Any] | Deal, lang: str) -> str:
    """``⭐ **A** · 60.4k ulasan``, or ``""`` when the store reports no review data.

    Steam and GOG both publish review counts (on their own scales), so the line shows for
    either; Epic rows and live giveaways carry neither and render nothing.
    """
    tier = _deal_value(deal, "tier")
    if not tier:
        return ""

    line = f"⭐ **{tier}**"
    review_count = int(_deal_value(deal, "review_count") or 0)
    if review_count:
        line += f" · {compact_review_count(review_count)} {get_message('field.reviews', lang)}"
    return line


#: Month abbreviations per language. Not strftime: the process locale is C, so a month name
#: would always come out English.
_MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "id": ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
}


def format_date(value: Any, lang: str) -> str:
    """Render an ISO date the way the language writes it (``18 Nov 2026`` / ``Nov 18, 2026``)."""
    text = str(value or "")
    try:
        moment = datetime.date.fromisoformat(text[:10])
    except ValueError:
        return text
    months = _MONTHS.get(lang, _MONTHS["en"])
    month = months[moment.month - 1]
    if lang == "id":
        return f"{moment.day} {month} {moment.year}"
    return f"{month} {moment.day}, {moment.year}"


def format_duration(deal: dict[str, Any] | Deal, lang: str) -> str:
    """Localized duration for a row: a promo end date when the store reports one, else its text.

    Clients hand over ``free_until`` / ``promo_until`` as ISO dates precisely so the sentence is
    built here, in the reader's language, instead of in the store's.
    """
    if _deal_value(deal, "is_free") and _deal_value(deal, "free_until"):
        return get_message("field.free_until", lang, date=format_date(_deal_value(deal, "free_until"), lang))
    if _deal_value(deal, "promo_until"):
        return get_message("field.promo_until", lang, date=format_date(_deal_value(deal, "promo_until"), lang))
    text = str(_deal_value(deal, "duration", "") or "")
    return "" if is_placeholder(text) else text


def deal_row(
    deal: dict[str, Any] | Deal,
    lang: str,
    *,
    show_genres: bool = True,
    show_duration: bool = True,
) -> tuple[str, str]:
    """``(field_name, field_value)`` for one deal, in the layout ``/cek`` and the push share.

    Name: the bold title, linked to the store page when the deal carries ``store_link``. Value:
    line 1 price / percentage / store (plus an all-time-low badge), line 2 the quality signal,
    genres and duration. A line only carries what the store actually reported, so a GOG row
    with no duration is one line shorter instead of printing ``Tidak ada info``.
    """
    title = str(_deal_value(deal, "title", "") or "")
    store = str(_deal_value(deal, "store", "") or "")

    name = f"**{title}**"
    link = str(_deal_value(deal, "store_link", "") or "")
    if link.startswith(("http://", "https://")):
        name = f"[{name}]({link})"

    first = f"{format_price_line(deal, lang)} · {store_emoji(store)} {store}".strip(" ·")
    if _deal_value(deal, "is_all_time_low"):
        first += f" · 📉 {get_message('misc.all_time_low_badge', lang)}"

    details: list[str] = []
    quality = format_quality_line(deal, lang)
    if quality:
        details.append(quality)
    if show_genres and not is_placeholder(_deal_value(deal, "genres", "")):
        details.append(f"🏷️ {_deal_value(deal, 'genres')}")
    duration = format_duration(deal, lang)
    if show_duration and duration:
        details.append(f"{Emojis.DURATION} {duration}")

    value = f"> {first}"
    if details:
        value += "\n> " + " · ".join(details)
    return name, value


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
        duration = format_duration(game, lang) or get_message("misc.limited_time", lang)

        _, value = deal_row(game, lang, show_genres=False, show_duration=False)
        value += f"\n> {Emojis.DURATION} {duration}"

        embed.add_field(name=f"{store_emoji(normalized['store'])} **{normalized['title']}**", value=value, inline=False)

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

    _, value = deal_row(deal, lang, show_duration=False)
    embed.add_field(name=f"{store_emoji(normalized['store'])} **{normalized['title']}**", value=value, inline=False)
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

    _, value = deal_row(deal, lang)
    if previous_lowest is not None:
        value += f"\n> 📉 **{get_message('field.previous_lowest', lang)}**: ${previous_lowest}"

    embed.add_field(name=f"{store_emoji(normalized['store'])} **{normalized['title']}**", value=value, inline=False)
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
