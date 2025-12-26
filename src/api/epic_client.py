"""
Epic Games Store API client for fetching game deals.

This module provides the EpicClient class for interacting with
Epic Games Store API to fetch free games and promotions.
"""
from typing import List, Dict, Any, Optional

from src.api.base_client import BaseAPIClient
from src.utils.logger import logger
from src.constants.api_endpoints import EpicAPI


class EpicClient(BaseAPIClient):
    """
    API client for Epic Games Store.

    Fetches free games and promotional offers from Epic Games Store.
    """

    def __init__(self):
        """Initialize the Epic client with Epic Games Store base URL."""
        super().__init__(base_url=EpicAPI.BASE_URL)

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> List[Dict[str, Any]]:
        """
        Fetch deals from Epic Games Store.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            **kwargs: Additional parameters (unused)

        Returns:
            List of deal dictionaries with title, store, price, etc.
        """
        try:
            # Epic uses country codes like 'US' instead of 'us'
            country = region.upper() if len(region) == 2 else "US"
            url = EpicAPI.get_free_games_url(country)

            logger.info(f"🔍 Fetching Epic Games deals from URL: {url}")

            data = await self.get(full_url=url)
            if not data:
                return []

            deals = []
            elements = (
                data.get("data", {})
                .get("Catalog", {})
                .get("searchStore", {})
                .get("elements", [])
            )

            for game in elements:
                if len(deals) >= limit:
                    break

                deal = self._parse_game(game, region)
                if deal:
                    deals.append(deal)

            logger.info(f"✅ Retrieved {len(deals)} deals from Epic Games")
            return deals

        except Exception as e:
            logger.error(f"❌ Error fetching Epic Games deals: {e}")
            return []

    def _parse_game(
        self,
        game: Dict[str, Any],
        region: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Parse a game from Epic Games Store response.

        Args:
            game: Game data from API response
            region: Region code for pricing

        Returns:
            Deal dictionary or None if not a valid deal
        """
        title = game.get("title")
        if not title:
            return None

        # Check promotions and pricing
        price_info, discount_percent, is_discounted = self._get_price_info(
            game, region
        )

        # Skip if not discounted
        if not is_discounted:
            return None

        # Get thumbnail
        thumbnail = self._get_thumbnail(game)

        # Get genres from tags
        genres = self._get_genres(game)

        return {
            "title": title,
            "store": "Epic Games",
            "price": price_info,
            "thumbnail": thumbnail,
            "genres": genres,
            "discount_percent": discount_percent,
        }

    def _get_price_info(
        self,
        game: Dict[str, Any],
        region: str,
    ) -> tuple[str, int, bool]:
        """
        Extract price information from game data.

        Args:
            game: Game data from API response
            region: Region code for pricing

        Returns:
            Tuple of (price_info, discount_percent, is_discounted)
        """
        price_info = "Tidak ada info"
        discount_percent = 0
        is_discounted = False

        promotions = game.get("promotions", {})

        if promotions:
            # Check for free games
            if promotions.get("promotionalOffers"):
                price_info = "Gratis!"
                discount_percent = 100
                is_discounted = True
            elif promotions.get("upcomingPromotionalOffers"):
                price_info = "Segera Gratis!"
                is_discounted = True

        # Get regular price info if not free
        if price_info == "Tidak ada info":
            price_data = game.get("price", {})
            if price_data:
                total_price = price_data.get("totalPrice", {})

                if total_price:
                    original_price = total_price.get("originalPrice", 0)
                    discount_price = total_price.get("discountPrice", original_price)

                    # Calculate discount
                    if original_price > 0 and discount_price < original_price:
                        discount_percent = int(
                            100 - (discount_price / original_price * 100)
                        )

                        # Format price according to region
                        # Prices are in cents, so divide by 100
                        if region.lower() == 'id':
                            idr_price = int(discount_price / 100 * 15000)
                            price_info = f"Diskon {discount_percent}% - Rp{idr_price:,}".replace(',', '.')
                        else:
                            price_info = self.format_price_by_region(
                                discount_price / 100, region, discount_percent
                            )
                        is_discounted = True
                    else:
                        # Not discounted, show regular price
                        if region.lower() == 'id':
                            idr_price = int(original_price / 100 * 15000)
                            price_info = f"Rp{idr_price:,}".replace(',', '.')
                        else:
                            price_info = self.format_price_by_region(
                                original_price / 100, region
                            )

        return price_info, discount_percent, is_discounted

    def _get_thumbnail(self, game: Dict[str, Any]) -> str:
        """
        Extract thumbnail URL from game data.

        Args:
            game: Game data from API response

        Returns:
            Thumbnail URL or empty string
        """
        key_images = game.get("keyImages", [])
        if key_images and len(key_images) > 0:
            return key_images[0].get("url", "")
        return ""

    def _get_genres(self, game: Dict[str, Any]) -> str:
        """
        Extract genres from game tags.

        Args:
            game: Game data from API response

        Returns:
            Comma-separated genre string or 'Unknown'
        """
        tags = game.get("tags", [])
        genres = ", ".join([
            tag.get("name", "")
            for tag in tags
            if tag.get("name")
        ])
        return genres if genres else "Unknown"
