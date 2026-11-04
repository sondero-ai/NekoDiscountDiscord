from typing import Any

from src.services.deal_filters import is_free_deal
from src.services.deal_pipeline import fetch_deals
from src.utils.logger import logger


async def fetch_free_games(region: str = "us", limit: int = 20) -> list[dict[str, Any]]:
    """
    Fetch currently free games from all stores

    Args:
        region: Region code (default: "us")
        limit: Maximum number of results to return

    Returns:
        List of free game dictionaries
    """
    try:
        logger.info(f"🔍 Fetching free games for region: {region}")

        # Fetch deals with higher limit since we'll filter for free games
        deals = await fetch_deals(region=region, limit=50)

        # Keep only deals that are free right now ("Segera Gratis" is not free yet)
        free_games = [deal for deal in deals if is_free_deal(deal)]

        # Sort by store name and limit results
        free_games.sort(key=lambda x: x.get("store", ""))

        logger.info(f"✅ Found {len(free_games)} free games for region {region}")

        return free_games[:limit]

    except Exception as e:
        logger.error(f"❌ Error fetching free games: {e}")
        return []


async def fetch_store_free_games(store: str, region: str = "us", limit: int = 10) -> list[dict[str, Any]]:
    """
    Fetch free games from a specific store

    Args:
        store: Store name (steam, epic, gog)
        region: Region code (default: "us")
        limit: Maximum number of results to return

    Returns:
        List of free game dictionaries
    """
    try:
        logger.info(f"🔍 Fetching free games from {store} for region: {region}")

        # Fetch deals with higher limit since we'll filter for free games
        deals = await fetch_deals(region=region, store_filter=store, limit=30)

        # Keep only deals that are free right now ("Segera Gratis" is not free yet)
        free_games = [deal for deal in deals if is_free_deal(deal)]

        logger.info(f"✅ Found {len(free_games)} free games from {store} for region {region}")

        return free_games[:limit]

    except Exception as e:
        logger.error(f"❌ Error fetching free games from {store}: {e}")
        return []
