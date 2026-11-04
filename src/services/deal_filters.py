"""Predicates and filters applied to deals after the stores have been queried."""

import re
from typing import Any

from src.utils.logger import logger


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
    return (
        price.startswith("free")
        or price.startswith("gratis")
        or price in {"0", "$0", "0.00"}
        or "100% off" in price
        or "diskon 100%" in price
    )
