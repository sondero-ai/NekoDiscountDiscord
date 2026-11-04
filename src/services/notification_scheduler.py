"""Lifecycle for the periodic notification checks.

Kept next to the service rather than inside it so the state machine (start/stop/loop)
reads on its own; ``src.services.notification_service`` holds the checks themselves.
"""

import asyncio

import discord

from src.constants.defaults import DEFAULTS
from src.services.notification_service import NotificationService
from src.utils.logger import logger

# Global notification service instance
notification_service: NotificationService | None = None


async def start_notification_service(bot: discord.Client) -> asyncio.Task[None]:
    """Create the notification service and start its periodic check loop."""
    global notification_service
    notification_service = NotificationService(bot)
    logger.info("✅ Notification service initialized")
    return asyncio.create_task(_notification_check_loop())


def stop_notification_service(task: asyncio.Task[None] | None) -> None:
    """Cancel the periodic notification check loop."""
    if task is not None:
        task.cancel()


async def _notification_check_loop() -> None:
    """Run the notification checks on a fixed interval."""
    try:
        while True:
            try:
                if notification_service is not None:
                    # Check for free games, wishlist discounts and all-time lows
                    await notification_service.check_free_games()
                    await notification_service.check_wishlist_discounts()
                    await notification_service.check_all_time_low_prices()

                # Wait before next check (use DEFAULTS for interval)
                interval_hours = DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS
                await asyncio.sleep(interval_hours * 60 * 60)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"❌ Error in notification check schedule: {e}")
                await asyncio.sleep(30 * 60)  # Wait 30 minutes on error
    except asyncio.CancelledError:
        logger.info("⏹️ Notification check loop dihentikan")
        raise
