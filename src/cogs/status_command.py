import asyncio
import datetime
import platform
import time

import discord
import psutil
from discord import app_commands
from discord.ext import commands

from src.services.deal_pipeline import fetch_deals
from src.services.leaderboard import leaderboard_manager
from src.utils.config_manager import config_manager
from src.utils.logger import logger

start_time = time.time()


class StatusCog(commands.Cog):
    """Cog exposing the bot status command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="status", description="Menampilkan status kesehatan bot dan metrik sistem")
    @app_commands.describe(detail="Tampilkan detail teknis lengkap atau ringkasan saja")
    async def status(self, interaction: discord.Interaction, detail: bool = False) -> None:
        """
        Menampilkan status kesehatan bot dan metrik sistem

        Args:
            interaction: Discord interaction
            detail: Whether to show detailed technical information
        """
        try:
            logger.info(f"🔍 User {interaction.user.id} menjalankan command /status dengan detail={detail}")
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Record action in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            # Calculate uptime
            uptime_seconds = int(time.time() - start_time)
            uptime = str(datetime.timedelta(seconds=uptime_seconds))

            # Get system info
            cpu_usage = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            memory_usage = memory.percent
            disk = psutil.disk_usage("/")
            disk_usage = disk.percent

            # Check database (config) access
            config_status = "✅ Good" if config_manager.config else "❌ Error"

            # Check API services with a small timeout
            api_status = {}
            # Test Steam
            status_msg = await interaction.followup.send(
                "🔍 **Mengecek status bot...**\n\n> 🔄 *Mengecek CPU & Memory...*\n> ⏳ *Mengecek koneksi ke API...*\n> ⏳ *Mengecek layanan...*\n\n*Mohon tunggu sebentar~*",
                wait=True,
            )

            try:
                await status_msg.edit(
                    content="🔍 **Mengecek status bot...**\n\n> ✅ *CPU & Memory OK*\n> 🔄 *Mengecek koneksi ke Steam...*\n> ⏳ *Mengecek koneksi ke Epic Games...*\n> ⏳ *Mengecek koneksi ke GOG...*\n\n*Mohon tunggu sebentar~*"
                )
                steam_task = asyncio.create_task(fetch_deals(region="us", limit=1, store_filter="steam"))
                steam_result = await asyncio.wait_for(steam_task, timeout=5.0)
                api_status["Steam"] = "✅ Connected" if len(steam_result) > 0 else "⚠️ No data"
            except TimeoutError:
                api_status["Steam"] = "⚠️ Timeout"
            except Exception as e:
                api_status["Steam"] = f"❌ Error: {str(e)[:50]}"

            # Test Epic Games
            try:
                await status_msg.edit(
                    content="🔍 **Mengecek status bot...**\n\n> ✅ *CPU & Memory OK*\n> ✅ *Steam API OK*\n> 🔄 *Mengecek koneksi ke Epic Games...*\n> ⏳ *Mengecek koneksi ke GOG...*\n\n*Mohon tunggu sebentar~*"
                )
                epic_task = asyncio.create_task(fetch_deals(region="us", limit=1, store_filter="epic"))
                epic_result = await asyncio.wait_for(epic_task, timeout=5.0)
                api_status["Epic Games"] = "✅ Connected" if len(epic_result) > 0 else "⚠️ No data"
            except TimeoutError:
                api_status["Epic Games"] = "⚠️ Timeout"
            except Exception as e:
                api_status["Epic Games"] = f"❌ Error: {str(e)[:50]}"

            # Test GOG
            try:
                await status_msg.edit(
                    content="🔍 **Mengecek status bot...**\n\n> ✅ *CPU & Memory OK*\n> ✅ *Steam API OK*\n> ✅ *Epic Games API OK*\n> 🔄 *Mengecek koneksi ke GOG...*\n\n*Mohon tunggu sebentar~*"
                )
                gog_task = asyncio.create_task(fetch_deals(region="us", limit=1, store_filter="gog"))
                gog_result = await asyncio.wait_for(gog_task, timeout=5.0)
                api_status["GOG"] = "✅ Connected" if len(gog_result) > 0 else "⚠️ No data"
            except TimeoutError:
                api_status["GOG"] = "⚠️ Timeout"
            except Exception as e:
                api_status["GOG"] = f"❌ Error: {str(e)[:50]}"

            # Delete status message
            await status_msg.delete()

            # Create embed based on the detail level requested
            if detail:
                # Detailed technical embed
                embed = discord.Embed(
                    title="🔧 Status Teknis Bot",
                    description="Detail kesehatan sistem dan koneksi API",
                    color=discord.Color.blue(),
                    timestamp=datetime.datetime.now(),
                )

                # System metrics
                embed.add_field(
                    name="📊 Metrik Sistem",
                    value=(
                        f"**CPU Usage**: {cpu_usage}%\n"
                        f"**Memory Usage**: {memory_usage}%\n"
                        f"**Disk Usage**: {disk_usage}%\n"
                        f"**Python Version**: {platform.python_version()}\n"
                        f"**System**: {platform.system()} {platform.release()}\n"
                        f"**Uptime**: {uptime}"
                    ),
                    inline=False,
                )

                # API status
                api_status_text = "\n".join([f"**{k}**: {v}" for k, v in api_status.items()])
                embed.add_field(name="🌐 Status API", value=api_status_text, inline=False)

                # Configuration status
                embed.add_field(
                    name="⚙️ Konfigurasi",
                    value=(
                        f"**Config Manager**: {config_status}\n"
                        f"**Cache Duration**: {config_manager.config.get('CACHE_DURATION', 60)} minutes\n"
                        f"**Default Scan Limit**: {config_manager.config.get('SCAN_LIMIT', 20)} games"
                    ),
                    inline=False,
                )

                # Add bot statistics
                guild_count = len(interaction.client.guilds)
                user_count = sum(guild.member_count or 0 for guild in interaction.client.guilds)

                embed.add_field(
                    name="🌐 Statistik Bot",
                    value=(
                        f"**Servers**: {guild_count}\n"
                        f"**Users**: {user_count}\n"
                        f"**Leaderboard Users**: {len(leaderboard_manager.leaderboard_data)}"
                    ),
                    inline=False,
                )

                # Add footer
                embed.set_footer(text=f"Bot Version: {config_manager.config.get('VERSION', '1.0.0')}")

            else:
                # Simplified status embed
                health_status = (
                    "🟢 Sehat"
                    if all("✅" in status for status in api_status.values())
                    else "🟡 Sebagian Layanan Bermasalah"
                    if any("✅" in status for status in api_status.values())
                    else "🔴 Semua Layanan Bermasalah"
                )

                embed = discord.Embed(
                    title="📡 Status Bot",
                    description=f"Status keseluruhan: **{health_status}**",
                    color=discord.Color.green()
                    if health_status == "🟢 Sehat"
                    else discord.Color.gold()
                    if health_status == "🟡 Sebagian Layanan Bermasalah"
                    else discord.Color.red(),
                    timestamp=datetime.datetime.now(),
                )

                # Add uptime
                embed.add_field(name="⏰ Uptime", value=f"{uptime}", inline=False)

                # API status summary
                api_summary = "\n".join([f"**{k}**: {v}" for k, v in api_status.items()])
                embed.add_field(name="🌐 Status Koneksi API", value=api_summary, inline=False)

                # System health
                system_status = "🟢 Good" if cpu_usage < 80 and memory_usage < 80 and disk_usage < 80 else "🟡 Warning"
                embed.add_field(
                    name="💻 Kesehatan Sistem",
                    value=(f"**Status**: {system_status}\n**CPU**: {cpu_usage}%\n**Memory**: {memory_usage}%"),
                    inline=False,
                )

                # Add footer
                embed.set_footer(
                    text=f"Gunakan /status detail=True untuk informasi lebih detail • v{config_manager.config.get('VERSION', '1.0.0')}"
                )

            # Send the embed
            await interaction.followup.send(embed=embed)
            logger.info(f"✅ Successfully sent status information to user {interaction.user.id}")

        except Exception as e:
            logger.error(f"❌ Error executing status command: {e}")
            await interaction.followup.send(f"❌ Error checking bot status: {str(e)}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the StatusCog into the bot."""
    await bot.add_cog(StatusCog(bot))
