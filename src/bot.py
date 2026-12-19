"""Core bot client for the NekoDiscount Discord bot.

Holds :class:`NekoBot`, its cog loading logic, the gateway event handlers and
the :func:`run_bot` entry point used by ``main.py``.
"""

from __future__ import annotations

import asyncio
import logging
import pkgutil
import traceback
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.constants.defaults import DEFAULTS
from src.constants.emojis import Emojis
from src.services.cache import deal_cache
from src.utils.config_manager import config_manager
from src.utils.embed_styles import BOT_ICON_URL, DIVIDER
from src.utils.heartbeat import start_heartbeat_loop, write_heartbeat
from src.utils.language_manager import language_manager
from src.utils.logger import log_event, logger, setup_discord_logging
from src.utils.rate_limiter import rate_limiter
from src.utils.theme_manager import setup_theme


def global_exception_handler(loop: asyncio.AbstractEventLoop, context: dict) -> None:
    """Log unhandled event loop exceptions, highlighting webhook errors."""
    exception = context.get("exception")
    if isinstance(exception, discord.errors.HTTPException) and exception.code == 10015:
        print(f"WEBHOOK ERROR CAUGHT: {exception}")
        print(f"Error context: {context}")
        print(f"Error details: {traceback.format_exc()}")
    else:
        print(f"Unhandled exception: {context}")


class NekoCommandTree(app_commands.CommandTree):
    """Command tree that applies the bot-wide rate limit before every command."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        bot = self.client
        if isinstance(bot, NekoBot):
            return await bot.rate_limit_check(interaction)
        return True

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        bot = self.client
        if isinstance(bot, NekoBot):
            await bot.on_app_command_error(interaction, error)
        else:
            raise error


class NekoBot(commands.Bot):
    """Main bot class for NekoDiscount Bot"""

    _heartbeat_task: asyncio.Task | None = None

    async def setup_hook(self) -> None:
        """Initialize bot components, load every cog and sync the command tree."""
        try:
            # Initialize Discord logging if admin channel is configured
            admin_channel_id = config_manager.config.get("ADMIN_CHANNEL_ID")
            if admin_channel_id:
                setup_discord_logging(self, int(admin_channel_id))
                logger.info(f"📝 Discord logging enabled for channel ID {admin_channel_id}")
            else:
                logger.warning("⚠️ Admin channel ID not configured. Discord logging disabled.")

            # The cache singleton defaults to 15 minutes; CACHE_TTL in the config was never
            # read, so every /cek after a quiet quarter hour paid a full store scan.
            deal_cache.ttl_seconds = int(config_manager.config.get("CACHE_TTL", DEFAULTS.CACHE_TTL_SECONDS))
            log_event(logger, "cache_ttl_applied", ttl_seconds=deal_cache.ttl_seconds)

            # Initialize theme from config
            theme_name = config_manager.config.get("UI_THEME", "colorful")
            setup_theme(theme_name)
            logger.info(f"🎨 UI theme set to: {theme_name}")

            # Check language manager loaded correctly
            language_count = len(language_manager.get_available_languages())
            logger.info(f"🌐 Language manager loaded with {language_count} languages")

            # Load cogs and their commands
            await self.load_cogs()

            # Sync application commands
            synced = await self.tree.sync()
            logger.info(f"✅ Slash commands synced: {len(synced)} commands")

        except Exception as e:
            logger.error(f"❌ Error during setup: {e}")
            traceback.print_exc()

    async def load_cogs(self) -> None:
        """Load every module in ``src/cogs`` as an extension.

        A failing cog is logged and skipped so the rest of the bot still starts.
        """
        cogs_path = Path(__file__).resolve().parent / "cogs"
        modules = sorted(pkgutil.iter_modules([str(cogs_path)]), key=lambda module: module.name)

        for module in modules:
            extension = f"src.cogs.{module.name}"
            try:
                await self.load_extension(extension)
                logger.info(f"✅ Loaded cog extension: {module.name}")
            except Exception as e:
                logger.error(f"❌ Failed to load cog {module.name}: {e}")
                traceback.print_exc()

    async def on_ready(self) -> None:
        """Called when the bot is ready"""
        logger.info(f"✅ Bot {self.user} is active!")
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="🎮 Game Deals | /help"),
            status=discord.Status.online,
        )

        # Log bot statistics
        guild_count = len(self.guilds)
        user_count = sum(guild.member_count or 0 for guild in self.guilds)
        logger.info(f"📊 Bot is active in {guild_count} servers with {user_count} total users")

        # Liveness marker for the healthcheck: process up != gateway session alive.
        write_heartbeat(user=str(self.user), guilds=guild_count, users=user_count)
        if self._heartbeat_task is None or self._heartbeat_task.done():
            self._heartbeat_task = start_heartbeat_loop()

    async def on_guild_join(self, guild: discord.Guild) -> None:
        """Called when the bot joins a new server"""
        logger.info(f"{Emojis.SUCCESS} Bot joined a new guild: {guild.name} (ID: {guild.id})")

        # Find a default channel to send welcome message
        default_channel = None
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                default_channel = channel
                break

        if default_channel:
            # Get current version
            version = config_manager.config.get("VERSION", "2.0")

            welcome_embed = discord.Embed(
                title=f"{Emojis.DEALS} NekoDiscount Bot - Game Deals #1 di Indonesia",
                description=(
                    f"## Selamat datang di {guild.name}! 👋\n\n"
                    "Saya adalah bot yang akan membantu kamu menemukan promo game terbaik dari berbagai platform gaming.\n\n"
                    f"{DIVIDER}"
                ),
                color=discord.Color.from_rgb(*EmbedColors.BLURPLE),
            )

            welcome_embed.add_field(
                name=f"{Emojis.DEALS} **Fitur Utama**",
                value=(
                    "• `/cek` - Lihat semua promo game terbaru\n"
                    "• `/gratis` - Temukan game yang sedang gratis\n"
                    "• `/diskon` - Filter game dengan diskon besar\n"
                    "• `/steam` - Lihat promo game di Steam\n"
                    "• `/epic` - Lihat promo game di Epic Games\n"
                    "• `/gog` - Lihat promo game di GOG\n"
                    "• `/wishlist` - Kelola wishlist game kamu"
                ),
                inline=True,
            )

            welcome_embed.add_field(
                name=f"{Emojis.SETTINGS} **Setup Awal**",
                value=(
                    "• `/setregion` - Set region harga (default: US)\n"
                    "• `/language` - Set bahasa (ID/EN)\n"
                    "• `/subscribe` - Dapatkan notifikasi pribadi\n"
                    "• `/channel_subscribe` - Dapatkan update harian di channel\n"
                    "• `/help` - Lihat semua perintah"
                ),
                inline=True,
            )

            welcome_embed.add_field(
                name=f"{Emojis.NOTIFICATIONS} **Sistem Notifikasi**",
                value=(
                    "• Gunakan `/subscribe` untuk notifikasi pribadi\n"
                    "• Dapatkan notifikasi game gratis baru\n"
                    "• Dapatkan notifikasi diskon untuk game di wishlist\n"
                    "• Dapatkan notifikasi harga terendah sepanjang masa\n"
                    "• Gunakan `/channel_subscribe` untuk update channel"
                ),
                inline=False,
            )

            # Add a call-to-action message
            welcome_embed.add_field(
                name=f"{Emojis.START} **Mulai Sekarang**",
                value="Ketik `/help` untuk melihat semua perintah atau `/cek` untuk langsung melihat promo game terbaru!",
                inline=False,
            )

            # Add guild stats
            welcome_embed.add_field(
                name=f"{Emojis.STATS} **Statistik**",
                value=f"Bot aktif di {len(self.guilds)} server dengan {sum(g.member_count or 0 for g in self.guilds)} pengguna",
                inline=False,
            )

            welcome_embed.set_footer(
                text=f"NekoDiscount Bot v{version} • Dibuat dengan ❤️ oleh NekoTeam", icon_url=BOT_ICON_URL
            )

            welcome_embed.set_thumbnail(url=BOT_ICON_URL)

            try:
                await default_channel.send(embed=welcome_embed)
                logger.info(f"{Emojis.SUCCESS} Sent welcome message to {guild.name} in channel {default_channel.name}")
            except Exception as e:
                logger.error(f"{Emojis.ERROR} Failed to send welcome message to guild {guild.name}: {e}")

    async def rate_limit_check(self, interaction: discord.Interaction) -> bool:
        """Global slash-command gate: rate limit the user, then log the usage.

        Wired as ``tree.interaction_check`` in :meth:`setup_hook`. Returning
        False aborts command execution; the limiter already told the user why.
        """
        command_name = interaction.command.name if interaction.command else "unknown"
        user_id = str(interaction.user.id)

        can_proceed = await rate_limiter.apply_rate_limit(interaction, command_name)
        if not can_proceed:
            return False

        logger.info(f"🔍 User {user_id} used /{command_name} command in server {interaction.guild_id}")
        return True

    async def on_app_command_error(self, interaction: discord.Interaction, error: Exception) -> None:
        """Handle application command errors (wired as ``tree.on_error``)."""
        if isinstance(error, discord.app_commands.errors.CommandOnCooldown):
            # Handle cooldown errors
            error_embed = discord.Embed(
                title=f"{Emojis.TIME} Cooldown",
                description=f"Command sedang dalam cooldown. Coba lagi dalam {error.retry_after:.1f} detik.",
                color=discord.Color.from_rgb(*EmbedColors.ERROR),
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)
        else:
            # Boundary: an unexpected command failure is logged once, with its traceback,
            # and the user only sees a generic message.
            command_name = interaction.command.name if interaction.command else "unknown"
            log_event(
                logger,
                "command_failed",
                level=logging.ERROR,
                command=command_name,
                user=getattr(interaction.user, "id", None),
                guild=getattr(interaction.guild, "id", None),
                error=type(error).__name__,
                detail=str(error),
                exc_info=True,
            )

            # Notify user
            try:
                error_embed = discord.Embed(
                    title=f"{Emojis.ERROR} Error",
                    description="Terjadi kesalahan saat menjalankan perintah. Administrator bot telah diberitahu.",
                    color=discord.Color.from_rgb(*EmbedColors.ERROR),
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
            except discord.errors.InteractionResponded:
                try:
                    error_embed = discord.Embed(
                        title=f"{Emojis.ERROR} Error",
                        description="Terjadi kesalahan saat menjalankan perintah. Administrator bot telah diberitahu.",
                        color=discord.Color.from_rgb(*EmbedColors.ERROR),
                    )
                    await interaction.followup.send(embed=error_embed, ephemeral=True)
                except Exception:
                    pass


def run_bot() -> None:
    """Run the NekoDiscount bot with error handling"""
    try:
        # Configure logging
        logger.info("🚀 Bot NekoDiscount sedang memulai...")
        logger.info("📝 Log akan disimpan di logs/bot.log")

        # Set up error handling for the event loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.set_exception_handler(global_exception_handler)

        # Create bot instance with intents
        intents = discord.Intents.default()
        intents.message_content = True
        bot = NekoBot(command_prefix="!", intents=intents, tree_cls=NekoCommandTree)

        # Get token from config manager
        token = config_manager.token
        if not token:
            logger.error("❌ Token Discord tidak ditemukan di file .env atau config.json")
            return

        # Run the bot
        bot.run(token, log_handler=None)
    except Exception as e:
        logger.critical(f"❌ Bot gagal dimulai: {e}")
        traceback.print_exc()
