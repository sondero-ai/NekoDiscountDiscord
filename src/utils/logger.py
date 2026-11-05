import asyncio
import logging
import os
import sys
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import colorlog
import discord

from src.config.paths import PROJECT_ROOT

# Logs live next to the project, not next to whatever the working directory happens to be.
# ``NEKO_LOG_DIR`` redirects them: the tests and the offline tools must not append to the live
# log (a pytest run used to grow ``logs/bot.log`` by a few lines every time).
LOG_DIR = Path(os.environ["NEKO_LOG_DIR"]) if os.environ.get("NEKO_LOG_DIR") else PROJECT_ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "bot.log"

#: Rotate at 5 MiB, keeping five previous files. The service runs for months and the log grows
#: on every scan, so an unbounded file is disk (and, on a metered host, write billing) per day.
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 5


class DiscordLogHandler(logging.Handler):
    """Custom logging handler to send logs to a Discord channel"""

    def __init__(self, bot=None, channel_id=None):
        super().__init__()
        self.bot = bot
        self.channel_id = channel_id
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.task = None
        self.level = logging.WARNING  # Only send WARNING and above to Discord

    def set_bot(self, bot):
        """Set the bot instance for sending messages"""
        self.bot = bot
        if self.task is None and self.bot is not None:
            self.task = asyncio.create_task(self._process_queue())

    def set_channel(self, channel_id):
        """Set the channel ID to send log messages to"""
        self.channel_id = channel_id

    def emit(self, record):
        """Emit a log record to Discord"""
        if record.levelno < self.level:
            return

        # Format the record
        message = self.format(record)

        if self.bot is not None and self.channel_id is not None:
            # Put the message in the queue for async processing
            asyncio.run_coroutine_threadsafe(self.queue.put(message), self.bot.loop)

    async def _process_queue(self):
        """Process the queue of log messages"""
        while True:
            try:
                # Get a message from the queue
                message = await self.queue.get()

                # Get the channel
                channel = self.bot.get_channel(self.channel_id)
                if channel is None:
                    try:
                        channel = await self.bot.fetch_channel(self.channel_id)
                    except Exception:
                        continue

                # Create embed for the log message
                color = (
                    discord.Color.red()
                    if "[ERROR]" in message
                    else discord.Color.gold()
                    if "[WARNING]" in message
                    else discord.Color.blue()
                )

                embed = discord.Embed(
                    title="📝 Bot Log", description=f"```{message}```", color=color, timestamp=datetime.now()
                )

                # Send the message
                await channel.send(embed=embed)

            except Exception as e:
                print(f"Error sending log to Discord: {e}")
                traceback.print_exc()
            finally:
                self.queue.task_done()


# Create the Discord handler (will be set up later)
discord_handler = DiscordLogHandler()

# Configure logging
logger = logging.getLogger("NekoDiscount")
logger.setLevel(logging.INFO)

# Create console handler with colors
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)

# Create colored formatter
color_formatter = colorlog.ColoredFormatter(
    "%(log_color)s%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    log_colors={
        "DEBUG": "cyan",
        "INFO": "green",
        "WARNING": "yellow",
        "ERROR": "red",
        "CRITICAL": "red,bg_white",
    },
)

# Create file handler
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=LOG_MAX_BYTES,
    backupCount=LOG_BACKUP_COUNT,
    encoding="utf-8",
)
file_handler.setLevel(logging.INFO)

# Create formatters
file_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

# Set formatters
console_handler.setFormatter(color_formatter)
file_handler.setFormatter(file_formatter)
discord_handler.setFormatter(file_formatter)

# Add handlers
logger.addHandler(console_handler)
logger.addHandler(file_handler)
logger.addHandler(discord_handler)

# Log startup message
logger.info("🚀 Bot NekoDiscount sedang memulai...")
logger.info(f"📝 Log akan disimpan di {LOG_FILE}")


def log_event(target_logger: logging.Logger, event: str, level: int = logging.INFO, **fields: object) -> None:
    """Log one machine-readable event: ``<name> key=value ...``.

    Events are snake_case, past tense, and carry no emoji, so ``grep store_fetch_failed``
    during an incident returns exactly the lines worth reading. User-facing text keeps
    its own style and lives in ``src/locales``.
    """
    parts = []
    for key, value in fields.items():
        if value is None:
            continue
        text = str(value)
        parts.append(f"{key}={text!r}" if " " in text or "=" in text else f"{key}={text}")
    message = " ".join([event, *parts])
    target_logger.log(level, message)


def setup_discord_logging(bot, channel_id):
    """
    Set up Discord channel logging

    Args:
        bot: Discord bot instance
        channel_id: ID of the channel to send logs to
    """
    discord_handler.set_bot(bot)
    discord_handler.set_channel(channel_id)
    logger.info(f"📢 Discord logging set up for channel ID {channel_id}")


def setup_logger():
    """Setup and configure the logger for the application."""
    return logger


# Create the logger instance
logger = setup_logger()
