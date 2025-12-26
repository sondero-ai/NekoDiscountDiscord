"""
Data models for Neko Discount Discord Bot.

This module contains all data models with type hints for structured data.
Models use Python dataclasses for clean, type-safe data structures with
built-in serialization support via to_dict() and from_dict() methods.

Available Models:
    - Deal: Represents a game deal from any store (Steam, Epic, GOG)
    - WishlistItem: Represents a game in a user's wishlist

Example Usage:
    >>> from src.models import Deal, WishlistItem
    >>>
    >>> # Create a deal
    >>> deal = Deal(
    ...     title="Cyberpunk 2077",
    ...     store="Steam",
    ...     price="$29.99",
    ...     discount_percent=50
    ... )
    >>>
    >>> # Serialize to dict
    >>> data = deal.to_dict()
    >>>
    >>> # Deserialize from dict
    >>> deal_copy = Deal.from_dict(data)
"""

from src.models.deal import Deal
from src.models.wishlist_item import WishlistItem

__all__ = ["Deal", "WishlistItem"]
