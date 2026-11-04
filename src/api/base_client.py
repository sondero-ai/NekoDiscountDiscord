"""
Base API client with common functionality.

This module provides the BaseAPIClient class which implements common
functionality for all API clients including retry logic, error handling,
and timeout management.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Any

import aiohttp

from src.api.errors import StoreError, StoreRateLimited
from src.constants.api_endpoints import (
    API_RETRY_COUNT,
    API_RETRY_DELAY_SECONDS,
    API_TIMEOUT_SECONDS,
)
from src.utils.logger import log_event, logger


def _parse_retry_after(response: Any) -> float | None:
    """Read a ``Retry-After`` header defensively; it may be missing or non-numeric."""
    headers = getattr(response, "headers", None) or {}
    try:
        value = headers.get("Retry-After")
    except AttributeError:
        return None
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class BaseAPIClient(ABC):
    #: Short store name used in log events and error messages.
    store: str = "unknown"

    """
    Base class for API clients.

    Provides common functionality for making HTTP requests with:
    - Configurable timeout
    - Automatic retry logic with exponential backoff
    - Error handling and logging

    Attributes:
        base_url: The base URL for the API
        timeout: aiohttp ClientTimeout configuration
        retry_count: Number of retry attempts for failed requests
        retry_delay: Base delay between retries (uses exponential backoff)
    """

    def __init__(
        self,
        base_url: str,
        timeout: int = API_TIMEOUT_SECONDS,
        retry_count: int = API_RETRY_COUNT,
        retry_delay: float = API_RETRY_DELAY_SECONDS,
    ):
        """
        Initialize the API client.

        Args:
            base_url: The base URL for the API
            timeout: Request timeout in seconds
            retry_count: Number of retry attempts
            retry_delay: Base delay between retries in seconds
        """
        self.base_url = base_url
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.retry_count = retry_count
        self.retry_delay = retry_delay

    async def get(
        self,
        endpoint: str = "",
        params: dict[str, Any] | None = None,
        full_url: str | None = None,
    ) -> dict:
        """Make a GET request and return the decoded JSON body.

        Raises:
            StoreRateLimited: the store answered 429.
            StoreError: any other non-200 answer, or the attempts ran out.
        """
        url = full_url if full_url else f"{self.base_url}{endpoint}"
        status: int | None = None

        for attempt in range(self.retry_count):
            try:
                async with (
                    aiohttp.ClientSession(timeout=self.timeout) as session,
                    session.get(url, params=params) as response,
                ):
                    if response.status == 200:
                        return await response.json()

                    status = response.status
                    if response.status == 429:
                        retry_after = _parse_retry_after(response)
                        log_event(logger, f"{self.store}_rate_limited", url=url, retry_after=retry_after)
                        raise StoreRateLimited(
                            store=self.store,
                            detail="store asked us to slow down",
                            status=response.status,
                            retry_after=retry_after,
                        )
                    if 400 <= response.status < 500:
                        # Our request is wrong: retrying it only wastes the store's time.
                        raise StoreError(store=self.store, detail="request rejected", status=response.status)

                    logger.warning(f"API returned status {response.status} for {url} (attempt {attempt + 1})")

            except StoreError:
                raise
            except aiohttp.ClientError as e:
                logger.warning(f"API request failed (attempt {attempt + 1}/{self.retry_count}): {e}")
            except TimeoutError:
                logger.warning(f"API request timed out (attempt {attempt + 1}/{self.retry_count}): {url}")

            if attempt < self.retry_count - 1:
                delay = self.retry_delay * (2**attempt)
                await asyncio.sleep(delay)

        raise StoreError(
            store=self.store,
            detail=f"no usable answer after {self.retry_count} attempts",
            status=status,
        )

    @abstractmethod
    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Fetch deals from the store.

        This method must be implemented by subclasses.

        Args:
            region: Region code for pricing (e.g., 'us', 'id')
            limit: Maximum number of deals to return
            **kwargs: Additional store-specific parameters

        Returns:
            List of deal dictionaries
        """
        pass

    def format_price_by_region(
        self,
        price: float,
        region: str,
        discount_percent: int = 0,
    ) -> str:
        """
        Format price according to region currency.

        Args:
            price: The price value in USD
            region: The region code (e.g., 'us', 'id', 'jp')
            discount_percent: Optional discount percentage to display

        Returns:
            Formatted price string with appropriate currency symbol
        """
        try:
            # Convert to float if string with decimal
            if isinstance(price, str):
                price = float(price.replace(",", "."))

            # Format based on region
            if region.lower() == "id":
                # Indonesian Rupiah (approximate conversion rate)
                idr_price = int(price * 15000)
                formatted = f"Rp{idr_price:,}".replace(",", ".")
                if discount_percent > 0:
                    return f"Diskon {discount_percent}% - {formatted}"
                return formatted

            elif region.lower() in ["jp", "jpy"]:
                # Japanese Yen
                jpy_price = int(price * 140)
                formatted = f"¥{jpy_price:,}"
                if discount_percent > 0:
                    return f"Diskon {discount_percent}% - {formatted}"
                return formatted

            else:
                # Default to USD
                formatted = f"${price:,.2f}"
                if discount_percent > 0:
                    return f"Diskon {discount_percent}% - {formatted}"
                return formatted

        except (ValueError, TypeError) as e:
            logger.warning(f"Error formatting price: {e}")
            return f"${price}" if isinstance(price, (int, float)) else str(price)
