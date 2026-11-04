"""Deal pipeline: query every selected store, then filter, enrich and sort.

This module only orchestrates. Parsing lives in ``src.api.*_client``, predicates in
``src.services.deal_filters`` and caching in ``src.utils.excel_cache``.
"""

import asyncio
import re

from src.api.epic_client import EpicClient
from src.api.gog_client import GogClient
from src.api.steam_client import SteamClient
from src.constants.api_endpoints import DEFAULT_THUMBNAIL_URL
from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis
from src.services.deal_filters import apply_genre_filter, get_discount_percentage
from src.utils.excel_cache import excel_cache
from src.utils.logger import logger


def sanitize_cache_key(key):
    """Sanitize cache key to be safe for Excel sheet names"""
    # Replace invalid characters with underscores
    key = re.sub(r"[:\\/*?\[\]]", "_", key)
    # Ensure key is not too long for Excel sheet name (max 31 chars)
    if len(key) > 30:
        key = key[:30]
    return key


async def fetch_deals(
    region="us",
    store_filter=None,
    genre_filter=None,
    steam_endpoint=None,
    limit=20,
    channel=None,
    cache_key=None,
    search_term=None,
    discount_filter=None,
):
    """
    Fetch game deals from multiple stores with caching support

    Args:
        region: Region code for pricing (default: "us")
        store_filter: Filter by store name (steam, epic, gog)
        genre_filter: Filter by genre
        steam_endpoint: Specific Steam endpoint to use
        limit: Maximum number of deals to return
        channel: Discord channel for progress updates
        cache_key: Key for caching results
        search_term: Search term to filter deals
        discount_filter: Minimum discount percentage

    Returns:
        List of deal dictionaries
    """
    try:
        # Sanitize cache key if provided
        if cache_key:
            original_key = cache_key
            cache_key = sanitize_cache_key(cache_key)
            if original_key != cache_key:
                logger.info(f"Cache key sanitized from '{original_key}' to '{cache_key}'")

            # Check cache first
            # pandas IO is blocking: keep it off the event loop
            cached_data = await asyncio.to_thread(excel_cache.get_data, cache_key)
            if cached_data:
                logger.info(f"✅ Retrieved {len(cached_data)} deals from cache with key '{cache_key}'")
                return cached_data

        # Initialize deals list
        all_deals = []

        # Fetch from each store based on filters
        logger.info(
            f"🔍 Fetching deals for region: {region}, store_filter: {store_filter}, genre_filter: {genre_filter}, limit: {limit}"
        )

        if not store_filter or store_filter.lower() == "steam":
            logger.info("🔍 Fetching deals from Steam...")
            steam_deals = await SteamClient().fetch_deals(region=region, limit=limit, endpoint=steam_endpoint)
            logger.info(f"✅ Fetched {len(steam_deals)} deals from Steam")
            all_deals.extend(steam_deals)

        if not store_filter or store_filter.lower() == "epic":
            logger.info("🔍 Fetching deals from Epic Games...")
            epic_deals = await EpicClient().fetch_deals(region=region, limit=limit)
            logger.info(f"✅ Fetched {len(epic_deals)} deals from Epic Games")
            all_deals.extend(epic_deals)

        if not store_filter or store_filter.lower() == "gog":
            logger.info("🔍 Fetching deals from GOG...")
            gog_deals = await GogClient().fetch_deals(region=region, limit=limit)
            logger.info(f"✅ Fetched {len(gog_deals)} deals from GOG")
            all_deals.extend(gog_deals)

        logger.info(f"✅ Total deals fetched from all stores: {len(all_deals)}")

        # Apply genre filter if specified
        if genre_filter:
            all_deals = apply_genre_filter(all_deals, genre_filter)

        # Apply search term filter if specified
        if search_term:
            search_term_lower = search_term.lower()
            filtered_deals = [deal for deal in all_deals if search_term_lower in deal.get("title", "").lower()]
            logger.info(
                f"🔍 Applied search term filter '{search_term}': {len(filtered_deals)}/{len(all_deals)} deals match"
            )
            all_deals = filtered_deals

        # Apply discount filter if specified
        if discount_filter:
            filtered_deals = [deal for deal in all_deals if deal.get("discount_percent", 0) >= discount_filter]
            logger.info(
                f"🔍 Applied discount filter {discount_filter}%: {len(filtered_deals)}/{len(all_deals)} deals match"
            )
            all_deals = filtered_deals

        # Ensure all deals have required fields
        for deal in all_deals:
            # Ensure thumbnail exists
            if not deal.get("thumbnail"):
                deal["thumbnail"] = DEFAULT_THUMBNAIL_URL

            # Add store icon using constants
            deal["store_icon"] = Emojis.get_store_emoji(deal.get("store", ""))

            # Add color based on store using constants
            deal["store_color"] = EmbedColors.get_store_color_list(deal.get("store", ""))

            # Keep the discount reported by the store API; the price string is
            # only a fallback for stores that embed it in the display text.
            if not deal.get("discount_percent"):
                deal["discount_percent"] = get_discount_percentage(deal.get("price", ""))

            # Add duration if available
            if not deal.get("duration"):
                deal["duration"] = "Tidak ada info"

        # Sort deals by discount percentage
        all_deals.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)

        # Count deals by store for logging
        store_counts: dict[str, int] = {}
        for deal in all_deals:
            store = deal.get("store", "Unknown")
            store_counts[store] = store_counts.get(store, 0) + 1

        logger.info(f"📊 Deals by store: {store_counts}")

        # Limit results
        if limit and len(all_deals) > limit:
            logger.info(f"⚙️ Limiting results from {len(all_deals)} to {limit}")
            all_deals = all_deals[:limit]

        # Cache the results
        if cache_key and all_deals:
            await asyncio.to_thread(excel_cache.save_data, cache_key, all_deals)
            logger.info(f"💾 Cached {len(all_deals)} deals with key '{cache_key}'")

        return all_deals

    except Exception as e:
        logger.error(f"❌ Error fetching deals: {e}")
        return []
