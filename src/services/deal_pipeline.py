"""Deal pipeline: query every selected store, then filter, enrich and sort.

This module only orchestrates. Parsing lives in ``src.api.*_client``, predicates in
``src.services.deal_filters`` and caching in ``src.services.cache``.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

from src.api.epic_client import EpicClient
from src.api.errors import StoreError
from src.api.gog_client import GogClient
from src.api.steam_client import SteamClient
from src.constants.api_endpoints import DEFAULT_THUMBNAIL_URL
from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis
from src.services.cache import deal_cache
from src.services.deal_filters import (
    apply_genre_filter,
    apply_quality_filter,
    apply_tier_filter,
    get_discount_percentage,
    is_tier_filter,
    sort_by_tier_then_discount,
)
from src.services.price_history import price_history_manager
from src.utils.logger import log_event, logger

#: Rows allowed per store in a multi-store result. Each store enumerates its own discounted
#: catalogue at its own depth - Steam up to ~200 rows per region, GOG 90 at the current page size -
#: and without a budget the deepest catalogue fills the whole 50-row listing. Steam gets 20 (its
#: rows duplicate GOG's long tail most often), GOG 28, and Epic's handful always fits.
STEAM_MAX_ROWS = 20
GOG_MAX_ROWS = 28
STORE_MAX_ROWS: dict[str, int] = {"Steam": STEAM_MAX_ROWS, "GOG": GOG_MAX_ROWS}


def _cap_store_rows(deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Trim every store to its row budget (``STORE_MAX_ROWS``), keeping its best-ranked rows.

    The caller ranks the deals before this runs, so "best" is whatever ``sort_by_tier_then_discount``
    put first. A single-store request skips this: the caller asked for that store, so its depth is
    the answer.
    """
    for store, budget in STORE_MAX_ROWS.items():
        rows = [deal for deal in deals if deal.get("store") == store]
        if len(rows) <= budget:
            continue
        keep = {id(deal) for deal in rows[:budget]}
        deals = [deal for deal in deals if deal.get("store") != store or id(deal) in keep]
        log_event(logger, "deals_store_capped", store=store, before=len(rows), kept=budget)
    return deals


async def _fetch_store(
    name: str,
    fetcher: Callable[[], Awaitable[list[dict]]],
    failures: list[dict] | None = None,
) -> list[dict]:
    """Run one store fetch and keep a failure from taking the scan down.

    A dead store must not hide the other two, so the fault is logged with its class and
    status and recorded in ``failures`` for callers that report on scan health.
    """
    try:
        deals = await fetcher()
    except StoreError as exc:
        log_event(
            logger,
            f"{name}_fetch_failed",
            level=logging.ERROR,
            error=type(exc).__name__,
            status=exc.status,
            detail=exc.detail,
        )
        if failures is not None:
            failures.append({"store": name, "error": type(exc).__name__, "status": exc.status, "detail": exc.detail})
        return []
    except Exception as exc:  # noqa: BLE001 - aggregation point: log and continue with the other stores
        log_event(
            logger,
            f"{name}_fetch_failed",
            level=logging.ERROR,
            error=type(exc).__name__,
            detail=str(exc),
        )
        if failures is not None:
            failures.append({"store": name, "error": type(exc).__name__, "status": None, "detail": str(exc)})
        return []

    log_event(logger, f"{name}_fetch_ok", deals=len(deals))
    return deals


def sanitize_cache_key(key):
    """Sanitize cache key to be safe for Excel sheet names"""
    # Replace invalid characters with underscores
    key = re.sub(r"[:\\/*?\[\]]", "_", key)
    # Ensure key is not too long for Excel sheet name (max 31 chars)
    if len(key) > 30:
        key = key[:30]
    return key


def deal_cache_key(region, min_discount, tier="all"):
    """Cache key for a browsable listing (``/cek`` and friends).

    Region, discount floor and tier are part of the key; the row limit is not, because
    the pipeline caches the whole ranked list and slices it per request. Keeping the
    layout in one place stops the command and the daily cache warm from drifting apart.
    """
    return sanitize_cache_key(f"all_deals:{region}:min{min_discount}:tier{tier}")


async def fetch_deals(
    region="us",
    store_filter=None,
    genre_filter=None,
    limit=20,
    channel=None,
    cache_key=None,
    search_term=None,
    discount_filter=None,
    tier_filter=None,
    failures: list[dict] | None = None,
):
    """
    Fetch game deals from multiple stores with caching support

    Args:
        region: Region code for pricing (default: "us")
        store_filter: Filter by store name (steam, epic, gog)
        genre_filter: Filter by genre
        limit: Maximum number of deals to return
        channel: Discord channel for progress updates
        cache_key: Key for caching results
        search_term: Search term to filter deals
        discount_filter: Minimum discount percentage
        tier_filter: Keep only rows at or above this tier (``S``, ``A``, ``B``); rows without
            review data are never dropped
        failures: Optional list that receives one entry per store that failed

    Returns:
        List of deal dictionaries, possibly partial when a store failed
    """
    try:
        # Sanitize cache key if provided
        if cache_key:
            original_key = cache_key
            cache_key = sanitize_cache_key(cache_key)
            if original_key != cache_key:
                logger.info(f"Cache key sanitized from '{original_key}' to '{cache_key}'")

            # Check cache first
            # sqlite IO is blocking: keep it off the event loop
            cached_data = await deal_cache.aget(cache_key)
            if cached_data:
                # The entry holds the whole ranked list; the caller's limit is applied here
                # so one entry answers every limit (a limit-less key used to store an
                # already truncated list and starve the next, larger request).
                if limit and len(cached_data) > limit:
                    cached_data = cached_data[:limit]
                log_event(logger, "cache_hit", key=cache_key, deals=len(cached_data))
                return cached_data

        if cache_key:
            log_event(logger, "cache_miss", key=cache_key)

        # Initialize deals list
        all_deals = []

        # Fetch from each store based on filters
        log_event(
            logger,
            "deals_fetch_started",
            region=region,
            store=store_filter,
            genre=genre_filter,
            limit=limit,
        )

        if not store_filter or store_filter.lower() == "steam":
            all_deals.extend(
                await _fetch_store(
                    "steam",
                    lambda: SteamClient().fetch_deals(
                        region=region,
                        limit=limit,
                        # The free-to-keep probe costs a third request per scan; a narrow
                        # wishlist search does not need it.
                        include_free=search_term is None and limit >= 20,
                    ),
                    failures,
                )
            )

        if not store_filter or store_filter.lower() == "epic":
            all_deals.extend(
                await _fetch_store("epic", lambda: EpicClient().fetch_deals(region=region, limit=limit), failures)
            )

        if not store_filter or store_filter.lower() == "gog":
            all_deals.extend(
                await _fetch_store("gog", lambda: GogClient().fetch_deals(region=region, limit=limit), failures)
            )

        log_event(logger, "deals_fetched", total=len(all_deals), failed_stores=len(failures or []))

        # Rank by tier first so the cap and the final list both favour the best games.
        all_deals = sort_by_tier_then_discount(all_deals)

        # One store must not fill the whole list: Steam enumerates its whole discounted catalogue
        # and GOG reads two 100-product pages, so both are capped when several stores are queried.
        if not store_filter:
            all_deals = _cap_store_rows(all_deals)

        # Quality gate: Steam rows without review data are the long tail (see docs).
        all_deals = apply_quality_filter(all_deals)

        # Apply genre filter if specified
        if genre_filter:
            all_deals = apply_genre_filter(all_deals, genre_filter)

        # Apply search term filter if specified
        if search_term:
            search_term_lower = search_term.lower()
            filtered_deals = [deal for deal in all_deals if search_term_lower in deal.get("title", "").lower()]
            log_event(
                logger,
                "deal_filter_applied",
                filter="search_term",
                value=search_term,
                matched=len(filtered_deals),
                total=len(all_deals),
            )
            all_deals = filtered_deals

        # Apply discount filter if specified
        if discount_filter:
            filtered_deals = [deal for deal in all_deals if deal.get("discount_percent", 0) >= discount_filter]
            log_event(
                logger,
                "deal_filter_applied",
                filter="min_discount",
                value=discount_filter,
                matched=len(filtered_deals),
                total=len(all_deals),
            )
            all_deals = filtered_deals

        # Apply the requested quality tier ("S" keeps S only, "A" keeps S+A, ...). Rows the
        # stores publish no review count for (Epic, live giveaways) stay in the listing.
        if is_tier_filter(tier_filter):
            filtered_deals = apply_tier_filter(all_deals, tier_filter)
            log_event(
                logger,
                "deal_filter_applied",
                filter="tier",
                value=str(tier_filter).upper(),
                matched=len(filtered_deals),
                total=len(all_deals),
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

        # Record this scan in the price history. The same call decides ``is_all_time_low`` per
        # deal (against the prices seen before this scan), which is what the row badge and the
        # all-time-low notification read. Off the event loop: it ends in a file write.
        await asyncio.to_thread(price_history_manager.record_scan, all_deals, region)

        # Sort deals by tier, then by discount percentage.
        all_deals = sort_by_tier_then_discount(all_deals)

        # Count deals by store for logging
        store_counts: dict[str, int] = {}
        for deal in all_deals:
            store = deal.get("store", "Unknown")
            store_counts[store] = store_counts.get(store, 0) + 1

        log_event(logger, "deals_by_store", counts=store_counts)

        # Cache the ranked list before the caller's limit slice: the key carries region,
        # discount and tier but not the limit, so one entry has to serve every limit.
        if cache_key and all_deals:
            await deal_cache.aset(cache_key, all_deals)
            log_event(logger, "cache_stored", key=cache_key, deals=len(all_deals))

        # Limit results for this caller
        if limit and len(all_deals) > limit:
            log_event(logger, "deals_limited", before=len(all_deals), limit=limit)
            all_deals = all_deals[:limit]

        return all_deals

    except Exception as exc:  # boundary of the pipeline: never raise into a command
        log_event(logger, "deals_fetch_failed", level=logging.ERROR, error=type(exc).__name__, detail=str(exc))
        return []


async def fetch_steam_deals(
    region: str = "us",
    limit: int = 20,
    source: str = "search",
) -> list[dict[str, Any]]:
    """Fetch deals from Steam only (thin wrapper kept for tools and tests)."""
    return await SteamClient().fetch_deals(region=region, limit=limit, source=source)


async def fetch_epic_deals(region: str = "us", limit: int = 20) -> list[dict[str, Any]]:
    """Fetch deals from the Epic store only."""
    return await EpicClient().fetch_deals(region=region, limit=limit)


async def fetch_steam_free_specials(region: str = "us", limit: int = 20) -> list[dict[str, Any]]:
    """Fetch the 100%-off / free-to-keep Steam promotions only (thin wrapper for tools and tests)."""
    return await SteamClient().fetch_free_specials(region=region, limit=limit)


async def fetch_gog_deals(region: str = "us", limit: int = 20) -> list[dict[str, Any]]:
    """Fetch deals from GOG only."""
    return await GogClient().fetch_deals(region=region, limit=limit)
