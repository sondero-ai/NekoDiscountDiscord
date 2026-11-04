import datetime
import platform

import discord
from discord import app_commands
from discord.ext import commands

from src.services.leaderboard import leaderboard_manager
from src.utils.logger import logger


class GenericCog(commands.Cog):
    """Cog exposing generic utility commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description="Cek latensi bot")
    async def ping(self, interaction: discord.Interaction) -> None:
        """Check bot latency"""
        try:
            logger.info(
                f"🔍 Pengguna {interaction.user.id} menjalankan perintah /ping di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Record action in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            # Calculate latency
            start_time = datetime.datetime.now()
            latency = (datetime.datetime.now() - start_time).total_seconds() * 1000

            # Get websocket latency if available
            websocket_latency = interaction.client.latency * 1000

            # Create embed
            embed = discord.Embed(
                title="🏓 Pong!", description="Pengukuran waktu respons bot", color=discord.Color.green()
            )

            embed.add_field(name="Latensi API", value=f"{latency:.2f} ms", inline=True)

            embed.add_field(name="Latensi Websocket", value=f"{websocket_latency:.2f} ms", inline=True)

            # Add system info
            embed.add_field(
                name="Informasi Sistem",
                value=(
                    f"Python: {platform.python_version()}\n"
                    f"Discord.py: {discord.__version__}\n"
                    f"OS: {platform.system()} {platform.release()}"
                ),
                inline=False,
            )

            await interaction.followup.send(embed=embed)

        except Exception as e:
            logger.error(f"❌ Error pada perintah /ping: {e}")
            await interaction.followup.send("❌ Terjadi kesalahan saat memproses perintah.")


async def setup(bot: commands.Bot) -> None:
    """Load the GenericCog into the bot."""
    await bot.add_cog(GenericCog(bot))
