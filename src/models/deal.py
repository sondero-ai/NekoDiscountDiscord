"""
Deal data model for game deals.

This module provides the Deal dataclass which represents a game deal
from any supported store (Steam, Epic Games, GOG). It includes methods
for serialization and deserialization to/from dictionaries.

Example:
    >>> from src.models.deal import Deal
    >>> from datetime import datetime
    >>>
    >>> # Create a deal
    >>> deal = Deal(
    ...     title="Cyberpunk 2077",
    ...     store="Steam",
    ...     price="$29.99",
    ...     discount_percent=50,
    ...     thumbnail="https://example.com/image.jpg",
    ...     genres="RPG, Action",
    ...     is_free=False,
    ...     is_all_time_low=True
    ... )
    >>>
    >>> # Access store-specific properties
    >>> print(deal.store_icon)  # 🎮
    >>> print(deal.store_color)  # [0, 170, 255]
    >>>
    >>> # Serialize to dictionary
    >>> data = deal.to_dict()
    >>>
    >>> # Deserialize from dictionary
    >>> deal_restored = Deal.from_dict(data)
"""
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime


@dataclass
class Deal:
    """
    Represents a game deal from any store.

    This dataclass holds all information about a game deal including
    pricing, discount information, and metadata. It provides methods
    for serialization to/from dictionaries for storage and transmission.

    Attributes:
        title: The name of the game.
        store: The store name (e.g., "Steam", "Epic Games", "GOG").
        price: Formatted price string (e.g., "$29.99" or "Rp450.000").
        discount_percent: Discount percentage (0-100). Default is 0.
        thumbnail: URL to the game's thumbnail image. Default is empty.
        genres: Comma-separated genre string. Default is "Unknown".
        duration: Deal duration info (e.g., "Ends in 2 days"). Default is empty.
        app_id: Store-specific game ID. Default is None.
        region: Price region code (e.g., "us", "id"). Default is "us".
        is_free: Whether the game is currently free. Default is False.
        is_all_time_low: Whether this is the lowest price ever. Default is False.
        fetched_at: Timestamp when the deal was fetched. Default is now.

    Properties:
        store_icon: Returns the emoji for the store.
        store_color: Returns the RGB color list for the store.

    Methods:
        to_dict(): Convert the deal to a dictionary for serialization.
        from_dict(data): Create a Deal instance from a dictionary.
    """
    title: str
    store: str
    price: str
    discount_percent: int = 0
    thumbnail: str = ""
    genres: str = "Unknown"
    duration: str = ""
    app_id: Optional[str] = None
    region: str = "us"
    is_free: bool = False
    is_all_time_low: bool = False
    fetched_at: datetime = field(default_factory=datetime.now)

    @property
    def store_icon(self) -> str:
        """
        Get the emoji icon for this deal's store.

        Returns:
            str: The emoji representing the store (e.g., "🎮" for Steam).
        """
        from src.constants.emojis import Emojis
        return Emojis.get_store_emoji(self.store)

    @property
    def store_color(self) -> List[int]:
        """
        Get the RGB color for this deal's store.

        Returns:
            List[int]: RGB color as [R, G, B] list (e.g., [0, 170, 255] for Steam).
        """
        store_colors = {
            "steam": [0, 170, 255],
            "epic games": [66, 70, 77],
            "gog": [133, 20, 143],
        }
        return store_colors.get(self.store.lower(), [114, 137, 218])

    def to_dict(self) -> dict:
        """
        Convert the deal to a dictionary for serialization.

        This method converts all fields to JSON-serializable types,
        including converting datetime to ISO format string.

        Returns:
            dict: Dictionary representation of the deal.
        """
        return {
            "title": self.title,
            "store": self.store,
            "price": self.price,
            "discount_percent": self.discount_percent,
            "thumbnail": self.thumbnail,
            "genres": self.genres,
            "duration": self.duration,
            "app_id": self.app_id,
            "region": self.region,
            "is_free": self.is_free,
            "is_all_time_low": self.is_all_time_low,
            "fetched_at": self.fetched_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Deal":
        """
        Create a Deal instance from a dictionary.

        This method handles type conversion, including parsing ISO format
        datetime strings back to datetime objects.

        Args:
            data: Dictionary containing deal data.

        Returns:
            Deal: A new Deal instance populated with the dictionary data.
        """
        fetched_at = data.get("fetched_at")
        if isinstance(fetched_at, str):
            fetched_at = datetime.fromisoformat(fetched_at)
        elif fetched_at is None:
            fetched_at = datetime.now()

        return cls(
            title=data.get("title", "Unknown"),
            store=data.get("store", "Unknown"),
            price=data.get("price", ""),
            discount_percent=data.get("discount_percent", 0),
            thumbnail=data.get("thumbnail", ""),
            genres=data.get("genres", "Unknown"),
            duration=data.get("duration", ""),
            app_id=data.get("app_id"),
            region=data.get("region", "us"),
            is_free=data.get("is_free", False),
            is_all_time_low=data.get("is_all_time_low", False),
            fetched_at=fetched_at,
        )
