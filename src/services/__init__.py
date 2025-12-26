"""
Services module for Neko Discount Discord Bot.

This module provides business logic services including deal fetching,
wishlist management, notifications, and scheduling.
"""

from src.services.fetch_deals import fetch_deals, fetch_steam_deals, fetch_epic_deals, fetch_gog_deals
from src.services.wishlist import WishlistManager, wishlist_manager
from src.services.notification_service import NotificationService, setup as setup_notifications

__all__ = [
    # Deal fetching
    "fetch_deals",
    "fetch_steam_deals",
    "fetch_epic_deals",
    "fetch_gog_deals",
    # Wishlist
    "WishlistManager",
    "wishlist_manager",
    # Notifications
    "NotificationService",
    "setup_notifications",
]
