import logging
import sys
from datetime import datetime
import os
import asyncio
import discord
import colorlog
import traceback

# Create logs directory if it doesn't exist
os.makedirs('logs', exist_ok=True)

class DiscordLogHandler(logging.Handler):
    """Custom logging handler to send logs to a Discord channel"""

    def __init__(self, bot=None, channel_id=None):
        super().__init__()
        self.bot = bot
        self.channel_id = channel_id
        self.queue = asyncio.Queue()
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
            asyncio.run_coroutine_threadsafe(
                self.queue.put(message),
                self.bot.loop
            )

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
                color = discord.Color.red() if "[ERROR]" in message else discord.Color.gold() if "[WARNING]" in message else discord.Color.blue()

                embed = discord.Embed(
                    title="📝 Bot Log",
                    description=f"```{message}```",
                    color=color,
                    timestamp=datetime.now()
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
    datefmt='%Y-%m-%d %H:%M:%S',
    log_colors={
        'DEBUG': 'cyan',
        'INFO': 'green',
        'WARNING': 'yellow',
        'ERROR': 'red',
        'CRITICAL': 'red,bg_white',
    }
)

# Create file handler
file_handler = logging.FileHandler('logs/bot.log', encoding='utf-8')
file_handler.setLevel(logging.INFO)

# Create formatters
file_formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s',
                                 datefmt='%Y-%m-%d %H:%M:%S')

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
logger.info("📝 Log akan disimpan di logs/bot.log")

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
