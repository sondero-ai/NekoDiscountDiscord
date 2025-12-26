from typing import List, Dict, Any
from src.utils.logger import logger
from src.services.fetch_deals import fetch_deals

async def fetch_free_games(region: str = "us", limit: int = 20) -> List[Dict[str, Any]]:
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

        # Filter for free games only
        free_games = []
        for deal in deals:
            price = str(deal.get("price", "")).lower()

            # Check if the game is free
            if any(["free" in price,
                   "gratis" in price,
                   "100% off" in price,
                   price == "0"]):
                free_games.append(deal)

        # Sort by store name and limit results
        free_games.sort(key=lambda x: x.get("store", ""))

        logger.info(f"✅ Found {len(free_games)} free games for region {region}")

        return free_games[:limit]

    except Exception as e:
        logger.error(f"❌ Error fetching free games: {e}")
        return []

async def fetch_store_free_games(store: str, region: str = "us", limit: int = 10) -> List[Dict[str, Any]]:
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

        # Filter for free games only
        free_games = []
        for deal in deals:
            price = str(deal.get("price", "")).lower()

            # Check if the game is free
            if any(["free" in price,
                   "gratis" in price,
                   "100% off" in price,
                   price == "0"]):
                free_games.append(deal)

        logger.info(f"✅ Found {len(free_games)} free games from {store} for region {region}")

        return free_games[:limit]

    except Exception as e:
        logger.error(f"❌ Error fetching free games from {store}: {e}")
        return []
