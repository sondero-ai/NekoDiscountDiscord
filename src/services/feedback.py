import json
import os
from datetime import datetime

from src.utils.logger import logger


class FeedbackManager:
    def __init__(self, feedback_file="feedback.json"):
        """Initialize FeedbackManager with JSON file storage"""
        self.feedback_file = feedback_file
        self.feedback_list = self._load_feedback()

    def _load_feedback(self):
        """Load feedback from JSON file"""
        try:
            if os.path.exists(self.feedback_file):
                with open(self.feedback_file) as f:
                    feedback_data = json.load(f)
                logger.info(f"✅ Loaded {len(feedback_data)} feedback entries from {self.feedback_file}")
                return feedback_data
            else:
                logger.info(f"No feedback file found at {self.feedback_file}, initializing empty list")
                return []
        except Exception as e:
            logger.error(f"❌ Error loading feedback data: {e}")
            return []

    def _save_feedback(self):
        """Save feedback to JSON file"""
        try:
            with open(self.feedback_file, "w") as f:
                json.dump(self.feedback_list, f, indent=2)
            logger.info(f"✅ Saved {len(self.feedback_list)} feedback entries to {self.feedback_file}")
        except Exception as e:
            logger.error(f"❌ Error saving feedback data: {e}")

    def add_feedback(self, user_id, message, rating=None):
        """
        Add a new feedback entry

        Args:
            user_id (str): User Discord ID
            message (str): Feedback message
            rating (int, optional): Rating from 1-5

        Returns:
            bool: True if added successfully, False otherwise
        """
        try:
            # Create feedback entry
            feedback_entry = {
                "user_id": str(user_id),
                "message": message,
                "rating": rating,
                "submitted_at": datetime.now().isoformat(),
            }

            # Add to list
            self.feedback_list.append(feedback_entry)

            # Save to file
            self._save_feedback()

            logger.info(f"✅ Added feedback from user {user_id}: {message[:20]}...")
            return True
        except Exception as e:
            logger.error(f"❌ Error adding feedback: {e}")
            return False

    def get_all_feedback(self):
        """
        Get all feedback entries

        Returns:
            list: List of feedback entries
        """
        return self.feedback_list

    def get_user_feedback(self, user_id):
        """
        Get all feedback from a specific user

        Args:
            user_id (str): User Discord ID

        Returns:
            list: List of feedback entries from the user
        """
        user_id = str(user_id)
        return [f for f in self.feedback_list if f["user_id"] == user_id]

    def clear_all_feedback(self):
        """
        Clear all feedback data

        Returns:
            int: Number of entries cleared
        """
        count = len(self.feedback_list)
        if count > 0:
            self.feedback_list = []
            self._save_feedback()
            logger.info(f"✅ Cleared all feedback ({count} entries)")

        return count


# Create a singleton instance
feedback_manager = FeedbackManager()
