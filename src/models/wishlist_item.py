"""
Wishlist item data model.

This module provides the WishlistItem dataclass which represents a game
in a user's wishlist. It includes tracking for notifications and
serialization methods for persistence.

Example:
    >>> from src.models.wishlist_item import WishlistItem
    >>> from datetime import datetime
    >>>
    >>> # Create a wishlist item
    >>> item = WishlistItem(
    ...     title="Elden Ring",
    ...     notify=True,
    ...     store="Steam"
    ... )
    >>>
    >>> # Serialize to dictionary
    >>> data = item.to_dict()
    >>>
    >>> # Deserialize from dictionary
    >>> item_restored = WishlistItem.from_dict(data)
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class WishlistItem:
    """
    Represents a game in a user's wishlist.

    This dataclass holds information about a wishlisted game including
    notification preferences and tracking data. It provides methods
    for serialization to/from dictionaries for storage.

    Attributes:
        title: The name of the game.
        added_at: When the game was added to the wishlist. Default is now.
        notify: Whether to send notifications for this game. Default is True.
        notified: Whether the user has been notified about a deal. Default is False.
        notified_at: When the last notification was sent. Default is None.
        last_checked: When the game was last checked for deals. Default is None.
        store: Preferred store for this game. Default is empty string.

    Methods:
        to_dict(): Convert the item to a dictionary for serialization.
        from_dict(data): Create a WishlistItem instance from a dictionary.
    """
    title: str
    added_at: datetime = field(default_factory=datetime.now)
    notify: bool = True
    notified: bool = False
    notified_at: Optional[datetime] = None
    last_checked: Optional[datetime] = None
    store: str = ""

    def to_dict(self) -> dict:
        """
        Convert the wishlist item to a dictionary for serialization.

        This method converts all fields to JSON-serializable types,
        including converting datetime objects to ISO format strings.

        Returns:
            dict: Dictionary representation of the wishlist item.
        """
        return {
            "title": self.title,
            "added_at": self.added_at.isoformat(),
            "notify": self.notify,
            "notified": self.notified,
            "notified_at": self.notified_at.isoformat() if self.notified_at else None,
            "last_checked": self.last_checked.isoformat() if self.last_checked else None,
            "store": self.store,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WishlistItem":
        """
        Create a WishlistItem instance from a dictionary.

        This method handles type conversion, including parsing ISO format
        datetime strings back to datetime objects.

        Args:
            data: Dictionary containing wishlist item data.

        Returns:
            WishlistItem: A new WishlistItem instance populated with the dictionary data.
        """
        return cls(
            title=data.get("title", ""),
            added_at=datetime.fromisoformat(data["added_at"]) if data.get("added_at") else datetime.now(),
            notify=data.get("notify", True),
            notified=data.get("notified", False),
            notified_at=datetime.fromisoformat(data["notified_at"]) if data.get("notified_at") else None,
            last_checked=datetime.fromisoformat(data["last_checked"]) if data.get("last_checked") else None,
            store=data.get("store", ""),
        )
