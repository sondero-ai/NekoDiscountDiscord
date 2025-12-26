"""
API client module for external services.

This module provides API client wrappers for Steam, Epic Games, and GOG stores.
All clients extend the BaseAPIClient which provides common functionality like
retry logic, error handling, and timeout management.

Usage:
    from src.api import SteamClient, EpicClient, GogClient

    # Create client instances
    steam = SteamClient()
    epic = EpicClient()
    gog = GogClient()

    # Fetch deals
    steam_deals = await steam.fetch_deals(region="us", limit=20)
    epic_deals = await epic.fetch_deals(region="us", limit=20)
    gog_deals = await gog.fetch_deals(region="us", limit=20)
"""

from src.api.base_client import BaseAPIClient
from src.api.steam_client import SteamClient
from src.api.epic_client import EpicClient
from src.api.gog_client import GogClient

__all__ = [
    "BaseAPIClient",
    "SteamClient",
    "EpicClient",
    "GogClient",
]
