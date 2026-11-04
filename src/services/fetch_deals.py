"""Compatibility surface for the deal fetching layer.

The implementation now lives in:

- ``src.services.deal_pipeline`` — orchestration (query stores, filter, sort, cache)
- ``src.services.deal_filters`` — predicates (free detection, genre/search/discount)
- ``src.api.*_client`` — one HTTP + parsing implementation per store

This module keeps the previous import paths working for one release; delete it once
every caller imports from the new homes.
"""

from src.api.epic_client import EpicClient, format_iso_date, parse_epic_promotion
from src.api.gog_client import GogClient
from src.api.steam_client import SteamClient
from src.services.deal_filters import (
    apply_genre_filter,
    get_discount_percentage,
    is_free_deal,
)
from src.services.deal_pipeline import fetch_deals, sanitize_cache_key

__all__ = [
    "EpicClient",
    "GogClient",
    "SteamClient",
    "apply_genre_filter",
    "fetch_deals",
    "fetch_epic_deals",
    "fetch_gog_deals",
    "fetch_steam_deals",
    "format_iso_date",
    "get_discount_percentage",
    "is_free_deal",
    "parse_epic_promotion",
    "sanitize_cache_key",
]


async def fetch_steam_deals(region="us", endpoint=None, limit=20):
    """Deprecated: use ``SteamClient().fetch_deals``."""
    return await SteamClient().fetch_deals(region=region, limit=limit, endpoint=endpoint)


async def fetch_epic_deals(region="us", limit=20):
    """Deprecated: use ``EpicClient().fetch_deals``."""
    return await EpicClient().fetch_deals(region=region, limit=limit)


async def fetch_gog_deals(region="us", limit=20):
    """Deprecated: use ``GogClient().fetch_deals``."""
    return await GogClient().fetch_deals(region=region, limit=limit)


def _format_iso_date(iso_date):
    """Deprecated alias kept for existing tests."""
    return format_iso_date(iso_date)
