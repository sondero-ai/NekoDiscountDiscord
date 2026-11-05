"""
Epic Games Store API client for fetching game deals.

This module provides the EpicClient class for interacting with
Epic Games Store API to fetch free games and promotions, plus the promotion
classifier used to tell a live giveaway from a running sale.
"""

from typing import Any

from src.api.base_client import BaseAPIClient
from src.api.errors import StoreSchemaChanged
from src.constants.api_endpoints import EpicAPI
from src.utils.logger import log_event, logger


def _first_offer(offer_groups: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the first promo offer inside an Epic promotion block."""
    for group in offer_groups or []:
        for offer in group.get("promotionalOffers") or []:
            return offer
    return None


def _first_offer_end_date(offer_groups: list[dict[str, Any]]) -> str | None:
    """Return the end date (YYYY-MM-DD) of the first offer in an Epic promo block."""
    offer = _first_offer(offer_groups)
    if offer and offer.get("endDate"):
        return str(offer["endDate"])[:10]
    return None


def parse_epic_promotion(promotions: dict[str, Any]) -> tuple[str | None, str | None]:
    """Classify an Epic promotion block.

    Returns:
        ``("free", end_date)`` for an active 100%-off giveaway, ``("discount", end_date)``
        for an active paid promotion, ``("soon", None)`` for a promotion that has
        not started yet, ``(None, None)`` when there is no promotion.

    A promotion block alone does not mean free: Epic lists every running sale
    there, so the 0% ``discountPercentage`` is what marks a giveaway. Treating any
    promotion as free made /gratis list games that are only discounted.
    """
    if not promotions:
        return None, None

    current = promotions.get("promotionalOffers") or []
    if current:
        offer = _first_offer(current) or {}
        percentage = (offer.get("discountSetting") or {}).get("discountPercentage")
        end_date = str(offer["endDate"])[:10] if offer.get("endDate") else None
        return ("free" if percentage == 0 else "discount"), end_date

    if promotions.get("upcomingPromotionalOffers"):
        return "soon", None
    return None, None


class EpicClient(BaseAPIClient):
    """
    API client for Epic Games Store.

    Fetches free games and promotional offers from Epic Games Store.
    """

    # The store promotion feed is a US catalogue; ``region`` only changes how the
    # price string is rendered. Kept as-is during the store-adapter refactor so the
    # output stays byte-identical.
    CATALOG_COUNTRY = "US"

    store = "epic"

    def __init__(self):
        """Initialize the Epic client with Epic Games Store base URL."""
        super().__init__(base_url=EpicAPI.BASE_URL)

    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from Epic Games Store.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            **kwargs: Additional parameters (unused)

        Returns:
            List of deal dictionaries with title, store, price, etc.
        """
        url = EpicAPI.get_free_games_url(self.CATALOG_COUNTRY)
        log_event(logger, "epic_fetch_started", url=url, region=region)

        data = await self.get(full_url=url)
        # Every level is present-and-null-able: a null in the middle would make `.get` raise
        # AttributeError instead of reaching the schema guard below.
        raw_payload = data.get("data") if isinstance(data, dict) else None
        payload: dict[str, Any] = raw_payload if isinstance(raw_payload, dict) else {}
        raw_catalog = payload.get("Catalog")
        catalog: dict[str, Any] = raw_catalog if isinstance(raw_catalog, dict) else {}
        search_store = catalog.get("searchStore")
        if not isinstance(search_store, dict) or "elements" not in search_store:
            raise StoreSchemaChanged(
                store=self.store,
                detail="Catalog.searchStore.elements is missing",
                payload=list(payload)[:20],
            )

        deals: list[dict[str, Any]] = []
        for game in search_store.get("elements") or []:
            if len(deals) >= limit:
                break

            deal = self._parse_game(game, region)
            if deal:
                deals.append(deal)

        log_event(logger, "epic_fetch_ok", deals=len(deals))
        return deals

    def _parse_game(
        self,
        game: dict[str, Any],
        region: str,
    ) -> dict[str, Any] | None:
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

        promotions = game.get("promotions", {})
        promo_status, promo_end = parse_epic_promotion(promotions)
        if promo_status == "soon":
            # Not started yet: listing it would surface a game that is not free.
            return None

        price_info, discount_percent, is_discounted = self._get_price_info(game, region)
        if not is_discounted:
            return None

        is_free = price_info == "Gratis!"

        return {
            "title": title,
            "store": "Epic Games",
            "price": price_info,
            "thumbnail": self._get_thumbnail(game),
            "genres": self._get_genres(game),
            "discount_percent": discount_percent,
            "is_free": is_free,
            # The end date is data; the sentence ("Free until 18 Nov 2026" vs "Gratis sampai
            # 18 Nov 2026") is built at render time in the reader's language.
            "free_until": promo_end if is_free else None,
            "promo_until": promo_end if (promo_end and not is_free and promo_status == "discount") else None,
            "duration": "",
        }

    def _get_price_info(
        self,
        game: dict[str, Any],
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
        total_price = (game.get("price") or {}).get("totalPrice") or {}
        promo_status, _ = parse_epic_promotion(promotions)

        # Only a 0% promotion is a giveaway; any other block is a running sale.
        if promo_status == "free" or (
            total_price.get("discountPrice") == 0 and total_price.get("originalPrice", 0) > 0
        ):
            return "Gratis!", 100, True

        if total_price:
            original_price = total_price.get("originalPrice", 0)
            discount_price = total_price.get("discountPrice", original_price)

            if original_price > 0 and discount_price < original_price:
                discount_percent = int(100 - (discount_price / original_price * 100))
                if region.lower() == "id":
                    idr_price = int(discount_price / 100 * 15000)
                    price_info = f"Diskon {discount_percent}% - Rp{idr_price:,}".replace(",", ".")
                else:
                    price_info = self.format_price_by_region(discount_price / 100, region, discount_percent)
                is_discounted = True
            elif original_price > 0:
                if region.lower() == "id":
                    idr_price = int(original_price / 100 * 15000)
                    price_info = f"Rp{idr_price:,}".replace(",", ".")
                else:
                    price_info = self.format_price_by_region(original_price / 100, region)

        return price_info, discount_percent, is_discounted

    def _get_thumbnail(self, game: dict[str, Any]) -> str:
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

    def _get_genres(self, game: dict[str, Any]) -> str:
        """
        Extract genres from game tags.

        Args:
            game: Game data from API response

        Returns:
            Comma-separated genre string or 'Unknown'
        """
        tags = game.get("tags", [])
        genres = ", ".join([tag.get("name", "") for tag in tags if tag.get("name")])
        return genres if genres else "Unknown"
