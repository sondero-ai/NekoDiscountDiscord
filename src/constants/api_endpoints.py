"""
API endpoint constants for all external services.

This module contains all API URLs and configurations for Steam, Epic Games,
GOG, and other external services used by the bot. Each store has its own
dataclass with the base URL and endpoint paths, plus helper methods for
constructing full URLs with parameters.

Classes:
    SteamAPI: Steam Store API endpoints
    SteamSpyAPI: SteamSpy API endpoints for game statistics
    EpicAPI: Epic Games Store API endpoints
    GogAPI: GOG Store API endpoints

Constants:
    API_TIMEOUT_SECONDS: Default timeout for API requests (30 seconds)
    API_RETRY_COUNT: Number of retry attempts for failed requests (3)
    API_RETRY_DELAY_SECONDS: Base delay between retries (1.0 seconds)
    DEFAULT_THUMBNAIL_URL: Placeholder image URL for missing thumbnails

Example Usage:
    >>> from src.constants.api_endpoints import SteamAPI, EpicAPI
    >>>
    >>> # Get Steam featured URL for US region
    >>> url = SteamAPI.get_featured_url("us")
    >>> # "https://store.steampowered.com/api/featuredcategories?cc=us"
    >>>
    >>> # Get Epic free games URL
    >>> url = EpicAPI.get_free_games_url("US")
    >>> # "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?country=US"
"""

from dataclasses import dataclass
from urllib.parse import urlencode

# Region code -> (countryCode, currencyCode) for the GOG catalog API.
GOG_REGION_MAP: dict[str, tuple[str, str]] = {
    "us": ("US", "USD"),
    "id": ("ID", "IDR"),
    "gb": ("GB", "GBP"),
    "uk": ("GB", "GBP"),
    "de": ("DE", "EUR"),
    "fr": ("FR", "EUR"),
    "jp": ("JP", "JPY"),
    "sg": ("SG", "SGD"),
    "br": ("BR", "BRL"),
}


@dataclass(frozen=True)
class SteamAPI:
    """
    Steam Store API endpoints.

    Provides URLs for accessing Steam Store API including featured
    categories and app details endpoints.

    Attributes:
        BASE_URL: Base URL for Steam Store API
        FEATURED_CATEGORIES: Endpoint for featured game categories
        APP_DETAILS: Endpoint for individual app details
    """

    BASE_URL: str = "https://store.steampowered.com/api"
    FEATURED_CATEGORIES: str = "/featuredcategories"
    APP_DETAILS: str = "/appdetails"

    @classmethod
    def get_featured_url(cls, region: str = "us") -> str:
        """
        Get the featured categories URL with region parameter.

        Args:
            region: Two-letter region code (e.g., "us", "id", "jp")

        Returns:
            Full URL for featured categories API endpoint
        """
        return f"{cls.BASE_URL}{cls.FEATURED_CATEGORIES}?cc={region}"

    @classmethod
    def get_app_details_url(cls, app_id: str, region: str = "us") -> str:
        """
        Get the app details URL for a specific game.

        Args:
            app_id: Steam app ID
            region: Two-letter region code for pricing

        Returns:
            Full URL for app details API endpoint
        """
        return f"{cls.BASE_URL}{cls.APP_DETAILS}?appids={app_id}&cc={region}"


@dataclass(frozen=True)
class SteamSpyAPI:
    """
    SteamSpy API endpoints for game statistics.

    SteamSpy provides additional game statistics and popularity data
    that isn't available through the official Steam API.

    Attributes:
        BASE_URL: Base URL for SteamSpy API
    """

    BASE_URL: str = "https://steamspy.com/api.php"

    @classmethod
    def get_request_url(cls, request_type: str) -> str:
        """
        Get the SteamSpy API URL for a specific request type.

        Args:
            request_type: Type of request (e.g., "top100in2weeks", "all")

        Returns:
            Full URL for SteamSpy API endpoint
        """
        return f"{cls.BASE_URL}?request={request_type}"


@dataclass(frozen=True)
class EpicAPI:
    """
    Epic Games Store API endpoints.

    Provides URLs for accessing Epic Games Store API including
    free games promotions endpoint.

    Attributes:
        BASE_URL: Base URL for Epic Games Store API
        FREE_GAMES: Endpoint for free games promotions
    """

    BASE_URL: str = "https://store-site-backend-static.ak.epicgames.com"
    FREE_GAMES: str = "/freeGamesPromotions"

    @classmethod
    def get_free_games_url(cls, country: str = "US") -> str:
        """
        Get the free games promotions URL.

        Args:
            country: Two-letter country code (uppercase, e.g., "US", "ID")

        Returns:
            Full URL for free games promotions API endpoint
        """
        return f"{cls.BASE_URL}{cls.FREE_GAMES}?country={country}"


@dataclass(frozen=True)
class GogAPI:
    """
    GOG Store catalog endpoints.

    The legacy `www.gog.com/games/ajax/filtered` endpoint answers HTTP 400 and
    is no longer used; the public catalog API replaces it.

    Attributes:
        BASE_URL: Base URL for the GOG catalog API
        CATALOG: Path of the catalog search endpoint
    """

    BASE_URL: str = "https://catalog.gog.com"
    CATALOG: str = "/v1/catalog"

    @classmethod
    def _query(cls, region: str, limit: int, sort: str, **extra: object) -> str:
        """Build the catalog query string for a region and sort order."""
        country, currency = GOG_REGION_MAP.get(region.lower(), GOG_REGION_MAP["us"])
        params: dict[str, object] = {
            "limit": limit,
            "price": "discounted",
            "productType": "in:game",
            "countryCode": country,
            "locale": "en-US",
            "currencyCode": currency,
            "sortBy": sort,
        }
        params.update(extra)
        return urlencode(params)

    @classmethod
    def get_discounted_games_url(cls, region: str = "us", limit: int = 20, sort: str = "popularity") -> str:
        """
        Get the URL for discounted games.

        Args:
            region: Price region code (e.g. 'us', 'id')
            limit: Maximum number of products per page
            sort: Catalog sort key (e.g. 'popularity', 'discount')

        Returns:
            Full URL for the discounted games catalog endpoint
        """
        return f"{cls.BASE_URL}{cls.CATALOG}?{cls._query(region, limit, sort)}"

    @classmethod
    def get_filtered_games_url(
        cls, region: str = "us", limit: int = 20, sort: str = "popularity", **params: object
    ) -> str:
        """
        Get the URL for filtered games with custom parameters.

        Args:
            region: Price region code
            limit: Maximum number of products per page
            sort: Catalog sort key
            **params: Extra catalog query parameters (e.g. genres='rpg')

        Returns:
            Full URL with query parameters
        """
        return f"{cls.BASE_URL}{cls.CATALOG}?{cls._query(region, limit, sort, **params)}"


# Timeout configurations
API_TIMEOUT_SECONDS: int = 30
"""Default timeout for API requests in seconds."""

API_RETRY_COUNT: int = 3
"""Number of retry attempts for failed API requests."""

API_RETRY_DELAY_SECONDS: float = 1.0
"""Base delay between retry attempts in seconds (uses exponential backoff)."""

# Default placeholder image
DEFAULT_THUMBNAIL_URL: str = "https://i.imgur.com/placeholder.png"
"""Placeholder image URL for games without thumbnails."""
