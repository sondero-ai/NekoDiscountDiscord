"""
Services module for Neko Discount Discord Bot.

This module provides business logic services including deal fetching,
wishlist management, notifications, and scheduling.
"""

from src.services.deal_pipeline import fetch_deals, fetch_epic_deals, fetch_gog_deals, fetch_steam_deals
from src.services.notification_scheduler import start_notification_service
from src.services.notification_service import NotificationService
from src.services.wishlist import WishlistManager, wishlist_manager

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
    "start_notification_service",
]
