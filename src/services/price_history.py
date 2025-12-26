import json
import os
import datetime
from typing import Dict, List, Any
from src.utils.logger import logger

# File to store price history data
PRICE_HISTORY_FILE = "data/price_history.json"

class PriceHistoryManager:
    """Manager for tracking and analyzing price history of games"""

    def __init__(self):
        self.price_history = {}  # {region: {store: {game_title: [{price, date, discount}]}}}
        self.load_price_history()

    def load_price_history(self):
        """Load price history from file"""
        try:
            if os.path.exists(PRICE_HISTORY_FILE):
                with open(PRICE_HISTORY_FILE, 'r', encoding='utf-8') as f:
                    self.price_history = json.load(f)
                logger.info(f"✅ Loaded price history for {len(self.price_history)} regions")
            else:
                # Create directory if it doesn't exist
                os.makedirs(os.path.dirname(PRICE_HISTORY_FILE), exist_ok=True)
                self.price_history = {}
                logger.info("⚠️ No price history file found, starting with empty history")
        except Exception as e:
            logger.error(f"❌ Error loading price history: {e}")
            self.price_history = {}

    def save_price_history(self):
        """Save price history to file"""
        try:
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(PRICE_HISTORY_FILE), exist_ok=True)

            with open(PRICE_HISTORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.price_history, f, ensure_ascii=False, indent=2)
            logger.info("✅ Saved price history")
        except Exception as e:
            logger.error(f"❌ Error saving price history: {e}")

    def add_price_point(self, game_title: str, store: str, region: str, price_data: Dict[str, Any]):
        """
        Add a price point to the history

        Args:
            game_title: Name of the game
            store: Store name (steam, epic, gog)
            region: Price region (us, id, etc)
            price_data: Dictionary with price information
        """
        try:
            # Initialize nested dictionaries if they don't exist
            if region not in self.price_history:
                self.price_history[region] = {}

            if store not in self.price_history[region]:
                self.price_history[region][store] = {}

            if game_title not in self.price_history[region][store]:
                self.price_history[region][store][game_title] = []

            # Extract price information
            price_value = self._extract_price_value(price_data.get("price", ""))
            discount = self._extract_discount_percentage(price_data.get("price", ""))

            # Create price point entry
            price_point = {
                "price": price_value,
                "date": datetime.datetime.now().isoformat(),
                "discount": discount,
                "currency": price_data.get("currency", "USD"),
                "is_free": self._is_free(price_data.get("price", ""))
            }

            # Add to history
            self.price_history[region][store][game_title].append(price_point)

            # Limit history to last 50 entries to prevent unbounded growth
            if len(self.price_history[region][store][game_title]) > 50:
                self.price_history[region][store][game_title] = self.price_history[region][store][game_title][-50:]

            # Save price history
            if len(self.price_history[region][store][game_title]) % 10 == 0:
                self.save_price_history()

            return True
        except Exception as e:
            logger.error(f"❌ Error adding price point for {game_title}: {e}")
            return False

    def get_price_history(self, game_title: str, store: str, region: str) -> List[Dict[str, Any]]:
        """
        Get price history for a game

        Args:
            game_title: Name of the game
            store: Store name (steam, epic, gog)
            region: Price region (us, id, etc)

        Returns:
            List of price point dictionaries, or empty list if not found
        """
        try:
            if (region in self.price_history and
                store in self.price_history[region] and
                game_title in self.price_history[region][store]):
                return self.price_history[region][store][game_title]
            return []
        except Exception as e:
            logger.error(f"❌ Error getting price history for {game_title}: {e}")
            return []

    def is_all_time_low(self, game_title: str, store: str, region: str, current_price: float) -> bool:
        """
        Check if the current price is the all-time low price for the game

        Args:
            game_title: Name of the game
            store: Store name
            region: Price region
            current_price: Current price to compare

        Returns:
            True if current price is all-time low, False otherwise
        """
        try:
            price_history = self.get_price_history(game_title, store, region)

            if not price_history:
                # If no history, this is technically the lowest price we've seen
                return True

            # Check if current price is lower than any previous price
            for price_point in price_history:
                # Skip free games
                if price_point.get("is_free", False):
                    continue

                if price_point.get("price", float('inf')) <= current_price:
                    # Found a previous price that is lower or equal
                    return False

            # If we get here, current price is lower than all previous prices
            return True
        except Exception as e:
            logger.error(f"❌ Error checking all-time low for {game_title}: {e}")
            return False

    def _extract_price_value(self, price_text: str) -> float:
        """Extract numeric price value from price text"""
        try:
            # Handle different price formats
            if not price_text or price_text.lower() in ["free", "gratis", "0"]:
                return 0.0

            # Try to extract numeric part
            import re

            # First, look for currency values with dot or comma as decimal separator
            # Examples: $19.99, 19,99€, Rp 299.000, etc.
            matches = re.findall(r'[\d.,]+', price_text)
            if matches:
                # Get the first match and clean it up
                price_str = matches[0]
                # Replace comma with dot for consistent decimal handling
                price_str = price_str.replace(',', '.')
                return float(price_str)

            return 0.0
        except Exception:
            return 0.0

    def _extract_discount_percentage(self, price_text: str) -> int:
        """Extract discount percentage from price text"""
        try:
            if not price_text:
                return 0

            # Look for discount patterns like "25% OFF", "-25%", "Diskon 25%"
            import re
            matches = re.findall(r'(\d+)%', price_text)
            if matches:
                return int(matches[0])

            return 0
        except Exception:
            return 0

    def _is_free(self, price_text: str) -> bool:
        """Check if price text indicates the game is free"""
        if not price_text:
            return False

        price_lower = price_text.lower()
        return any(["free" in price_lower,
                   "gratis" in price_lower,
                   "0" == price_text.strip(),
                   "100% off" in price_lower])

# Global instance
price_history_manager = PriceHistoryManager()

async def add_price_point(deal: Dict[str, Any], region: str) -> bool:
    """
    Add a price point for a game deal

    Args:
        deal: Game deal data
        region: Price region

    Returns:
        Success status
    """
    if not deal or "title" not in deal or "store" not in deal:
        return False

    return price_history_manager.add_price_point(
        deal["title"],
        deal["store"].lower(),
        region.lower(),
        deal
    )

async def get_price_history(game_title: str, store: str, region: str) -> List[Dict[str, Any]]:
    """
    Get price history for a game

    Args:
        game_title: Name of the game
        store: Store name
        region: Price region

    Returns:
        List of price points
    """
    return price_history_manager.get_price_history(game_title, store.lower(), region.lower())

async def is_all_time_low(deal: Dict[str, Any], price_history: List[Dict[str, Any]] = None) -> bool:
    """
    Check if a deal is at an all-time low price

    Args:
        deal: Game deal data
        price_history: Optional pre-fetched price history

    Returns:
        True if all-time low, False otherwise
    """
    if not deal or "title" not in deal or "store" not in deal:
        return False

    game_title = deal["title"]
    store = deal["store"].lower()
    region = deal.get("region", "us").lower()

    # Extract current price
    current_price = price_history_manager._extract_price_value(deal.get("price", ""))

    # Skip free games
    if price_history_manager._is_free(deal.get("price", "")):
        return False

    # If price history provided, use it
    if price_history:
        # Check if current price is lower than any previous price
        for price_point in price_history:
            # Skip free games
            if price_point.get("is_free", False):
                continue

            if price_point.get("price", float('inf')) <= current_price:
                # Found a previous price that is lower or equal
                return False

        # If we get here, current price is lower than all previous prices
        return True

    # Otherwise, use the manager's method
    return price_history_manager.is_all_time_low(game_title, store, region, current_price)
