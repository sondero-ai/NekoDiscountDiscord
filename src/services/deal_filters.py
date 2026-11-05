"""Predicates and filters applied to deals after the stores have been queried."""

import re
from typing import Any

from src.models.tiers import TIERS
from src.utils.logger import logger

#: A price string that means "nothing to pay" in any of the currencies we quote.
_ZERO_PRICE_RE = re.compile(r"^(?:rp|idr|us\$|\$|sgd|€|£|¥)\s*0(?:[.,]0+)?$|^0(?:[.,]0+)?$")


def apply_genre_filter(all_deals, genre_filter):
    """Apply genre filter to deals list."""
    # Case-insensitive search
    genre_filter_lower = genre_filter.lower()

    # Pre-process all deals to ensure they have genre info
    for deal in all_deals:
        # If genres field is empty or Unknown, try to extract from title
        if not deal.get("genres") or deal.get("genres") == "Unknown":
            # Common genres to look for in titles
            common_genres = [
                "Action",
                "Adventure",
                "RPG",
                "Strategy",
                "Simulation",
                "Sports",
                "Racing",
                "Puzzle",
                "Platformer",
                "Shooter",
                "Horror",
                "Survival",
                "Open World",
                "Indie",
                "MMO",
                "Fighting",
                "Casual",
                "Stealth",
                "Battle Royale",
                "MOBA",
                "Roguelike",
                "Roguelite",
                "FPS",
                "TPS",
                "Retro",
                "2D",
                "3D",
                "VR",
                "Card",
                "Board",
                "Tactical",
                "Builder",
                "Management",
                "City Builder",
                "Tower Defense",
                "Turn-Based",
            ]

            # Check if title contains any common genre
            title = deal.get("title", "").lower()
            found_genres = []
            for genre in common_genres:
                if genre.lower() in title:
                    found_genres.append(genre)

            if found_genres:
                deal["genres"] = ", ".join(found_genres)
                logger.info(f"Genre extracted from title '{deal['title']}': {deal['genres']}")

    # First check exact matches in genre field
    filtered_deals = [
        deal for deal in all_deals if deal.get("genres") and genre_filter_lower in deal.get("genres", "").lower()
    ]

    # If not enough results, also check for partial matches in genre field
    if len(filtered_deals) < 5:
        # Split genre filter into words for more flexible matching
        genre_keywords = genre_filter_lower.split()

        # Check each keyword separately
        for keyword in genre_keywords:
            if len(keyword) >= 3:  # Only use keywords of sufficient length
                partial_matches = [
                    deal
                    for deal in all_deals
                    if deal.get("genres") and keyword in deal.get("genres", "").lower() and deal not in filtered_deals
                ]
                filtered_deals.extend(partial_matches)

                # If we have enough results, stop adding more
                if len(filtered_deals) >= 10:
                    break

    # If still not enough results, also check the title as a fallback
    if len(filtered_deals) < 5:
        title_matches = [
            deal
            for deal in all_deals
            if genre_filter_lower in deal.get("title", "").lower() and deal not in filtered_deals
        ]
        filtered_deals.extend(title_matches)

    # If no results at all, use a more relaxed approach with partial matching on title
    if not filtered_deals:
        # Split genre filter into words for more flexible matching
        genre_keywords = genre_filter_lower.split()

        # Check each keyword separately in title
        for keyword in genre_keywords:
            if len(keyword) >= 3:  # Only use keywords of sufficient length
                partial_matches = [
                    deal
                    for deal in all_deals
                    if keyword in deal.get("title", "").lower() and deal not in filtered_deals
                ]
                filtered_deals.extend(partial_matches)

    logger.info(f"🔍 Applied genre filter '{genre_filter}': {len(filtered_deals)}/{len(all_deals)} deals match")
    return filtered_deals


def get_discount_percentage(price_text):
    """Extract discount percentage from price text"""
    try:
        if not price_text or price_text == "":
            return 0

        if "free" in str(price_text).lower() or "gratis" in str(price_text).lower():
            return 100

        if "diskon" in str(price_text).lower():
            # Extract percentage from "Diskon XX% - $YY"
            match = re.search(r"diskon\s+(\d+)%", str(price_text).lower())
            if match:
                return int(match.group(1))

        # Try to extract any percentage in the string
        match = re.search(r"(\d+)%", str(price_text))
        if match:
            return int(match.group(1))

        return 0
    except Exception as e:
        logger.warning(f"⚠️ Error parsing discount percentage from '{price_text}': {e}")
        return 0


def is_free_deal(deal: dict[str, Any]) -> bool:
    """Return True for a deal that is free right now (100% off or zero price)."""
    if deal.get("is_free"):
        return True

    price = str(deal.get("price", "")).strip().lower()
    if not price or "segera" in price or "soon" in price:
        return False
    if price.startswith("free") or price.startswith("gratis") or "100% off" in price or "diskon 100%" in price:
        return True
    # A zero price in the store's own currency: "$0", "Rp 0", "Rp0", "IDR 0", "0.00".
    return bool(_ZERO_PRICE_RE.match(price))


#: Sort rank per tier. A store that reports no review data (GOG, Epic, the Steam featured
#: fallback) groups with B rather than sinking below the Steam long tail.
TIER_RANK: dict[str, int] = {"S": 0, "A": 1, "B": 2, "": 2, "C": 3}

#: Steam reviews a deal needs before it is worth pushing. Free giveaways are exempt: a
#: giveaway is worth announcing no matter how few reviews the app has.
MIN_REVIEWS = 500

#: Tiers that may reach the promo push.
PUSHABLE_TIERS = frozenset({"S", "A", "B"})


def apply_quality_filter(
    deals: list[dict[str, Any]],
    min_reviews: int = MIN_REVIEWS,
    allow_tiers: frozenset[str] = PUSHABLE_TIERS,
) -> list[dict[str, Any]]:
    """Drop Steam long-tail rows (few reviews, or a negative review label).

    Only rows that carry review data are judged: a store without it keeps its deals, and a
    live giveaway is never filtered out.
    """
    kept: list[dict[str, Any]] = []
    dropped = 0

    for deal in deals:
        tier = deal.get("tier")
        if deal.get("store") != "Steam" or tier is None or deal.get("is_free"):
            kept.append(deal)
            continue
        if tier in allow_tiers and int(deal.get("review_count") or 0) >= min_reviews:
            kept.append(deal)
            continue
        dropped += 1

    if dropped:
        logger.info(f"🔍 Quality filter dropped {dropped}/{len(deals)} Steam rows below {min_reviews} reviews")
    return kept


def _normalized_tier(value: Any) -> str:
    """Upper-case a tier name and drop surrounding space, so ``" s "`` is ``"S"``."""
    return str(value or "").strip().upper()


def is_tier_filter(value: Any) -> bool:
    """True when ``value`` names a tier the filter acts on (``S``, ``A``, ``B``)."""
    return _normalized_tier(value) in PUSHABLE_TIERS


def apply_tier_filter(deals: list[dict[str, Any]], tier: str | None) -> list[dict[str, Any]]:
    """Keep deals at or above ``tier`` (S best), leaving rows without review data alone.

    Same rule as :func:`apply_quality_filter`: a store that publishes no review count cannot be
    ranked, so its rows pass untouched rather than disappearing from the listing. ``tier`` other
    than ``S``/``A``/``B`` (including ``None`` and ``all``) filters nothing.
    """
    requested = _normalized_tier(tier)
    if requested not in PUSHABLE_TIERS:
        return deals

    ceiling = TIER_RANK[requested]
    keep: list[dict[str, Any]] = []
    for deal in deals:
        tier_value = str(deal.get("tier") or "").upper()
        rank = TIER_RANK.get(tier_value) if tier_value in TIERS else None
        if rank is None or rank <= ceiling:
            keep.append(deal)
    return keep


def sort_by_tier_then_discount(deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order deals by tier first (S best), then by discount: a 90%-off AAA beats a 94%-off unknown."""
    return sorted(
        deals,
        key=lambda deal: (
            TIER_RANK.get(str(deal.get("tier") or ""), 2),
            -int(deal.get("discount_percent") or 0),
        ),
    )
