import datetime
from collections.abc import Sequence
from typing import Any

from src.models.deal import Deal
from src.services.deal_pipeline import fetch_deals
from src.services.fetch_free_games import fetch_free_games
from src.services.notification_sender import (
    send_all_time_low,
    send_free_games,
    send_wishlist_discount,
)
from src.services.price_history import get_price_history, is_all_time_low
from src.utils.config_manager import config_manager
from src.utils.logger import logger


class NotificationService:
    """Service for managing and sending various types of notifications to users"""

    def __init__(self, bot):
        self.bot = bot
        self.subscribed_users = {}  # user_id -> {channel_id, region, etc}
        self.prev_free_games = set()  # Set of game titles that were free in the last check
        self.wishlist_notified = {}  # user_id -> {game_title -> last_notified_timestamp}
        self.all_time_low_notified = set()  # Set of game IDs that have been notified for all-time low
        self.load_subscriptions()

    def load_subscriptions(self):
        """Load notification subscriptions from config"""
        try:
            subscriptions = config_manager.get_global("notification_subscriptions", {})
            self.subscribed_users = subscriptions
            logger.info(f"✅ Loaded {len(subscriptions)} notification subscriptions")
        except Exception as e:
            logger.error(f"❌ Failed to load notification subscriptions: {e}")
            self.subscribed_users = {}

    def save_subscriptions(self):
        """Save notification subscriptions to config"""
        try:
            config_manager.set_global("notification_subscriptions", self.subscribed_users)
            logger.info(f"✅ Saved {len(self.subscribed_users)} notification subscriptions")
        except Exception as e:
            logger.error(f"❌ Failed to save notification subscriptions: {e}")

    async def subscribe_user(self, user_id: str, channel_id: int, notification_type: str = "all"):
        """
        Subscribe a user to notifications

        Args:
            user_id: User ID as string
            channel_id: Channel ID to send notifications to
            notification_type: Type of notification (free, wishlist, all_time_low, or all)

        Returns:
            bool: Success status
        """
        try:
            # Get user's region preference
            region = config_manager.get_user_preference(user_id, "region", "us")

            # Initialize user if not exists
            if user_id not in self.subscribed_users:
                self.subscribed_users[user_id] = {"channel_id": channel_id, "region": region, "types": []}

            # Add notification type if not already subscribed
            if notification_type == "all":
                notification_types = ["free", "wishlist", "all_time_low"]
            else:
                notification_types = [notification_type]

            for ntype in notification_types:
                if ntype not in self.subscribed_users[user_id]["types"]:
                    self.subscribed_users[user_id]["types"].append(ntype)

            # Update channel ID
            self.subscribed_users[user_id]["channel_id"] = channel_id

            # Save subscriptions
            self.save_subscriptions()

            return True
        except Exception as e:
            logger.error(f"❌ Failed to subscribe user {user_id} to notifications: {e}")
            return False

    async def unsubscribe_user(self, user_id: str, notification_type: str = "all"):
        """
        Unsubscribe a user from notifications

        Args:
            user_id: User ID as string
            notification_type: Type of notification (free, wishlist, all_time_low, or all)

        Returns:
            bool: Success status
        """
        try:
            if user_id not in self.subscribed_users:
                return False

            if notification_type == "all":
                # Remove user completely
                del self.subscribed_users[user_id]
            else:
                # Remove specific notification type
                if notification_type in self.subscribed_users[user_id]["types"]:
                    self.subscribed_users[user_id]["types"].remove(notification_type)

                # If no notification types left, remove user
                if not self.subscribed_users[user_id]["types"]:
                    del self.subscribed_users[user_id]

            # Save subscriptions
            self.save_subscriptions()

            return True
        except Exception as e:
            logger.error(f"❌ Failed to unsubscribe user {user_id} from notifications: {e}")
            return False

    async def check_free_games(self):
        """Check for new free games and send notifications to subscribed users"""
        try:
            # Get all regions to check (unique regions from all users)
            regions = {user_data.get("region", "us") for user_data in self.subscribed_users.values()}

            for region in regions:
                # Fetch free games
                free_games = await fetch_free_games(region)

                if not free_games:
                    logger.warning(f"⚠️ No free games found for region {region}")
                    continue

                # Get set of current free game titles
                current_free_game_titles = {game.get("title", "") for game in free_games}

                # Find new free games (not in previous check)
                new_free_games = [game for game in free_games if game.get("title", "") not in self.prev_free_games]

                if new_free_games:
                    logger.info(f"✅ Found {len(new_free_games)} new free games for region {region}")

                    # Send notifications to users in this region who are subscribed to free game notifications
                    for user_id, user_data in self.subscribed_users.items():
                        if user_data.get("region") == region and "free" in user_data.get("types", []):
                            await self.send_free_games_notification(user_id, new_free_games)

                # Update previous free games set for this region
                # Only store the last 100 games to prevent unbounded growth
                self.prev_free_games = current_free_game_titles
                if len(self.prev_free_games) > 100:
                    # Convert to list, trim, and convert back to set
                    free_games_list = list(self.prev_free_games)
                    self.prev_free_games = set(free_games_list[-100:])

        except Exception as e:
            logger.error(f"❌ Error checking for free games: {e}")

    async def check_wishlist_discounts(self):
        """Check for discounts on wishlist items and send notifications"""
        try:
            # Process each user's wishlist
            for user_id, user_data in self.subscribed_users.items():
                try:
                    # Skip if not subscribed to wishlist notifications
                    if "wishlist" not in user_data.get("types", []):
                        continue

                    # Get user's wishlist
                    wishlist = self._get_user_wishlist(user_id)
                    if not wishlist:
                        logger.info(f"⚠️ User {user_id} has no wishlist or empty wishlist")
                        continue

                    region = user_data.get("region", "us")
                    logger.info(f"🔍 Checking wishlist discounts for user {user_id} with {len(wishlist)} games")

                    # Check each game in wishlist
                    for wishlist_item in wishlist:
                        try:
                            game_title = wishlist_item.get("title", "")
                            if not game_title:
                                logger.warning(f"⚠️ Found wishlist item without title for user {user_id}")
                                continue

                            game_store = wishlist_item.get("store", "").lower()

                            # Skip if already notified recently (within 7 days)
                            last_notified = self.wishlist_notified.get(user_id, {}).get(game_title, 0)
                            now = datetime.datetime.now().timestamp()

                            if now - last_notified < 7 * 24 * 60 * 60:  # 7 days in seconds
                                continue

                            # Fetch current price data
                            try:
                                deals = await fetch_deals(
                                    region, store_filter=game_store, search_term=game_title, limit=5
                                )

                                # Check for matches
                                for deal in deals:
                                    if game_title.lower() in deal.get("title", "").lower():
                                        # Check if on discount
                                        has_discount = self._has_discount(deal)

                                        if has_discount:
                                            # Send notification
                                            notification_sent = await self.send_wishlist_discount_notification(
                                                user_id, deal
                                            )

                                            if notification_sent:
                                                # Update notification timestamp
                                                if user_id not in self.wishlist_notified:
                                                    self.wishlist_notified[user_id] = {}
                                                self.wishlist_notified[user_id][game_title] = now
                                                logger.info(
                                                    f"✅ Updated notification timestamp for {game_title} for user {user_id}"
                                                )

                                            # Only notify once per game
                                            break
                            except Exception as fetch_error:
                                logger.error(f"❌ Error fetching deals for game '{game_title}': {fetch_error}")
                                continue

                        except Exception as game_error:
                            logger.error(f"❌ Error processing wishlist item for user {user_id}: {game_error}")
                            continue

                except Exception as user_error:
                    logger.error(f"❌ Error processing wishlist for user {user_id}: {user_error}")
                    continue

        except Exception as e:
            logger.error(f"❌ Error checking wishlist discounts: {str(e)}")
            import traceback

            logger.error(f"❌ Traceback: {traceback.format_exc()}")

    async def check_all_time_low_prices(self):
        """Check for games that have reached all-time low prices"""
        try:
            # Get all regions to check
            regions = {user_data.get("region", "us") for user_data in self.subscribed_users.values()}

            for region in regions:
                # Get discounted games
                deals = await fetch_deals(
                    region, discount_filter=config_manager.get_min_discount(), limit=50
                )  # the operator's threshold, not a hardcoded one

                for deal in deals:
                    game_id = f"{deal.get('title', '')}-{deal.get('store', '')}"

                    # Skip if already notified for this game
                    if game_id in self.all_time_low_notified:
                        continue

                    # Get price history
                    price_history = await get_price_history(deal.get("title", ""), deal.get("store", ""), region)

                    # Check if current price is all-time low
                    if price_history and await is_all_time_low(deal, price_history):
                        logger.info(f"✅ All-time low price detected for {deal.get('title')} in {region}")

                        # Send notifications to users in this region subscribed to all-time low notifications
                        for user_id, user_data in self.subscribed_users.items():
                            if user_data.get("region") == region and "all_time_low" in user_data.get("types", []):
                                await self.send_all_time_low_notification(user_id, deal, price_history)

                        # Mark as notified
                        self.all_time_low_notified.add(game_id)

                        # Limit the size of the notified set to prevent memory issues
                        if len(self.all_time_low_notified) > 1000:
                            # Convert to list, remove oldest entries, convert back to set
                            notified_list = list(self.all_time_low_notified)
                            self.all_time_low_notified = set(notified_list[-500:])

        except Exception as e:
            logger.error(f"❌ Error checking all-time low prices: {e}")

    async def send_free_games_notification(self, user_id: str, free_games: Sequence[dict[str, Any] | Deal]) -> None:
        """Delegate to :func:`src.services.notification_sender.send_free_games`."""
        await send_free_games(self.bot, self.subscribed_users, user_id, free_games)

    async def send_wishlist_discount_notification(self, user_id: str, deal: dict[str, Any] | Deal) -> bool:
        """Delegate to :func:`src.services.notification_sender.send_wishlist_discount`."""
        return await send_wishlist_discount(self.bot, self.subscribed_users, user_id, deal)

    async def send_all_time_low_notification(
        self, user_id: str, deal: dict[str, Any] | Deal, price_history: list[dict[str, Any]]
    ) -> None:
        """Delegate to :func:`src.services.notification_sender.send_all_time_low`."""
        await send_all_time_low(self.bot, self.subscribed_users, user_id, deal, price_history)

    def _get_user_wishlist(self, user_id: str) -> list[dict[str, Any]]:
        """Get a user's wishlist with error handling"""
        try:
            from src.services.wishlist import wishlist_manager

            return wishlist_manager.get_wishlist(user_id)
        except ImportError:
            logger.error(f"❌ Error getting wishlist for user {user_id}: Cannot import wishlist_manager")
            return []
        except Exception as e:
            logger.error(f"❌ Error getting wishlist for user {user_id}: {e}")
            return []

    def _has_discount(self, deal: dict[str, Any]) -> bool:
        """Check if a deal has a discount"""
        price_text = deal.get("price", "").lower()
        return any(["diskon" in price_text, "discount" in price_text, "%" in price_text, "off" in price_text])
