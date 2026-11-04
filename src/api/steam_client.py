"""
Steam API client for fetching game deals.

This module provides the SteamClient class for interacting with
Steam Store API and SteamSpy API to fetch game deals and discounts.
"""

from typing import Any

from src.api.base_client import BaseAPIClient
from src.api.errors import StoreSchemaChanged
from src.constants.api_endpoints import SteamAPI, SteamSpyAPI
from src.utils.logger import log_event, logger


class SteamClient(BaseAPIClient):
    """
    API client for Steam Store and SteamSpy.

    Fetches game deals from Steam's featured categories and
    SteamSpy for additional game statistics.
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
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from Steam.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            endpoint: Optional SteamSpy endpoint to use instead of featured
            **kwargs: Additional parameters (unused)

        Returns:
            List of deal dictionaries with title, store, price, etc.
        """
        if endpoint:
            return await self._fetch_steamspy_deals(region, limit, endpoint)
        return await self._fetch_featured_deals(region, limit)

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
