"""
Property-based tests for the config manager default values.

These tests verify the correctness properties defined in the design document
for default values application.

Property 4: Default Values Application
*For any* configuration key that is missing from the config file, the system 
SHALL return the corresponding value from the Defaults module.

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5**
Feature: bot-improvements, Property 4: Default Values Application
"""
import pytest
from hypothesis import given, strategies as st, settings

from src.constants.defaults import DEFAULTS


class TestDefaultValuesApplication:
    """
    Property 4: Default Values Application
    
    *For any* configuration key that is missing from the config file, the system 
    SHALL return the corresponding value from the Defaults module.
    
    **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5**
    Feature: bot-improvements, Property 4: Default Values Application
    """
    
    # Define the mapping of preference keys to their expected default values
    PREFERENCE_DEFAULTS = {
        "region": DEFAULTS.REGION,
        "language": DEFAULTS.LANGUAGE,
        "theme": DEFAULTS.THEME,
        "scan_limit": DEFAULTS.SCAN_LIMIT,
        "min_discount": DEFAULTS.MIN_DISCOUNT,
        "items_per_page": DEFAULTS.ITEMS_PER_PAGE,
        "max_wishlist_size": DEFAULTS.MAX_WISHLIST_SIZE,
    }
    
    GLOBAL_DEFAULTS = {
        "region": DEFAULTS.REGION,
        "language": DEFAULTS.LANGUAGE,
        "theme": DEFAULTS.THEME,
        "scan_limit": DEFAULTS.SCAN_LIMIT,
        "min_discount": DEFAULTS.MIN_DISCOUNT,
        "cache_ttl": DEFAULTS.CACHE_TTL_SECONDS,
        "cache_cleanup_days": DEFAULTS.CACHE_CLEANUP_DAYS,
        "notification_check_interval": DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS,
    }
    
    @given(preference_key=st.sampled_from(list(PREFERENCE_DEFAULTS.keys())))
    @settings(max_examples=100)
    def test_user_preference_returns_default_for_missing_user(self, preference_key: str):
        """
        For any preference key and a non-existent user, the system should 
        return the default value from DEFAULTS module.
        """
        # Import here to avoid circular imports during test collection
        from src.utils.config_manager import ConfigManager
        import os
        import json
        
        # Create a temporary config manager with empty user settings
        # We need to mock the environment to avoid token validation
        original_token = os.environ.get("DISCORD_TOKEN")
        os.environ["DISCORD_TOKEN"] = "test_token_for_testing"
        
        try:
            # Create a config manager instance
            manager = ConfigManager()
            
            # Clear user settings to simulate missing user
            manager.user_settings = {}
            
            # Get preference for non-existent user
            result = manager.get_user_preference("nonexistent_user_123", preference_key)
            
            # Should return the default value
            expected = self.PREFERENCE_DEFAULTS[preference_key]
            assert result == expected, (
                f"Expected default '{expected}' for key '{preference_key}', got '{result}'"
            )
        finally:
            # Restore original token
            if original_token:
                os.environ["DISCORD_TOKEN"] = original_token
            elif "DISCORD_TOKEN" in os.environ:
                del os.environ["DISCORD_TOKEN"]
    
    @given(preference_key=st.sampled_from(list(PREFERENCE_DEFAULTS.keys())))
    @settings(max_examples=100)
    def test_user_preference_returns_default_for_missing_key(self, preference_key: str):
        """
        For any preference key that doesn't exist for a user, the system 
        should return the default value from DEFAULTS module.
        """
        from src.utils.config_manager import ConfigManager
        import os
        
        original_token = os.environ.get("DISCORD_TOKEN")
        os.environ["DISCORD_TOKEN"] = "test_token_for_testing"
        
        try:
            manager = ConfigManager()
            
            # Set up user with empty preferences
            manager.user_settings = {"existing_user_456": {}}
            
            # Get preference for existing user but missing key
            result = manager.get_user_preference("existing_user_456", preference_key)
            
            # Should return the default value
            expected = self.PREFERENCE_DEFAULTS[preference_key]
            assert result == expected, (
                f"Expected default '{expected}' for key '{preference_key}', got '{result}'"
            )
        finally:
            if original_token:
                os.environ["DISCORD_TOKEN"] = original_token
            elif "DISCORD_TOKEN" in os.environ:
                del os.environ["DISCORD_TOKEN"]
    
    @given(global_key=st.sampled_from(list(GLOBAL_DEFAULTS.keys())))
    @settings(max_examples=100)
    def test_global_setting_returns_default_for_missing_key(self, global_key: str):
        """
        For any global setting key that doesn't exist, the system should 
        return the default value from DEFAULTS module.
        """
        from src.utils.config_manager import ConfigManager
        import os
        
        original_token = os.environ.get("DISCORD_TOKEN")
        os.environ["DISCORD_TOKEN"] = "test_token_for_testing"
        
        try:
            manager = ConfigManager()
            
            # Clear global settings to simulate missing keys
            manager.global_settings = {}
            
            # Get global setting for missing key
            result = manager.get_global(global_key)
            
            # Should return the default value
            expected = self.GLOBAL_DEFAULTS[global_key]
            assert result == expected, (
                f"Expected default '{expected}' for global key '{global_key}', got '{result}'"
            )
        finally:
            if original_token:
                os.environ["DISCORD_TOKEN"] = original_token
            elif "DISCORD_TOKEN" in os.environ:
                del os.environ["DISCORD_TOKEN"]
    
    @given(
        user_id=st.text(alphabet="0123456789", min_size=10, max_size=20),
        preference_key=st.sampled_from(list(PREFERENCE_DEFAULTS.keys()))
    )
    @settings(max_examples=100)
    def test_user_preference_returns_set_value_over_default(self, user_id: str, preference_key: str):
        """
        For any user with a set preference, the system should return 
        the set value instead of the default.
        """
        from src.utils.config_manager import ConfigManager
        import os
        
        original_token = os.environ.get("DISCORD_TOKEN")
        os.environ["DISCORD_TOKEN"] = "test_token_for_testing"
        
        try:
            manager = ConfigManager()
            
            # Set a custom value for the user
            custom_value = "custom_test_value"
            manager.user_settings = {user_id: {preference_key: custom_value}}
            
            # Get preference should return the custom value
            result = manager.get_user_preference(user_id, preference_key)
            
            assert result == custom_value, (
                f"Expected custom value '{custom_value}' for key '{preference_key}', got '{result}'"
            )
        finally:
            if original_token:
                os.environ["DISCORD_TOKEN"] = original_token
            elif "DISCORD_TOKEN" in os.environ:
                del os.environ["DISCORD_TOKEN"]


class TestDefaultsModuleValues:
    """
    Tests to verify that the DEFAULTS module contains all required values.
    
    **Validates: Requirements 8.1, 8.2, 8.3, 8.4**
    """
    
    def test_defaults_has_region_settings(self):
        """DEFAULTS should contain region and language settings (Req 8.2)."""
        assert hasattr(DEFAULTS, 'REGION')
        assert hasattr(DEFAULTS, 'LANGUAGE')
        assert DEFAULTS.REGION is not None
        assert DEFAULTS.LANGUAGE is not None
    
    def test_defaults_has_scan_settings(self):
        """DEFAULTS should contain scan limits and discount thresholds (Req 8.3)."""
        assert hasattr(DEFAULTS, 'SCAN_LIMIT')
        assert hasattr(DEFAULTS, 'MAX_SCAN_LIMIT')
        assert hasattr(DEFAULTS, 'MIN_DISCOUNT')
        assert isinstance(DEFAULTS.SCAN_LIMIT, int)
        assert isinstance(DEFAULTS.MAX_SCAN_LIMIT, int)
        assert isinstance(DEFAULTS.MIN_DISCOUNT, int)
    
    def test_defaults_has_cache_settings(self):
        """DEFAULTS should contain cache TTL values (Req 8.4)."""
        assert hasattr(DEFAULTS, 'CACHE_TTL_SECONDS')
        assert hasattr(DEFAULTS, 'CACHE_CLEANUP_DAYS')
        assert isinstance(DEFAULTS.CACHE_TTL_SECONDS, int)
        assert isinstance(DEFAULTS.CACHE_CLEANUP_DAYS, int)
    
    def test_defaults_has_ui_settings(self):
        """DEFAULTS should contain UI settings like theme and items per page."""
        assert hasattr(DEFAULTS, 'THEME')
        assert hasattr(DEFAULTS, 'ITEMS_PER_PAGE')
        assert DEFAULTS.THEME is not None
        assert isinstance(DEFAULTS.ITEMS_PER_PAGE, int)
    
    def test_defaults_has_rate_limit_settings(self):
        """DEFAULTS should contain rate limit settings."""
        assert hasattr(DEFAULTS, 'GLOBAL_REQUESTS_PER_MINUTE')
        assert hasattr(DEFAULTS, 'USER_REQUESTS_PER_MINUTE')
        assert hasattr(DEFAULTS, 'COMMAND_COOLDOWN_SECONDS')
        assert isinstance(DEFAULTS.GLOBAL_REQUESTS_PER_MINUTE, int)
        assert isinstance(DEFAULTS.USER_REQUESTS_PER_MINUTE, int)
        assert isinstance(DEFAULTS.COMMAND_COOLDOWN_SECONDS, int)
    
    def test_defaults_has_wishlist_settings(self):
        """DEFAULTS should contain wishlist settings."""
        assert hasattr(DEFAULTS, 'MAX_WISHLIST_SIZE')
        assert isinstance(DEFAULTS.MAX_WISHLIST_SIZE, int)
        assert DEFAULTS.MAX_WISHLIST_SIZE > 0
    
    def test_defaults_has_notification_settings(self):
        """DEFAULTS should contain notification settings."""
        assert hasattr(DEFAULTS, 'NOTIFICATION_CHECK_INTERVAL_HOURS')
        assert isinstance(DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS, int)
        assert DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS > 0
    
    def test_defaults_is_frozen_dataclass(self):
        """DEFAULTS should be immutable (frozen dataclass)."""
        with pytest.raises(Exception):  # FrozenInstanceError
            DEFAULTS.REGION = "changed"
