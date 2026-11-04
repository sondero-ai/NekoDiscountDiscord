"""
GOG Store catalog client.

Uses the public catalog endpoint (``catalog.gog.com/v1/catalog``). The legacy
``www.gog.com/games/ajax/filtered`` endpoint used by the first release now
answers HTTP 400, which silently produced zero GOG deals.

The catalog endpoint returns prices already formatted for the requested
currency, so no FX conversion happens here.
"""

from typing import Any

from src.api.base_client import BaseAPIClient
from src.constants.api_endpoints import GogAPI
from src.utils.logger import logger


class GogClient(BaseAPIClient):
    """API client for the GOG Store catalog."""

    def __init__(self) -> None:
        super().__init__(base_url=GogAPI.BASE_URL)

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        sort: str = "popularity",
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Fetch discounted GOG games.

        Args:
            region: Price region code (e.g. ``us``, ``id``).
            limit: Maximum number of deals to return.
            sort: Catalog sort key (``popularity``, ``discount``, ``price:asc``).

        Returns:
            Deal dictionaries compatible with :class:`src.models.deal.Deal`.
        """
        try:
            url = GogAPI.get_discounted_games_url(region=region, limit=limit, sort=sort)
            logger.info(f"🔍 Fetching GOG catalog from URL: {url}")

            data = await self.get(full_url=url)
            if not data:
                return []

            products = data.get("products", [])
            logger.info(f"🔍 GOG returned {len(products)} products")

            deals: list[dict[str, Any]] = []
            for product in products:
                if len(deals) >= limit:
                    break
                deal = self._parse_product(product)
                if deal:
                    deals.append(deal)

            logger.info(f"✅ Retrieved {len(deals)} discounted deals from GOG")
            return deals

        except Exception as e:  # noqa: BLE001 - a single store must not break the scan
            logger.error(f"❌ Error fetching GOG deals: {e}")
            return []

    async def fetch_filtered_games(
        self,
        region: str = "us",
        limit: int = 20,
        **filters: Any,
    ) -> list[dict[str, Any]]:
        """Fetch discounted games with extra catalog filters.

        Args:
            region: Price region code.
            limit: Maximum number of results.
            **filters: Extra catalog query parameters, e.g. ``genres=rpg``.
        """
        try:
            url = GogAPI.get_filtered_games_url(region=region, limit=limit, **filters)
            logger.info(f"🔍 Fetching GOG filtered catalog from URL: {url}")

            data = await self.get(full_url=url)
            if not data:
                return []

            games: list[dict[str, Any]] = []
            for product in data.get("products", []):
                if len(games) >= limit:
                    break
                game = self._parse_product(product)
                if game:
                    games.append(game)
            return games

        except Exception as e:  # noqa: BLE001
            logger.error(f"❌ Error fetching GOG filtered games: {e}")
            return []

    def _parse_product(self, product: dict[str, Any]) -> dict[str, Any] | None:
        """Convert one catalog product into a deal dict.

        Returns:
            The deal dict, or None when the product carries no discount.
        """
        try:
            discount_percent = self._parse_discount(product.get("price", {}))
            if discount_percent <= 0:
                return None

            price = product.get("price", {})
            return {
                "title": product.get("title", "Unknown"),
                "store": "GOG",
                "price": price.get("final") or self._format_money(price.get("finalMoney", {})),
                "thumbnail": product.get("coverVertical") or product.get("coverHorizontal", ""),
                "genres": self._join_genres(product.get("genres", [])),
                "discount_percent": discount_percent,
                "app_id": product.get("id"),
                "store_link": product.get("storeLink", ""),
            }
        except (TypeError, ValueError) as e:
            logger.warning(f"⚠️ Skipping GOG product {product.get('title', '?')}: {e}")
            return None

    @staticmethod
    def _parse_discount(price: dict[str, Any]) -> int:
        """Extract the discount percentage from a catalog price block.

        The API reports it as a string such as ``-30%``; when it is absent the
        percentage is derived from base vs final amount.
        """
        raw = price.get("discount")
        if isinstance(raw, str) and raw.strip():
            digits = "".join(ch for ch in raw if ch.isdigit())
            if digits:
                return int(digits)
        if isinstance(raw, (int, float)):
            return abs(int(raw))

        base = _to_float(price.get("baseMoney", {}).get("amount"))
        final = _to_float(price.get("finalMoney", {}).get("amount"))
        if base and final and final < base:
            return int(round((base - final) / base * 100))
        return 0

    @staticmethod
    def _format_money(money: dict[str, Any]) -> str:
        """Format a ``finalMoney`` block when the display string is missing."""
        amount = money.get("amount")
        currency = money.get("currency", "")
        return f"{amount} {currency}".strip() if amount else "N/A"

    @staticmethod
    def _join_genres(genres: Any) -> str:
        """Join catalog genre objects into a comma separated string."""
        if isinstance(genres, list):
            names = [g.get("name", "") if isinstance(g, dict) else str(g) for g in genres]
            names = [n for n in names if n]
            return ", ".join(names) if names else "Unknown"
        if isinstance(genres, str) and genres:
            return genres
        return "Unknown"


def _to_float(value: Any) -> float:
    """Best-effort float conversion for catalog money amounts."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
