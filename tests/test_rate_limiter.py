"""
Property-based tests for the rate limiter module.

These tests verify the correctness properties defined in the design document
for rate limiter configuration.
"""
import pytest
from hypothesis import given, strategies as st, settings

from src.utils.rate_limiter import RateLimiter
from src.constants.defaults import (
    COMMAND_COOLDOWNS,
    GLOBAL_RATE_LIMITS,
    USER_RATE_LIMITS,
    DEFAULTS,
)


class TestRateLimiterConfiguration:
    """
    Property 5: Rate Limiter Configuration
    
    *For any* command, the rate limiter SHALL apply the cooldown value 
    specified in the configuration, and if no specific value exists, 
    SHALL use the default cooldown.
    
    **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**
    Feature: bot-improvements, Property 5: Rate Limiter Configuration
    """
    
    # Strategy for known command names
    known_commands = st.sampled_from(["diskon", "gratis", "cek", "status"])
    
    # Strategy for unknown command names
    unknown_commands = st.text(
        alphabet=st.characters(whitelist_categories=('L',)),
        min_size=5,
        max_size=20
    ).filter(lambda x: x not in COMMAND_COOLDOWNS)
    
    # Strategy for user IDs
    user_ids = st.text(
        alphabet=st.characters(whitelist_categories=('N',)),
        min_size=15,
        max_size=20
    ).filter(lambda x: len(x) > 0)
    
    @given(command=known_commands)
    @settings(max_examples=100)
    def test_known_command_uses_specific_cooldown(self, command: str):
        """
        For any known command, the rate limiter should return the 
        specific cooldown value from configuration.
        """
        rate_limiter = RateLimiter()
        
        # Get the cooldown for the command
        cooldown = rate_limiter.get_cooldown(command)
        
        # It should match the configured value
        expected_cooldown = COMMAND_COOLDOWNS[command]
        assert cooldown == expected_cooldown, (
            f"Command '{command}' cooldown {cooldown} != expected {expected_cooldown}"
        )
    
    @given(command=unknown_commands)
    @settings(max_examples=100)
    def test_unknown_command_uses_default_cooldown(self, command: str):
        """
        For any unknown command, the rate limiter should return the 
        default cooldown value.
        """
        rate_limiter = RateLimiter()
        
        # Get the cooldown for the unknown command
        cooldown = rate_limiter.get_cooldown(command)
        
        # It should match the default value
        expected_default = COMMAND_COOLDOWNS["default"]
        assert cooldown == expected_default, (
            f"Unknown command '{command}' cooldown {cooldown} != default {expected_default}"
        )
    
    @given(command=known_commands)
    @settings(max_examples=100)
    def test_known_command_uses_specific_user_limit(self, command: str):
        """
        For any known command, the rate limiter should return the 
        specific user rate limit from configuration.
        """
        rate_limiter = RateLimiter()
        
        # Get the user limit for the command
        user_limit = rate_limiter.get_user_limit(command)
        
        # It should match the configured value
        expected_limit = USER_RATE_LIMITS[command]
        assert user_limit == expected_limit, (
            f"Command '{command}' user limit {user_limit} != expected {expected_limit}"
        )
    
    @given(command=unknown_commands)
    @settings(max_examples=100)
    def test_unknown_command_uses_default_user_limit(self, command: str):
        """
        For any unknown command, the rate limiter should return the 
        default user rate limit.
        """
        rate_limiter = RateLimiter()
        
        # Get the user limit for the unknown command
        user_limit = rate_limiter.get_user_limit(command)
        
        # It should match the default value
        expected_default = USER_RATE_LIMITS["default"]
        assert user_limit == expected_default, (
            f"Unknown command '{command}' user limit {user_limit} != default {expected_default}"
        )
    
    @given(command=known_commands)
    @settings(max_examples=100)
    def test_known_command_uses_specific_global_limit(self, command: str):
        """
        For any known command, the rate limiter should return the 
        specific global rate limit from configuration.
        """
        rate_limiter = RateLimiter()
        
        # Get the global limit for the command
        global_limit = rate_limiter.get_global_limit(command)
        
        # It should match the configured value
        expected_limit = GLOBAL_RATE_LIMITS[command]
        assert global_limit == expected_limit, (
            f"Command '{command}' global limit {global_limit} != expected {expected_limit}"
        )
    
    @given(command=unknown_commands)
    @settings(max_examples=100)
    def test_unknown_command_uses_default_global_limit(self, command: str):
        """
        For any unknown command, the rate limiter should return the 
        default global rate limit.
        """
        rate_limiter = RateLimiter()
        
        # Get the global limit for the unknown command
        global_limit = rate_limiter.get_global_limit(command)
        
        # It should match the default value
        expected_default = GLOBAL_RATE_LIMITS["default"]
        assert global_limit == expected_default, (
            f"Unknown command '{command}' global limit {global_limit} != default {expected_default}"
        )
    
    def test_all_configured_commands_have_all_limits(self):
        """
        All commands configured in COMMAND_COOLDOWNS should also have 
        entries in USER_RATE_LIMITS and GLOBAL_RATE_LIMITS.
        """
        for command in COMMAND_COOLDOWNS.keys():
            assert command in USER_RATE_LIMITS, (
                f"Command '{command}' missing from USER_RATE_LIMITS"
            )
            assert command in GLOBAL_RATE_LIMITS, (
                f"Command '{command}' missing from GLOBAL_RATE_LIMITS"
            )
    
    def test_default_exists_in_all_limit_dicts(self):
        """
        The 'default' key should exist in all rate limit dictionaries.
        """
        assert "default" in COMMAND_COOLDOWNS, "Missing 'default' in COMMAND_COOLDOWNS"
        assert "default" in USER_RATE_LIMITS, "Missing 'default' in USER_RATE_LIMITS"
        assert "default" in GLOBAL_RATE_LIMITS, "Missing 'default' in GLOBAL_RATE_LIMITS"
    
    def test_all_limits_are_positive(self):
        """
        All rate limit values should be positive integers.
        """
        for command, cooldown in COMMAND_COOLDOWNS.items():
            assert isinstance(cooldown, int) and cooldown > 0, (
                f"Invalid cooldown for '{command}': {cooldown}"
            )
        
        for command, limit in USER_RATE_LIMITS.items():
            assert isinstance(limit, int) and limit > 0, (
                f"Invalid user limit for '{command}': {limit}"
            )
        
        for command, limit in GLOBAL_RATE_LIMITS.items():
            assert isinstance(limit, int) and limit > 0, (
                f"Invalid global limit for '{command}': {limit}"
            )
    
    def test_global_limits_greater_than_user_limits(self):
        """
        Global rate limits should be greater than or equal to user limits
        for the same command.
        """
        for command in COMMAND_COOLDOWNS.keys():
            user_limit = USER_RATE_LIMITS.get(command, USER_RATE_LIMITS["default"])
            global_limit = GLOBAL_RATE_LIMITS.get(command, GLOBAL_RATE_LIMITS["default"])
            
            assert global_limit >= user_limit, (
                f"Command '{command}': global limit {global_limit} < user limit {user_limit}"
            )


class TestRateLimiterBehavior:
    """
    Additional unit tests for rate limiter behavior.
    """
    
    def test_rate_limiter_initialization(self):
        """
        Rate limiter should initialize with values from constants.
        """
        rate_limiter = RateLimiter()
        
        # Should have loaded the command cooldowns
        assert rate_limiter.command_cooldowns == COMMAND_COOLDOWNS
        assert rate_limiter.user_rate_limits == USER_RATE_LIMITS
        assert rate_limiter.global_rate_limits == GLOBAL_RATE_LIMITS
    
    def test_clean_old_requests_removes_expired(self):
        """
        The _clean_old_requests method should remove timestamps older than the window.
        """
        import time
        rate_limiter = RateLimiter()
        
        # Create timestamps: one old (61 seconds ago), one recent
        now = time.time()
        old_timestamp = now - 61  # 61 seconds ago (outside 60s window)
        recent_timestamp = now - 30  # 30 seconds ago (inside 60s window)
        
        timestamps = [old_timestamp, recent_timestamp]
        cleaned = rate_limiter._clean_old_requests(timestamps, seconds=60)
        
        # Only the recent timestamp should remain
        assert len(cleaned) == 1
        assert cleaned[0] == recent_timestamp
    
    def test_clean_old_requests_keeps_all_recent(self):
        """
        The _clean_old_requests method should keep all timestamps within the window.
        """
        import time
        rate_limiter = RateLimiter()
        
        now = time.time()
        timestamps = [now - 10, now - 20, now - 30]  # All within 60s
        cleaned = rate_limiter._clean_old_requests(timestamps, seconds=60)
        
        assert len(cleaned) == 3
