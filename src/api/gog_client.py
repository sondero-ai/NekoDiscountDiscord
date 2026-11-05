"""
GOG Store catalog client.

Uses the public catalog endpoint (``catalog.gog.com/v1/catalog``). The legacy
``www.gog.com/games/ajax/filtered`` endpoint used by the first release now
answers HTTP 400, which silently produced zero GOG deals.

The catalog endpoint returns prices already formatted for the requested
currency, so no FX conversion happens here.
"""

from __future__ import annotations

import logging
from typing import Any

from src.api.base_client import BaseAPIClient
from src.api.errors import StoreSchemaChanged
from src.constants.api_endpoints import GogAPI
from src.models.tiers import tier_from_gog_reviews
from src.utils.logger import log_event, logger

#: Page size for a catalog request. The endpoint caps it: ``limit=150`` answers HTTP 400, so this
#: is the largest page that can be asked for in one request (``limit=100`` returns 100 products).
CATALOG_PAGE_SIZE = 100

#: Catalog slices merged round-robin, as ``(sort, page)`` pairs.
#:
#: Sorting does not move GOG's page: ``popularity`` and ``discount`` return the same products in
#: the same order (verified at ``limit=100``: 100 of 100 ids identical), so two sorts are one
#: wasted request. The page is what moves the catalogue, and a bigger page beats a second sort:
#: measured 2026-11-05 for ``id``/``us`` at this page size, page 1 carries 33 discounted products
#: and page 2 another 57, against 14 + 22 for the old ``popularity``/``discount`` pair at
#: ``limit=50``. Two requests either way, 90 discounted products instead of 36.
CATALOG_SLICES: tuple[tuple[str, int], ...] = (("discount", 1), ("discount", 2))


class GogClient(BaseAPIClient):
    """API client for the GOG Store catalog."""

    store = "gog"

    def __init__(self) -> None:
        super().__init__(base_url=GogAPI.BASE_URL)

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        sort: str | None = None,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Fetch discounted GOG games by merging the catalog slices.

        The slices (``CATALOG_SLICES``) are merged round-robin and deduped by product id, so
        truncating to ``limit`` cannot drop one slice in favour of the other. ``limit`` is the
        number of deals returned; how many products are read per request is ``CATALOG_PAGE_SIZE``.

        Args:
            region: Price region code (e.g. ``us``, ``id``).
            limit: Maximum number of deals to return.
            sort: Force a single catalog slice by sort key (``popularity``, ``discount``,
                ``price:asc``) instead of the merged pair.

        Returns:
            Deal dictionaries compatible with :class:`src.models.deal.Deal`.
        """
        slices = ((sort, 1),) if sort else CATALOG_SLICES
        merged: dict[str, dict[str, Any]] = {}
        orders: list[list[str]] = []
        failures: list[str] = []

        for sort_key, page in slices:
            label = f"{sort_key}:p{page}"
            try:
                products = await self._fetch_products(region, CATALOG_PAGE_SIZE, sort_key, page)
            except StoreSchemaChanged as exc:
                failures.append(label)
                log_event(
                    logger,
                    "gog_catalog_slice_failed",
                    level=logging.WARNING,
                    slice=label,
                    detail=getattr(exc, "detail", ""),
                )
                continue

            ids: list[str] = []
            for product in products:
                deal = self._parse_product(product)
                if not deal:
                    continue
                app_id = str(deal["app_id"])
                merged.setdefault(app_id, deal)
                ids.append(app_id)

            orders.append(ids)
            log_event(logger, "gog_catalog_parsed", slice=label, products=len(products), deals=len(ids))

        if failures and not merged:
            raise StoreSchemaChanged(
                store=self.store,
                detail=f"catalog parsed nothing for slices {slices} (failed: {failures})",
            )

        order: list[str] = []
        seen: set[str] = set()
        for position in range(max((len(ids) for ids in orders), default=0)):
            for ids in orders:
                if position < len(ids) and ids[position] not in seen:
                    seen.add(ids[position])
                    order.append(ids[position])

        deals = [merged[app_id] for app_id in order[:limit]]
        log_event(logger, "gog_fetch_ok", deals=len(deals), slices=len(slices), failed=len(failures))
        return deals

    async def _fetch_products(self, region: str, limit: int, sort: str, page: int = 1) -> list[dict[str, Any]]:
        """One catalog page; raises when the payload has no products list."""
        url = GogAPI.get_discounted_games_url(region=region, limit=limit, sort=sort)
        if page > 1:
            # The URL builder in src/constants has no page argument; appending keeps that
            # CRLF file out of the diff.
            url = f"{url}&page={page}"
        log_event(logger, "gog_fetch_started", url=url, region=region, sort=sort, page=page)

        data = await self.get(full_url=url)
        if not isinstance(data, dict) or "products" not in data:
            raise StoreSchemaChanged(store=self.store, detail="catalog payload has no products list", payload=data)
        return data.get("products") or []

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
            # ``price`` is present-and-null on some catalogue entries (unpriced or delisted
            # products), so ``.get("price", {})`` is not enough - it returns None, not {}.
            price = product.get("price")
            if not isinstance(price, dict):
                return None

            discount_percent = self._parse_discount(price)
            if discount_percent <= 0:
                return None

            review_count = int(product.get("reviewsCount") or 0)
            review_rating = self._parse_rating(product.get("reviewsRating"))
            return {
                "title": product.get("title", "Unknown"),
                "store": "GOG",
                "price": price.get("final") or self._format_money(price.get("finalMoney") or {}),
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
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            # One malformed product must never take the store down: the catalogue is an external
            # payload and a single null where a block was expected used to fail the whole scan.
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
    def _parse_discount(price: dict[str, Any] | None) -> int:
        """Extract the discount percentage from a catalog price block (0 when there is none).

        The API reports it as a string such as ``-30%``; when it is absent the
        percentage is derived from base vs final amount.
        """
        if not isinstance(price, dict):
            return 0

        raw = price.get("discount")
        if isinstance(raw, str) and raw.strip():
            digits = "".join(ch for ch in raw if ch.isdigit())
            if digits:
                return int(digits)
        if isinstance(raw, (int, float)):
            return abs(int(raw))

        base = _to_float((price.get("baseMoney") or {}).get("amount"))
        final = _to_float((price.get("finalMoney") or {}).get("amount"))
        if base and final and final < base:
            return int(round((base - final) / base * 100))
        return 0

    @staticmethod
    def _format_money(money: dict[str, Any] | None) -> str:
        """Format a ``finalMoney`` block when the display string is missing."""
        if not isinstance(money, dict):
            money = {}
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
