import json
import os
from datetime import datetime
from src.utils.logger import logger

class WishlistManager:
    def __init__(self, wishlist_file='wishlists.json'):
        self.wishlists = {}
        self.wishlist_file = wishlist_file
        self.load_wishlists()

    def load_wishlists(self):
        """Load wishlists from JSON file"""
        try:
            if os.path.exists(self.wishlist_file):
                with open(self.wishlist_file, 'r') as f:
                    self.wishlists = json.load(f)
                logger.info(f"✅ Berhasil memuat {len(self.wishlists)} wishlist dari file {self.wishlist_file}")
            else:
                logger.info(f"📝 File wishlist {self.wishlist_file} belum ada, akan dibuat saat ada data baru")
        except Exception as e:
            logger.error(f"❌ Error saat memuat wishlist: {e}")
            self.wishlists = {}

    def save_wishlists(self):
        """Save wishlists to JSON file"""
        try:
            with open(self.wishlist_file, 'w') as f:
                json.dump(self.wishlists, f, indent=4)
            logger.info(f"✅ Berhasil menyimpan {len(self.wishlists)} wishlist ke file {self.wishlist_file}")
        except Exception as e:
            logger.error(f"❌ Error saat menyimpan wishlist: {e}")

    def add_game(self, user_id, game):
        """
        Add a game to user's wishlist

        Args:
            user_id (str): User Discord ID
            game (dict): Game info dict with at least 'title' key

        Returns:
            bool: True if added, False if already exists
        """
        if user_id not in self.wishlists:
            self.wishlists[user_id] = []

        # Ensure required fields exist
        if 'title' not in game:
            return False

        # Add missing fields if not provided
        if 'added_at' not in game:
            game['added_at'] = datetime.now().isoformat()
        if 'notify' not in game:
            game['notify'] = True  # Default to notify enabled

        # Check if game already exists
        if any(g['title'].lower() == game['title'].lower() for g in self.wishlists[user_id]):
            return False

        self.wishlists[user_id].append(game)
        self.save_wishlists()
        logger.info(f"✅ Game '{game['title']}' ditambahkan ke wishlist user {user_id}")
        return True

    def remove_game(self, user_id, game_title):
        """
        Remove a game from user's wishlist

        Args:
            user_id (str): User Discord ID
            game_title (str): Game title to remove

        Returns:
            bool: True if removed, False if not found
        """
        if user_id not in self.wishlists:
            return False

        initial_length = len(self.wishlists[user_id])
        self.wishlists[user_id] = [g for g in self.wishlists[user_id]
                                 if g['title'].lower() != game_title.lower()]

        if len(self.wishlists[user_id]) < initial_length:
            self.save_wishlists()
            logger.info(f"✅ Game '{game_title}' dihapus dari wishlist user {user_id}")
            return True
        return False

    def update_notify_status(self, user_id, game_title, notify):
        """
        Update notification status for a game in user's wishlist

        Args:
            user_id (str): User Discord ID
            game_title (str): Game title to update
            notify (bool): Whether to notify user about deals

        Returns:
            bool: True if updated, False if not found
        """
        if user_id not in self.wishlists:
            return False

        for game in self.wishlists[user_id]:
            if game['title'].lower() == game_title.lower():
                game['notify'] = notify
                self.save_wishlists()
                logger.info(f"✅ Notifikasi untuk game '{game_title}' diubah ke {notify} untuk user {user_id}")
                return True

        return False

    def get_wishlist(self, user_id):
        """
        Get user's wishlist

        Args:
            user_id (str): User Discord ID

        Returns:
            list: List of game dictionaries
        """
        return self.wishlists.get(user_id, [])

    def clear_wishlist(self, user_id):
        """
        Clear all games from user's wishlist

        Args:
            user_id (str): User Discord ID

        Returns:
            int: Number of games removed
        """
        if user_id not in self.wishlists:
            return 0

        count = len(self.wishlists[user_id])
        if count > 0:
            self.wishlists[user_id] = []
            self.save_wishlists()
            logger.info(f"✅ Wishlist untuk user {user_id} dibersihkan ({count} game dihapus)")

        return count

    def get_users_to_notify(self, game_title):
        """
        Get list of user IDs that have a specific game in their wishlist with notifications enabled

        Args:
            game_title (str): Game title to check

        Returns:
            list: List of user IDs to notify
        """
        users_to_notify = []
        game_title_lower = game_title.lower()

        for user_id, wishlist in self.wishlists.items():
            for game in wishlist:
                if (game_title_lower in game['title'].lower() and
                    game.get('notify', True) and  # Check if notifications are enabled
                    not game.get('notified', False)):  # Check if notification already sent
                    users_to_notify.append(user_id)
                    break  # Only notify once per user

        return users_to_notify

    def mark_as_notified(self, user_id, game_title):
        """
        Mark a game as notified for a user

        Args:
            user_id (str): User Discord ID
            game_title (str): Game title to mark

        Returns:
            bool: True if marked, False if not found
        """
        if user_id not in self.wishlists:
            return False

        for game in self.wishlists[user_id]:
            if game_title.lower() in game['title'].lower():
                game['notified'] = True
                game['notified_at'] = datetime.now().isoformat()
                self.save_wishlists()
                logger.info(f"✅ Game '{game_title}' ditandai sebagai telah dinotifikasi untuk user {user_id}")
                return True

        return False

    def check_deals_against_wishlists(self, deals):
        """
        Check deals against all wishlists and return matching games with user IDs

        Args:
            deals (list): List of deal dictionaries

        Returns:
            dict: Dictionary of user_id -> [matching deals]
        """
        user_matches = {}

        for deal in deals:
            deal_title = deal.get('title', '').lower()
            if not deal_title:
                continue

            for user_id, wishlist in self.wishlists.items():
                if user_id not in user_matches:
                    user_matches[user_id] = []

                for game in wishlist:
                    game_title = game.get('title', '').lower()
                    # Check if deal matches wishlist game
                    if game_title in deal_title or deal_title in game_title:
                        # Check if notification is enabled and not already notified
                        if game.get('notify', True) and not game.get('notified', False):
                            # Add match information
                            match_info = {
                                'wishlist_game': game['title'],
                                'deal': deal,
                                'user_id': user_id
                            }
                            user_matches[user_id].append(match_info)
                            # Don't break here to allow matching multiple wishlist games

        # Remove users with no matches
        user_matches = {k: v for k, v in user_matches.items() if v}
        logger.info(f"✅ Found wishlist matches for {len(user_matches)} users")

        return user_matches

    def delete_user_wishlist(self, user_id):
        """
        Delete all wishlist data for a user

        Args:
            user_id: The ID of the user

        Returns:
            bool: True if data was deleted, False if no data found
        """
        try:
            user_id = str(user_id)

            # Check if user has a wishlist
            if user_id not in self.wishlists:
                return False

            # Delete wishlist data
            del self.wishlists[user_id]

            # Save changes
            self.save_wishlists()

            return True

        except Exception as e:
            logger.error(f"❌ Error deleting wishlist for user {user_id}: {e}")
            return False

# Initialize a default instance of WishlistManager to be used across the application
wishlist_manager = WishlistManager()
