import datetime

from src.utils.config_manager import config_manager
from src.utils.logger import logger


class LeaderboardManager:
    """Manages user leaderboard for promo hunters"""

    def __init__(self):
        self.leaderboard_data = {}
        self.load_leaderboard()

    def load_leaderboard(self):
        """Load leaderboard data from config"""
        try:
            leaderboard = config_manager.config.get("LEADERBOARD", {})
            if leaderboard:
                self.leaderboard_data = leaderboard
                logger.info(f"✅ Berhasil memuat data leaderboard untuk {len(leaderboard)} pengguna")
            else:
                logger.info("ℹ️ Tidak ada data leaderboard ditemukan, menginisialisasi leaderboard kosong")
                self.leaderboard_data = {}
        except Exception as e:
            logger.error(f"❌ Error saat memuat leaderboard: {e}")
            self.leaderboard_data = {}

    def save_leaderboard(self):
        """Save leaderboard data to config"""
        try:
            config_manager.config["LEADERBOARD"] = self.leaderboard_data
            config_manager.save_config()
            logger.info(f"✅ Berhasil menyimpan data leaderboard untuk {len(self.leaderboard_data)} pengguna")
        except Exception as e:
            logger.error(f"❌ Error saat menyimpan leaderboard: {e}")

    def record_action(self, user_id, action_type, value=1):
        """Record a user action in the leaderboard

        Args:
            user_id: Discord user ID
            action_type: Type of action ("deals_viewed", "wishlist_adds", "commands_used")
            value: Points to add (default: 1)
        """
        user_id = str(user_id)

        # Initialize user data if not exists
        if user_id not in self.leaderboard_data:
            self.leaderboard_data[user_id] = {
                "points": 0,
                "deals_viewed": 0,
                "wishlist_adds": 0,
                "commands_used": 0,
                "last_action": datetime.datetime.now().isoformat(),
                "join_date": datetime.datetime.now().isoformat(),
            }

        # Update stats based on action type
        if action_type == "deals_viewed":
            self.leaderboard_data[user_id]["deals_viewed"] += value
            # Each deal viewed is worth 1 point
            points = value
        elif action_type == "wishlist_adds":
            self.leaderboard_data[user_id]["wishlist_adds"] += value
            # Each wishlist add is worth 5 points
            points = value * 5
        elif action_type == "commands_used":
            self.leaderboard_data[user_id]["commands_used"] += value
            # Each command used is worth 2 points
            points = value * 2
        else:
            # Unknown action type
            return False

        # Update total points and timestamp
        self.leaderboard_data[user_id]["points"] += points
        self.leaderboard_data[user_id]["last_action"] = datetime.datetime.now().isoformat()

        # Save after every 10 actions (to avoid excessive I/O)
        if (
            self.leaderboard_data[user_id]["deals_viewed"]
            + self.leaderboard_data[user_id]["wishlist_adds"]
            + self.leaderboard_data[user_id]["commands_used"]
        ) % 10 == 0:
            self.save_leaderboard()

        return True

    def get_user_stats(self, user_id):
        """Get stats for a specific user"""
        user_id = str(user_id)
        if user_id in self.leaderboard_data:
            return self.leaderboard_data[user_id]
        return None

    def get_top_users(self, limit=10):
        """Get top users on the leaderboard"""
        # Sort users by points
        sorted_users = sorted(self.leaderboard_data.items(), key=lambda x: x[1]["points"], reverse=True)

        # Return top N users
        return sorted_users[:limit]

    def get_user_rank(self, user_id):
        """Get a user's rank on the leaderboard"""
        user_id = str(user_id)

        if user_id not in self.leaderboard_data:
            return None

        # Get user's points
        user_points = self.leaderboard_data[user_id]["points"]

        # Count how many users have more points
        rank = 1
        for _id, data in self.leaderboard_data.items():
            if data["points"] > user_points:
                rank += 1

        return rank


# Global instance
leaderboard_manager = LeaderboardManager()
