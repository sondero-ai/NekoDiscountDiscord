"""
GOG Store API client for fetching game deals.

This module provides the GogClient class for interacting with
GOG Store API to fetch discounted games.
"""
from typing import List, Dict, Any, Optional

from src.api.base_client import BaseAPIClient
from src.utils.logger import logger
from src.constants.api_endpoints import GogAPI


class GogClient(BaseAPIClient):
    """
    API client for GOG Store.

    Fetches discounted games from GOG Store.
    """

    def __init__(self):
        """Initialize the GOG client with GOG Store base URL."""
        super().__init__(base_url=GogAPI.BASE_URL)

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> List[Dict[str, Any]]:
        """
        Fetch deals from GOG Store.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            **kwargs: Additional parameters (unused)

        Returns:
            List of deal dictionaries with title, store, price, etc.
        """
        try:
            url = GogAPI.get_discounted_games_url()
            logger.info(f"🔍 Fetching GOG discounted games from URL: {url}")

            data = await self.get(full_url=url)
            if not data:
                return []

            deals = []
            products = data.get("products", [])
            logger.info(f"🔍 GOG returned {len(products)} discounted games")

            for product in products:
                if len(deals) >= limit:
                    break

                deal = self._parse_product(product, region)
                if deal:
                    deals.append(deal)
                    logger.info(
                        f"✅ Added GOG game: {deal['title']} "
                        f"with discount {deal['discount_percent']}%"
                    )

            logger.info(f"✅ Retrieved {len(deals)} discounted deals from GOG")
            return deals

        except Exception as e:
            logger.error(f"❌ Error fetching GOG deals: {e}")
            return []

    def _parse_product(
        self,
        product: Dict[str, Any],
        region: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Parse a product from GOG Store response.

        Args:
            product: Product data from API response
            region: Region code for pricing

        Returns:
            Deal dictionary or None if not a valid deal
        """
        try:
            price_info = product.get("price", {})
            if not price_info:
                return None

            # Extract price values (GOG returns as strings)
            base_amount_str = price_info.get("baseAmount", "0")
            final_amount_str = price_info.get(
                "finalAmount",
                price_info.get("amount", "0")
            )

            # Convert to float for calculations
            base_amount = float(base_amount_str)
            final_amount = float(final_amount_str)

            # Get discount from API or calculate
            discount_percent = int(price_info.get("discount", 0))

            if discount_percent == 0 and base_amount > 0 and final_amount < base_amount:
                discount_percent = int(
                    (base_amount - final_amount) / base_amount * 100
                )

            # Only include if there's a discount
            if discount_percent <= 0:
                return None

            # Format price according to region
            price_display = self._format_price(final_amount, region, discount_percent)

            # Get genres
            genres = product.get("genres", ["Unknown"])
            if isinstance(genres, list):
                genres = ", ".join(genres)

            return {
                "title": product.get("title", "Unknown"),
                "store": "GOG",
                "price": price_display,
                "thumbnail": product.get("image", ""),
                "genres": genres,
                "discount_percent": discount_percent,
            }

        except (ValueError, TypeError) as e:
            logger.warning(
                f"⚠️ Error processing GOG game price: {e} "
                f"for game {product.get('title', 'Unknown')}"
            )
            return None

    def _format_price(
        self,
        price: float,
        region: str,
        discount_percent: int,
    ) -> str:
        """
        Format price for display.

        Args:
            price: Price in USD
            region: Region code for currency conversion
            discount_percent: Discount percentage

        Returns:
            Formatted price string
        """
        if region.lower() == 'id':
            # Convert USD to IDR
            idr_price = int(price * 15000)
            return f"Diskon {discount_percent}% - Rp{idr_price:,}".replace(',', '.')
        else:
            return self.format_price_by_region(price, region, discount_percent)

    async def fetch_filtered_games(
        self,
        region: str = "us",
        limit: int = 20,
        **filters,
    ) -> List[Dict[str, Any]]:
        """
        Fetch games with custom filters.

        Args:
            region: Region code for pricing
            limit: Maximum number of games to return
            **filters: Additional filter parameters (e.g., genre, price range)

        Returns:
            List of game dictionaries
        """
        try:
            url = GogAPI.get_filtered_games_url(**filters)
            logger.info(f"🔍 Fetching GOG filtered games from URL: {url}")

            data = await self.get(full_url=url)
            if not data:
                return []

            games = []
            products = data.get("products", [])

            for product in products:
                if len(games) >= limit:
                    break

                game = self._parse_product(product, region)
                if game:
                    games.append(game)

            return games

        except Exception as e:
            logger.error(f"❌ Error fetching GOG filtered games: {e}")
            return []
