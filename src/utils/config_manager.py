import json
import os
from typing import Any

from dotenv import load_dotenv

from src.config.paths import ENV_FILE, data_file
from src.constants.defaults import DEFAULTS
from src.utils.logger import logger

# Load environment variables from the project .env, whatever the cwd is
load_dotenv(ENV_FILE)


class ConfigManager:
    def __init__(self):
        self.config = self._load_config()
        self.user_settings = self._load_user_settings()
        self.global_settings = self._load_global_settings()

        # Load environment variables securely
        self.token = os.getenv("DISCORD_TOKEN")
        if not self.token:
            raise ValueError("No Discord token found in .env")

        # Use defaults from constants module for missing values
        self.excel_cache_file = os.getenv("EXCEL_CACHE_FILE", str(data_file(DEFAULTS.EXCEL_CACHE_FILE)))
        self.scan_limit = int(os.getenv("SCAN_LIMIT", str(DEFAULTS.MAX_SCAN_LIMIT)))
        # Environment pins the value; config.json is the persisted fallback so that
        # /setdiscount survives a restart on hosts without MIN_DISCOUNT exported.
        env_min_discount = os.getenv("MIN_DISCOUNT")
        if env_min_discount is None:
            self.min_discount = self._coerce_min_discount(self.config.get("MIN_DISCOUNT"))
        else:
            self.min_discount = self._coerce_min_discount(env_min_discount)

        # Log cache file location
        if not os.path.exists(self.excel_cache_file):
            logger.info(f"Excel cache file will be created at: {self.excel_cache_file}")

    def _load_config(self):
        """Load configuration from config.json or create default if not exists

        The Discord token is never stored here: it belongs in the environment
        (.env), which is git-ignored. Older releases persisted it into
        config.json, so a leftover value is dropped on load.
        """
        try:
            with open(data_file("config.json")) as f:
                config = json.load(f)
            if config.pop("DISCORD_TOKEN", None):
                logger.warning("Dropped a stored DISCORD_TOKEN from config.json; the token must live in .env only")
            return config
        except FileNotFoundError:
            default_config: dict[str, Any] = {
                "CHANNEL_ID": [],
                "MIN_DISCOUNT": DEFAULTS.MIN_DISCOUNT,
                "SCAN_LIMIT": DEFAULTS.MAX_SCAN_LIMIT,
            }
            with open(data_file("config.json"), "w") as f:
                json.dump(default_config, f, indent=2)
            return default_config

    @staticmethod
    def _coerce_min_discount(value):
        """Clamp a discount percentage into 1..100, falling back to the default."""
        try:
            return max(1, min(100, int(value)))
        except (TypeError, ValueError):
            return DEFAULTS.MIN_DISCOUNT

    def get_min_discount(self) -> int:
        """Return the active minimum discount percentage for deal listings."""
        return self.min_discount

    def _load_user_settings(self):
        """Load user settings from user_settings.json or create default if not exists"""
        try:
            with open(data_file("user_settings.json")) as f:
                return json.load(f)
        except FileNotFoundError:
            default_settings: dict[str, Any] = {}
            with open(data_file("user_settings.json"), "w") as f:
                json.dump(default_settings, f, indent=2)
            return default_settings

    def _load_global_settings(self):
        """Load global settings from global_settings.json or create default if not exists"""
        try:
            with open(data_file("global_settings.json")) as f:
                return json.load(f)
        except FileNotFoundError:
            default_settings: dict[str, Any] = {}
            with open(data_file("global_settings.json"), "w") as f:
                json.dump(default_settings, f, indent=2)
            return default_settings

    def save_user_settings(self):
        """Save user settings to file"""
        with open(data_file("user_settings.json"), "w") as f:
            json.dump(self.user_settings, f, indent=2)

    def save_config(self):
        """Save configuration to file"""
        with open(data_file("config.json"), "w") as f:
            json.dump(self.config, f, indent=2)

    def save_global_settings(self):
        """Save global settings to file"""
        with open(data_file("global_settings.json"), "w") as f:
            json.dump(self.global_settings, f, indent=2)

    def update_config(self, key, value):
        """Update a specific config value and save"""
        self.config[key] = value
        self.save_config()

    def get_user_preference(self, user_id, preference_key, default_value=None):
        """
        Get a user preference with fallback to default value from constants

        Args:
            user_id (str): The user ID to look up
            preference_key (str): The preference key to retrieve
            default_value: The default value to return if not found (uses DEFAULTS if None)

        Returns:
            The user preference value or default value
        """
        # Convert user_id to string if it's not already
        user_id = str(user_id)

        # Map preference keys to DEFAULTS attributes
        defaults_mapping = {
            "region": DEFAULTS.REGION,
            "language": DEFAULTS.LANGUAGE,
            "theme": DEFAULTS.THEME,
            "scan_limit": DEFAULTS.SCAN_LIMIT,
            "min_discount": DEFAULTS.MIN_DISCOUNT,
            "items_per_page": DEFAULTS.ITEMS_PER_PAGE,
            "max_wishlist_size": DEFAULTS.MAX_WISHLIST_SIZE,
        }

        # Use mapped default if no explicit default provided
        if default_value is None:
            default_value = defaults_mapping.get(preference_key)

        # Check if user exists in settings
        if user_id not in self.user_settings:
            return default_value

        # Check if preference exists for this user
        if preference_key not in self.user_settings[user_id]:
            return default_value

        return self.user_settings[user_id][preference_key]

    def set_user_preference(self, user_id, preference_key, value):
        """
        Set a user preference and save to disk

        Args:
            user_id (str): The user ID
            preference_key (str): The preference key to set
            value: The value to save
        """
        # Convert user_id to string if it's not already
        user_id = str(user_id)

        # Create user entry if doesn't exist
        if user_id not in self.user_settings:
            self.user_settings[user_id] = {}

        # Set preference
        self.user_settings[user_id][preference_key] = value

        # Save to disk
        self.save_user_settings()

        return True

    def get_global(self, key, default_value=None):
        """
        Get a global setting with fallback to default value from constants

        Args:
            key (str): The setting key to retrieve
            default_value: The default value to return if not found (uses DEFAULTS if None)

        Returns:
            The global setting value or default value
        """
        # Map global keys to DEFAULTS attributes
        defaults_mapping = {
            "region": DEFAULTS.REGION,
            "language": DEFAULTS.LANGUAGE,
            "theme": DEFAULTS.THEME,
            "scan_limit": DEFAULTS.SCAN_LIMIT,
            "min_discount": DEFAULTS.MIN_DISCOUNT,
            "cache_ttl": DEFAULTS.CACHE_TTL_SECONDS,
            "cache_cleanup_days": DEFAULTS.CACHE_CLEANUP_DAYS,
            "notification_check_interval": DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS,
        }

        # Use mapped default if no explicit default provided
        if default_value is None:
            default_value = defaults_mapping.get(key)

        if key not in self.global_settings:
            return default_value

        return self.global_settings[key]

    def set_global(self, key, value):
        """
        Set a global setting and save to disk

        Args:
            key (str): The setting key
            value: The value to save
        """
        self.global_settings[key] = value
        self.save_global_settings()
        return True


# Create a singleton instance
config_manager = ConfigManager()
