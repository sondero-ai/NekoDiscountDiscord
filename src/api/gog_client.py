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
from src.api.errors import StoreSchemaChanged
from src.constants.api_endpoints import GogAPI
from src.models.tiers import tier_from_gog_reviews
from src.utils.logger import log_event, logger


class GogClient(BaseAPIClient):
    """API client for the GOG Store catalog."""

    store = "gog"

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
        url = GogAPI.get_discounted_games_url(region=region, limit=limit, sort=sort)
        log_event(logger, "gog_fetch_started", url=url, region=region)

        data = await self.get(full_url=url)
        if not isinstance(data, dict) or "products" not in data:
            raise StoreSchemaChanged(store=self.store, detail="catalog payload has no products list", payload=data)

        products = data.get("products") or []
        log_event(logger, "gog_catalog_parsed", products=len(products))

        deals: list[dict[str, Any]] = []
        for product in products:
            if len(deals) >= limit:
                break
            deal = self._parse_product(product)
            if deal:
                deals.append(deal)

        log_event(logger, "gog_fetch_ok", deals=len(deals))
        return deals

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
        url = GogAPI.get_filtered_games_url(region=region, limit=limit, **filters)
        log_event(logger, "gog_filtered_fetch_started", url=url, region=region)

        data = await self.get(full_url=url)
        if not isinstance(data, dict) or "products" not in data:
            raise StoreSchemaChanged(store=self.store, detail="filtered payload has no products list", payload=data)

        games: list[dict[str, Any]] = []
        for product in data.get("products") or []:
            if len(games) >= limit:
                break
            game = self._parse_product(product)
            if game:
                games.append(game)
        return games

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
            review_count = int(product.get("reviewsCount") or 0)
            review_rating = self._parse_rating(product.get("reviewsRating"))
            return {
                "title": product.get("title", "Unknown"),
                "store": "GOG",
                "price": price.get("final") or self._format_money(price.get("finalMoney", {})),
                "thumbnail": product.get("coverVertical") or product.get("coverHorizontal", ""),
                "genres": self._join_genres(product.get("genres", [])),
                "discount_percent": discount_percent,
                "app_id": product.get("id"),
                "store_link": product.get("storeLink", ""),
                # GOG ranks against its own review scale: a 16k-review GOG title is its
                # top seller, while the same count on Steam would be mid-tail.
                "review_count": review_count,
                "review_rating": review_rating,
                "tier": tier_from_gog_reviews(review_count, review_rating),
            }
        except (TypeError, ValueError) as e:
            logger.warning(f"⚠️ Skipping GOG product {product.get('title', '?')}: {e}")
            return None

    @staticmethod
    def _parse_rating(raw: Any) -> int | None:
        """GOG's rating is a 0-50 score (stars x 10); anything else is treated as unknown."""
        try:
            return int(raw)
        except (TypeError, ValueError):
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
