from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from src.services.leaderboard import leaderboard_manager
from src.services.scheduler import start_daily_update, stop_daily_update
from src.utils.config_manager import config_manager
from src.utils.logger import logger
from src.utils.security import check_permissions, send_permission_error


class SchedulerCog(commands.Cog):
    """Cog exposing channel subscription commands and owning the daily update loop."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._task: asyncio.Task[None] | None = None

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Start the daily update loop once the bot is connected."""
        if self._task is None or self._task.done():
            self._task = start_daily_update(self.bot)
            logger.info("✅ Scheduler daily update loop started")

    async def cog_unload(self) -> None:
        """Stop the daily update loop."""
        stop_daily_update()
        self._task = None

    @app_commands.command(name="channel_subscribe", description="Berlangganan update promo game harian untuk channel")
    @app_commands.describe(region="Region for game prices (us/id/jp)", language="Language for updates (en/id)")
    async def channel_subscribe(
        self, interaction: discord.Interaction, region: str = "us", language: str = "en"
    ) -> None:
        """Subscribe a channel to daily game deals updates"""
        try:
            # Check permissions
            if not await check_permissions(interaction, "manage_channels"):
                await send_permission_error(interaction)
                return

            logger.info(
                f"🔍 Pengguna {interaction.user.id} berlangganan channel {interaction.channel_id} untuk update harian"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Validate region
            valid_regions = ["us", "id", "jp"]
            if region.lower() not in valid_regions:
                await interaction.followup.send(f"❌ Region tidak valid. Region yang valid: {', '.join(valid_regions)}")
                return

            # Validate language
            valid_languages = ["en", "id"]
            if language.lower() not in valid_languages:
                await interaction.followup.send(
                    f"❌ Bahasa tidak valid. Bahasa yang valid: {', '.join(valid_languages)}"
                )
                return

            # Get subscribed channels from config
            subscribed_channels = config_manager.config.get("SUBSCRIBED_CHANNELS", {})

            # Convert channel_id to string
            channel_id = str(interaction.channel_id)

            # Add or update channel subscription
            subscribed_channels[channel_id] = {
                "region": region.lower(),
                "language": language.lower(),
                "last_update": None,
            }

            # Save to config
            config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
            config_manager.save_config()

            # Create success embed
            embed = discord.Embed(
                title="✅ Berhasil Berlangganan Update Channel",
                description="Channel ini akan menerima update promo game harian dengan pengaturan berikut:",
                color=discord.Color.green(),
            )

            embed.add_field(name="🌐 Region", value=region.upper(), inline=True)
            embed.add_field(name="🔤 Bahasa", value=language.upper(), inline=True)

            # Info how to use personal notifications
            embed.add_field(
                name="💡 Perbedaan dengan /subscribe",
                value="Perintah ini untuk notifikasi channel, sedangkan `/subscribe` untuk notifikasi pribadi.",
                inline=False,
            )

            # Info on how to unsubscribe
            embed.add_field(
                name="ℹ️ Info",
                value="Untuk berhenti berlangganan update channel, gunakan perintah `/channel_unsubscribe`",
                inline=False,
            )

            # Send success message
            await interaction.followup.send(embed=embed)

            # Track action
            leaderboard_manager.record_action(interaction.user.id, "subscriptions")

        except Exception as e:
            logger.error(f"❌ Error saat berlangganan: {e}")
            await interaction.followup.send("❌ Terjadi kesalahan saat mencoba berlangganan. Silakan coba lagi nanti.")

    @app_commands.command(
        name="channel_unsubscribe", description="Berhenti berlangganan update promo game harian di channel ini"
    )
    async def channel_unsubscribe(self, interaction: discord.Interaction) -> None:
        """Unsubscribe a channel from daily game deals updates"""
        try:
            # Check permissions
            if not await check_permissions(interaction, "manage_channels"):
                await send_permission_error(interaction)
                return

            logger.info(
                f"🔍 Pengguna {interaction.user.id} berhenti berlangganan channel {interaction.channel_id} dari update harian"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Get subscribed channels from config
            subscribed_channels = config_manager.config.get("SUBSCRIBED_CHANNELS", {})

            # Convert channel_id to string
            channel_id = str(interaction.channel_id)

            # Check if channel is subscribed
            if channel_id not in subscribed_channels:
                await interaction.followup.send("❌ Channel ini tidak berlangganan update harian")
                return

            # Remove subscription
            del subscribed_channels[channel_id]

            # Save to config
            config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
            config_manager.save_config()

            # Send success message
            embed = discord.Embed(
                title="✅ Berhenti Berlangganan Channel",
                description="Channel ini telah berhenti menerima update promo game harian.",
                color=discord.Color.blue(),
            )

            # Info how to use personal notifications
            embed.add_field(
                name="💡 Notifikasi Pribadi",
                value="Perintah ini hanya untuk notifikasi channel. Untuk mengelola notifikasi pribadi, gunakan `/subscribe` dan `/unsubscribe`.",
                inline=False,
            )

            # Info on how to subscribe again
            embed.add_field(
                name="ℹ️ Info", value="Untuk berlangganan kembali, gunakan perintah `/channel_subscribe`", inline=False
            )

            await interaction.followup.send(embed=embed)

        except Exception as e:
            logger.error(f"❌ Error saat berhenti berlangganan: {e}")
            await interaction.followup.send(
                "❌ Terjadi kesalahan saat mencoba berhenti berlangganan. Silakan coba lagi nanti."
            )


async def setup(bot: commands.Bot) -> None:
    """Load the SchedulerCog into the bot."""
    await bot.add_cog(SchedulerCog(bot))
