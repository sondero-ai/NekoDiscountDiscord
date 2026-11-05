"""
Steam API client for fetching game deals.

The deal source is Steam's own store search
(``store.steampowered.com/search/results/?specials=1``), which enumerates the full
discounted catalogue per region and carries the quality signal the featured
carousel does not: user-review counts and labels. Two sort orders are merged
(``Discount_DESC`` for depth, ``Reviews_DESC`` for popularity) and a third request
catches 100%-off / free-to-keep promotions.

``store.steampowered.com/api/featuredcategories`` stays reachable as a logged
fallback: it returns only 10 ``specials`` items and no review data, which is why
Steam contributed a single deal per scan before this client owned the search
endpoint.
"""

from __future__ import annotations

import html as htmllib
import logging
import re
from typing import Any

from src.api.base_client import BaseAPIClient
from src.api.errors import StoreSchemaChanged
from src.constants.api_endpoints import SteamAPI, SteamSpyAPI
from src.utils.logger import log_event, logger

#: Search URL. Keep the parameter order stable: the recorded test fixtures route on it.
SEARCH_URL = (
    "https://store.steampowered.com/search/results/?query&start=0&count={count}"
    "{extra}&sort_by={sort_by}&infinite=1&cc={region}&l=english"
)
SEARCH_SORTS: tuple[str, ...] = ("Discount_DESC", "Reviews_DESC")
DISCOUNT_EXTRA = "&specials=1"
FREE_EXTRA = "&specials=1&maxprice=free"
CAPSULE_TEMPLATE = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/capsule_231x87.jpg"

_ROW_RE = re.compile(r'<a href="(?P<href>[^"]+)"(?P<attrs>.*?)</a>', re.S)
_APP_ID_RE = re.compile(r'data-ds-appid="(\d+)"')
_TITLE_RE = re.compile(r'<span class="title">(.*?)</span>', re.S)
_REVIEW_RE = re.compile(r'<span class="search_review_summary[^"]*"\s+data-tooltip-html="(.*?)"', re.S)
_DISCOUNT_RE = re.compile(r'data-discount="(\d+)"')
_PRICE_MINOR_RE = re.compile(r'data-price-final="(\d+)"')
_REVIEW_COUNT_RE = re.compile(r"([\d.,]+) user reviews")

#: Orders that must not promote a game: the label overrides the review count.
NEGATIVE_LABELS = frozenset({"mixed", "mostly negative", "very negative", "overwhelmingly negative", "negative"})

#: Reviews -> tier. A brand-new game with no reviews is tier C, never promoted.
TIER_THRESHOLDS: tuple[tuple[int, str], ...] = ((100_000, "S"), (10_000, "A"), (1_000, "B"))
TIERS = ("S", "A", "B", "C")


def tier_from_reviews(review_count: int) -> str:
    """Map a user-review count to a deal tier (S/A/B/C)."""
    for threshold, tier in TIER_THRESHOLDS:
        if review_count >= threshold:
            return tier
    return "C"


def _strip_tags(text: str | None) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub("<[^>]+>", "", text or ""))).strip()


class SteamClient(BaseAPIClient):
    """
    API client for Steam Store and SteamSpy.

    Fetches deals from the Steam store search endpoint (the full discounted
    catalogue with review counts) and falls back to the featured categories when
    the search payload stops parsing.
    """

    store = "steam"

    def __init__(self):
        """Initialize the Steam client with Steam Store base URL."""
        super().__init__(base_url=SteamAPI.BASE_URL)
        self.steamspy_url = SteamSpyAPI.BASE_URL

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        endpoint: str | None = None,
        include_free: bool = False,
        source: str = "search",
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from Steam.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            endpoint: SteamSpy endpoint to use instead of the store search
            include_free: Also query the 100%-off / free-to-keep promotions
            source: ``search`` (default) or ``featured`` for the legacy carousel
            **kwargs: Additional parameters (unused)

        Returns:
            List of deal dictionaries with title, store, price, etc.
        """
        if endpoint:
            return await self._fetch_steamspy_deals(region, limit, endpoint)
        if source == "featured":
            return await self._fetch_featured_deals(region, limit)

        merged: dict[str, dict[str, Any]] = {}
        sort_orders: list[list[str]] = []
        failures: list[str] = []

        for sort in SEARCH_SORTS:
            try:
                rows = await self._fetch_search_rows(region, sort)
            except StoreSchemaChanged as exc:
                failures.append(sort)
                log_event(
                    logger,
                    "steam_search_sort_failed",
                    level=logging.WARNING,
                    sort=sort,
                    detail=exc.detail,
                )
                continue
            ids: list[str] = []
            for row in rows:
                deal = self._deal_from_row(row, region)
                if not deal:
                    continue
                app_id = str(deal["app_id"])
                merged.setdefault(app_id, deal)
                ids.append(app_id)
            sort_orders.append(ids)

        if failures and not merged:
            raise StoreSchemaChanged(
                store=self.store,
                detail=f"store search parsed nothing for sorts {SEARCH_SORTS} (failed: {failures})",
            )

        if not merged:
            log_event(logger, "steam_fallback_featured", region=region)
            merged = {str(deal["app_id"]): deal for deal in await self._fetch_featured_deals(region, limit)}
            sort_orders = [list(merged)]

        # Round-robin the sorts, so truncating to ``limit`` never drops the popular
        # half entirely in favour of the deepest discounts.
        order, seen = [], set()
        for position in range(max((len(ids) for ids in sort_orders), default=0)):
            for ids in sort_orders:
                if position < len(ids) and ids[position] not in seen:
                    seen.add(ids[position])
                    order.append(ids[position])

        if include_free:
            for deal in await self.fetch_free_specials(region):
                app_id = str(deal["app_id"])
                merged[app_id] = deal
                if app_id in order:
                    order.remove(app_id)
                order.insert(0, app_id)

        deals = [merged[app_id] for app_id in order if app_id in merged]
        log_event(
            logger,
            "steam_search_ok",
            region=region,
            rows=len(deals),
            discount_ge50=len([deal for deal in deals if deal["discount_percent"] >= 50]),
            free_rows=len([deal for deal in deals if deal.get("is_free")]),
            tier_a_or_s=len([deal for deal in deals if deal.get("tier") in ("A", "S")]),
        )
        return deals[:limit] if limit else deals

    async def fetch_free_specials(self, region: str = "us", limit: int = 20) -> list[dict[str, Any]]:
        """
        Fetch the 100%-off / free-to-keep Steam promotions.

        Only rows carrying a discount block are kept: without it a zero price means
        free-to-play (Dota 2, CS2), which is not a giveaway.
        """
        rows = await self._fetch_search_rows(region, "Discount_DESC", extra=FREE_EXTRA, count=20)
        deals = []
        for row in rows:
            if not row["has_discount"]:
                continue
            if row["discount_percent"] != 100 and row["price_minor"] != 0:
                continue
            deal = self._deal_from_row(row, region, force_free=True)
            if deal:
                deals.append(deal)
        log_event(logger, "steam_free_specials", region=region, rows=len(deals))
        return deals[:limit]

    async def _fetch_search_rows(
        self,
        region: str,
        sort_by: str,
        extra: str = DISCOUNT_EXTRA,
        count: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Query the store search endpoint and parse one page of discounted rows.

        Raises:
            StoreSchemaChanged: the page reports results but none of them parse.
        """
        url = SEARCH_URL.format(count=count, extra=extra, sort_by=sort_by, region=region)
        log_event(logger, "steam_search_started", sort=sort_by, url=url, region=region)

        data = await self.get(full_url=url)
        if not isinstance(data, dict) or "results_html" not in data:
            raise StoreSchemaChanged(
                store=self.store,
                detail="search payload has no results_html",
                payload=list(data)[:20] if isinstance(data, dict) else data,
            )

        rows = self._parse_search_rows(str(data.get("results_html") or ""))
        total_count = int(data.get("total_count") or 0)
        log_event(logger, "steam_search_parsed", sort=sort_by, total_count=total_count, rows=len(rows))

        if total_count > 0 and not rows:
            raise StoreSchemaChanged(
                store=self.store,
                detail=f"search reports {total_count} results but no row matches the parser",
            )
        return rows

    def _parse_search_rows(self, markup: str) -> list[dict[str, Any]]:
        """Parse search-result rows, anchored on ``data-*`` attributes rather than inner text."""
        rows: list[dict[str, Any]] = []
        for match in _ROW_RE.finditer(markup):
            attrs = match.group("attrs")
            app_id = _APP_ID_RE.search(attrs)
            if not app_id:
                continue

            title = _TITLE_RE.search(attrs)
            review = _REVIEW_RE.search(attrs)
            tooltip = htmllib.unescape(review.group(1)) if review else ""
            count_match = _REVIEW_COUNT_RE.search(tooltip)
            discount = _DISCOUNT_RE.search(attrs)
            price_minor = _PRICE_MINOR_RE.search(attrs)

            rows.append(
                {
                    "app_id": app_id.group(1),
                    "title": _strip_tags(title.group(1)) if title else "Unknown",
                    "discount_percent": int(discount.group(1)) if discount else 0,
                    "has_discount": discount is not None,
                    "price_minor": int(price_minor.group(1)) if price_minor else None,
                    "review_count": int(count_match.group(1).replace(",", "")) if count_match else 0,
                    "review_label": tooltip.split("<br>")[0].strip() if tooltip else "",
                    "url": match.group("href").split("?")[0],
                }
            )
        return rows

    def _deal_from_row(
        self,
        row: dict[str, Any],
        region: str,
        force_free: bool = False,
    ) -> dict[str, Any] | None:
        """Turn one parsed search row into a deal, or None when it carries no usable price."""
        app_id = str(row["app_id"])
        is_free = force_free or (row["has_discount"] and row["discount_percent"] >= 100)
        if not is_free and row["price_minor"] is None:
            return None

        return {
            "title": row["title"],
            "store": "Steam",
            "price": "Gratis!" if is_free else self._format_search_price(row, region),
            "thumbnail": CAPSULE_TEMPLATE.format(app_id=app_id),
            "genres": "Unknown",
            "discount_percent": 100 if is_free else row["discount_percent"],
            "app_id": app_id,
            "is_free": is_free,
            "review_count": row["review_count"],
            "review_label": row["review_label"],
            "tier": self._tier(row["review_count"], row["review_label"]),
            "store_link": row["url"],
        }

    def _format_search_price(self, row: dict[str, Any], region: str) -> str:
        """Format a search row's price; the endpoint reports minor units in the region currency."""
        major = (row["price_minor"] or 0) / 100
        discount = row["discount_percent"]

        if region.lower() == "id":
            # Steam quotes IDR directly for this region: no conversion, whole rupiah.
            price = f"Rp{int(major):,}".replace(",", ".")
            return f"Diskon {discount}% - {price}" if discount > 0 else price
        return self.format_price_by_region(major, region, discount)

    @staticmethod
    def _tier(review_count: int, review_label: str) -> str:
        """Tier from the review count, demoted one step when the label is negative."""
        tier = tier_from_reviews(review_count)
        if review_label and review_label.lower() in NEGATIVE_LABELS:
            tier = TIERS[min(TIERS.index(tier) + 1, len(TIERS) - 1)]
        return tier

    async def _fetch_steamspy_deals(
        self,
        region: str,
        limit: int,
        endpoint: str,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from SteamSpy API.

        Args:
            region: Region code for pricing
            limit: Maximum number of deals
            endpoint: SteamSpy request type (e.g., 'top100in2weeks')

        Returns:
            List of deal dictionaries
        """
        url = SteamSpyAPI.get_request_url(endpoint)
        log_event(logger, "steam_fetch_started", source="steamspy", url=url, region=region)

        data = await self.get(full_url=url)
        if not isinstance(data, dict) or not data:
            raise StoreSchemaChanged(
                store=self.store, detail="steamspy payload is not a non-empty mapping", payload=data
            )

        deals: list[dict[str, Any]] = []
        for app_id, game_data in data.items():
            if len(deals) >= limit:
                break

            # SteamSpy reports discounts (and prices) as strings, so coerce first
            discount = int(game_data.get("discount", 0) or 0)
            if discount > 0:
                price = float(game_data.get("price", 0) or 0)
                price_display = self.format_price_by_region(price, region, discount)

                # Extract genres
                genres = game_data.get("genre", "Unknown")
                if isinstance(genres, list):
                    genres = ", ".join(genres)

                deals.append(
                    {
                        "title": game_data.get("name", "Unknown"),
                        "store": "Steam",
                        "price": price_display,
                        "thumbnail": f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg",
                        "genres": genres,
                        "discount_percent": discount,
                        "app_id": app_id,
                    }
                )

        return deals

    async def _fetch_featured_deals(
        self,
        region: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from Steam featured categories.

        Fallback only: it lists a fixed front-page carousel (10 ``specials`` items) with
        no review data, so its deals can never satisfy a quality gate.

        Args:
            region: Region code for pricing
            limit: Maximum number of deals

        Returns:
            List of deal dictionaries
        """
        url = SteamAPI.get_featured_url(region)
        log_event(logger, "steam_fetch_started", source="featuredcategories", url=url, region=region)

        data = await self.get(full_url=url)
        categories = ["specials", "top_sellers", "new_releases"]
        if not isinstance(data, dict) or not any(data.get(category) for category in categories):
            raise StoreSchemaChanged(
                store=self.store,
                detail="featuredcategories payload has none of the expected categories",
                payload=list(data)[:20] if isinstance(data, dict) else data,
            )

        deals: list[dict[str, Any]] = []

        for category in categories:
            category_data = data.get(category, {})
            if not category_data:
                continue

            items = category_data.get("items", [])
            log_event(logger, "steam_category_parsed", category=category, items=len(items))

            for game in items:
                if len(deals) >= limit:
                    break

                discount_percent = game.get("discount_percent", 0)

                # For specials, include all; for others, only discounted
                if category == "specials" or discount_percent > 0:
                    deal = self._parse_featured_game(game, region, discount_percent)
                    if deal:
                        deals.append(deal)

        return deals

    def _parse_featured_game(
        self,
        game: dict[str, Any],
        region: str,
        discount_percent: int,
    ) -> dict[str, Any] | None:
        """
        Parse a game from featured categories response.

        Args:
            game: Game data from API response
            region: Region code for pricing
            discount_percent: Discount percentage

        Returns:
            Deal dictionary or None if parsing fails
        """
        try:
            final_price = game.get("final_price", 0)

            # Format price based on region
            if region.lower() == "id":
                # Steam API returns prices in IDR directly for ID region
                if discount_percent > 0:
                    price_info = f"Diskon {discount_percent}% - Rp{int(final_price / 100):,}".replace(",", ".")
                else:
                    price_info = f"Rp{int(final_price / 100):,}".replace(",", ".")
            else:
                # For non-ID regions, divide by 100 (cents to dollars)
                price_info = self.format_price_by_region(final_price / 100, region, discount_percent)

            # Get app_id
            app_id = game.get("id")

            # Get genres
            genres = self._extract_genres(game)

            return {
                "title": game.get("name", "Unknown"),
                "store": "Steam",
                "price": price_info,
                "thumbnail": game.get("large_capsule_image", ""),
                "genres": genres,
                "discount_percent": discount_percent,
                "app_id": app_id,
            }
        except Exception as e:
            logger.warning(f"⚠️ Error parsing Steam game: {e}")
            return None

    def _extract_genres(self, game: dict[str, Any]) -> str:
        """
        Extract genres from game data.

        Args:
            game: Game data from API response

        Returns:
            Comma-separated genre string or 'Unknown'
        """
        genres = "Unknown"
        genres_raw = game.get("genres")
        if genres_raw and isinstance(genres_raw, list):
            genre_descriptions = []
            for genre_obj in genres_raw:
                if isinstance(genre_obj, dict) and "description" in genre_obj:
                    genre_descriptions.append(genre_obj["description"])
            if genre_descriptions:
                genres = ", ".join(genre_descriptions)
        return genres

    async def get_app_details(
        self,
        app_id: str,
        region: str = "us",
    ) -> dict[str, Any] | None:
        """
        Get detailed information about a specific game.

        Args:
            app_id: Steam app ID
            region: Region code for pricing

        Returns:
            Game details dictionary or None if not found
        """
        url = SteamAPI.get_app_details_url(app_id, region)
        data = await self.get(full_url=url)

        if data and str(app_id) in data:
            app_data = data[str(app_id)]
            if app_data.get("success"):
                return app_data.get("data")
        return None
