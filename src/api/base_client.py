"""
Base API client with common functionality.

This module provides the BaseAPIClient class which implements common
functionality for all API clients including retry logic, error handling,
and timeout management.
"""
import asyncio
import aiohttp
from typing import Optional, Dict, Any, List
from abc import ABC, abstractmethod

from src.utils.logger import logger
from src.constants.api_endpoints import (
    API_TIMEOUT_SECONDS,
    API_RETRY_COUNT,
    API_RETRY_DELAY_SECONDS,
)


class BaseAPIClient(ABC):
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
        params: Optional[Dict[str, Any]] = None,
        full_url: Optional[str] = None,
    ) -> Optional[Dict]:
        """
        Make GET request with error handling and retry logic.

        Args:
            endpoint: API endpoint to append to base_url
            params: Query parameters for the request
            full_url: Optional full URL to use instead of base_url + endpoint

        Returns:
            JSON response as dictionary, or None if request failed
        """
        url = full_url if full_url else f"{self.base_url}{endpoint}"

        for attempt in range(self.retry_count):
            try:
                async with aiohttp.ClientSession(timeout=self.timeout) as session:
                    async with session.get(url, params=params) as response:
                        if response.status == 200:
                            return await response.json()
                        else:
                            logger.warning(
                                f"API returned status {response.status} for {url}"
                            )
                            # Don't retry on client errors (4xx)
                            if 400 <= response.status < 500:
                                return None

            except aiohttp.ClientError as e:
                logger.error(
                    f"API request failed (attempt {attempt + 1}/{self.retry_count}): {e}"
                )
            except asyncio.TimeoutError:
                logger.error(
                    f"API request timed out (attempt {attempt + 1}/{self.retry_count}): {url}"
                )
            except Exception as e:
                logger.error(f"Unexpected error in API request: {e}")

            # Wait before retrying with exponential backoff
            if attempt < self.retry_count - 1:
                delay = self.retry_delay * (2 ** attempt)
                await asyncio.sleep(delay)

        return None

    @abstractmethod
    async def fetch_deals(
        self,
        region: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> List[Dict[str, Any]]:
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
                price = float(price.replace(',', '.'))

            # Format based on region
            if region.lower() == 'id':
                # Indonesian Rupiah (approximate conversion rate)
                idr_price = int(price * 15000)
                formatted = f"Rp{idr_price:,}".replace(',', '.')
                if discount_percent > 0:
                    return f"Diskon {discount_percent}% - {formatted}"
                return formatted

            elif region.lower() in ['jp', 'jpy']:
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
