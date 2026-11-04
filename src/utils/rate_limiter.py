"""
Rate limiter implementation to prevent abuse of commands.

This module provides rate limiting functionality for Discord commands,
using configurable limits from the constants module.
"""

import time
from collections import defaultdict

import discord

from src.constants.defaults import (
    COMMAND_COOLDOWNS,
    GLOBAL_RATE_LIMITS,
    USER_RATE_LIMITS,
)
from src.utils.logger import logger


class RateLimiter:
    """
    Rate limiter implementation to prevent abuse of commands.

    This class provides methods to rate limit commands per user or globally.
    All rate limit values are loaded from the constants module.
    """

    def __init__(self):
        """Initialize the rate limiter with values from constants."""
        # User-specific rate limits (command -> user_id -> last_used_times[])
        self.user_limits: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

        # Global rate limits (command -> last_used_times[])
        self.global_limits: dict[str, list[float]] = defaultdict(list)

        # Load rate limit configurations from constants
        self.command_cooldowns = COMMAND_COOLDOWNS.copy()
        self.global_rate_limits = GLOBAL_RATE_LIMITS.copy()
        self.user_rate_limits = USER_RATE_LIMITS.copy()

        logger.info("✅ Rate limiter initialized with values from constants")

    def _clean_old_requests(self, last_used_times: list[float], seconds: int = 60) -> list[float]:
        """
        Clean up requests older than the specified seconds.

        Args:
            last_used_times: List of timestamps
            seconds: Time window in seconds

        Returns:
            Filtered list of timestamps within the time window
        """
        now = time.time()
        return [t for t in last_used_times if now - t < seconds]

    def get_cooldown(self, command_name: str) -> int:
        """
        Get the cooldown for a specific command.

        Args:
            command_name: Name of the command

        Returns:
            Cooldown in seconds
        """
        return self.command_cooldowns.get(command_name, self.command_cooldowns["default"])

    def get_user_limit(self, command_name: str) -> int:
        """
        Get the user rate limit for a specific command.

        Args:
            command_name: Name of the command

        Returns:
            Maximum requests per minute per user
        """
        return self.user_rate_limits.get(command_name, self.user_rate_limits["default"])

    def get_global_limit(self, command_name: str) -> int:
        """
        Get the global rate limit for a specific command.

        Args:
            command_name: Name of the command

        Returns:
            Maximum requests per minute globally
        """
        return self.global_rate_limits.get(command_name, self.global_rate_limits["default"])

    def _prune_user_buckets(self, command_name: str, idle_seconds: int = 300) -> None:
        """Drop per-user buckets with no recent request.

        ``user_limits`` is a nested defaultdict keyed by (command, user); without
        pruning it keeps an entry for every user that ever ran the command, which
        is an unbounded slow leak in a long-running bot.
        """
        buckets = self.user_limits.get(command_name)
        if not buckets:
            return
        now = time.time()
        for user_id in [uid for uid, times in buckets.items() if not times or now - times[-1] > idle_seconds]:
            buckets.pop(user_id, None)

    async def check_rate_limit(self, command_name: str, user_id: str) -> tuple[bool, float, int]:
        """
        Check if a command is rate limited for a specific user.

        Args:
            command_name: The name of the command
            user_id: The ID of the user

        Returns:
            Tuple of (is_rate_limited, wait_time, remaining_calls):
                - is_rate_limited: True if rate limited, False otherwise
                - wait_time: Time in seconds to wait if rate limited
                - remaining_calls: Number of calls remaining in the current window
        """
        # Get command-specific limits from constants
        cooldown = self.get_cooldown(command_name)
        user_limit = self.get_user_limit(command_name)
        global_limit = self.get_global_limit(command_name)

        # Clean up old requests
        self._prune_user_buckets(command_name)
        self.user_limits[command_name][user_id] = self._clean_old_requests(self.user_limits[command_name][user_id])
        self.global_limits[command_name] = self._clean_old_requests(self.global_limits[command_name])

        # Check cooldown (time since last request)
        user_times = self.user_limits[command_name][user_id]
        if user_times and (time.time() - user_times[-1] < cooldown):
            wait_time = cooldown - (time.time() - user_times[-1])
            logger.warning(
                f"⚠️ Rate limit (cooldown) hit for user {user_id} on command {command_name}. Wait: {wait_time:.1f}s"
            )
            return True, wait_time, 0

        # Check user rate limit
        if len(user_times) >= user_limit:
            # User has hit their rate limit
            wait_time = 60 - (time.time() - user_times[0])
            logger.warning(
                f"⚠️ Rate limit (user) hit for user {user_id} on command {command_name}. Wait: {wait_time:.1f}s"
            )
            return True, wait_time, 0

        # Check global rate limit
        global_times = self.global_limits[command_name]
        if len(global_times) >= global_limit:
            # Global rate limit hit
            wait_time = 60 - (time.time() - global_times[0])
            logger.warning(f"⚠️ Rate limit (global) hit for command {command_name}. Wait: {wait_time:.1f}s")
            return True, wait_time, 0

        # Not rate limited
        remaining_calls = min(user_limit - len(user_times), global_limit - len(global_times))
        return False, 0, remaining_calls

    async def add_request(self, command_name: str, user_id: str) -> None:
        """
        Add a request to the rate limiter.

        Args:
            command_name: The name of the command
            user_id: The ID of the user
        """
        now = time.time()
        self.user_limits[command_name][user_id].append(now)
        self.global_limits[command_name].append(now)

    async def apply_rate_limit(self, interaction: discord.Interaction, command_name: str) -> bool:
        """
        Apply rate limit to a command.

        Args:
            interaction: The Discord interaction
            command_name: The name of the command

        Returns:
            True if the command can proceed, False if rate limited
        """
        user_id = str(interaction.user.id)
        is_rate_limited, wait_time, remaining_calls = await self.check_rate_limit(command_name, user_id)

        if is_rate_limited:
            # Format the wait time nicely
            wait_str = f"{wait_time * 1000:.0f} ms" if wait_time < 1 else f"{wait_time:.1f} seconds"

            # Send rate limit message
            embed = discord.Embed(
                title="⏳ Rate Limited",
                description=f"Mohon tunggu **{wait_str}** sebelum menggunakan command ini lagi.",
                color=discord.Color.orange(),
            )
            embed.set_footer(text="Rate limit ini membantu menjaga performa bot tetap optimal")

            try:
                await interaction.response.send_message(embed=embed, ephemeral=True)
            except Exception:
                try:
                    await interaction.followup.send(embed=embed, ephemeral=True)
                except Exception:
                    pass

            return False

        # Add this request to the rate limiter
        await self.add_request(command_name, user_id)
        return True


# Create a global instance
rate_limiter = RateLimiter()
