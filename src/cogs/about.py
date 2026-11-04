import datetime
import platform

import discord
import psutil
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.services.leaderboard import leaderboard_manager
from src.utils.config_manager import config_manager
from src.utils.logger import logger


class AboutCog(commands.Cog):
    """Cog exposing the /about command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="about", description="Informasi tentang NekoDiscount Bot")
    async def about_command(self, interaction: discord.Interaction) -> None:
        """Display information about the bot in a more visually appealing format"""
        try:
            logger.info(f"🔍 User {interaction.user.id} menjalankan command /about")
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Record action in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            # Get bot info
            version = config_manager.config.get("VERSION", "2.0")
            author = "NekoTeam"
            creation_date = "Mei 2025"

            # Get system information
            uptime = datetime.datetime.now() - datetime.datetime.fromtimestamp(psutil.boot_time())
            uptime_str = f"{uptime.days} hari, {uptime.seconds // 3600} jam"
            memory_usage = psutil.virtual_memory().percent
            cpu_usage = psutil.cpu_percent()

            # Create main embed using constants
            embed = discord.Embed(
                title="✨ NekoDiscount Bot",
                description=(
                    "\n**Bot Diskon Game #1 di Indonesia!**\n"
                    "Membantu kamu menemukan promo & diskon game terbaik dari berbagai platform.\n"
                    "\n─────────────────────────────"
                ),
                color=discord.Color.from_rgb(*EmbedColors.BLURPLE),
                timestamp=datetime.datetime.now(),
            )

            # Add bot info section
            embed.add_field(
                name="__🤖 Tentang Bot__",
                value=(
                    f"• **Versi:** v{version}\n"
                    f"• **Dibuat oleh:** {author}\n"
                    f"• **Sejak:** {creation_date}\n"
                    f"• **Library:** Discord.py {discord.__version__}\n"
                    f"• **Status:** 🟢 Online"
                ),
                inline=False,
            )

            # Add technical info
            embed.add_field(
                name="__⚙️ Sistem__",
                value=(
                    f"• **Python:** {platform.python_version()}\n"
                    f"• **Platform:** {platform.system()} {platform.release()}\n"
                    f"• **Uptime:** {uptime_str}\n"
                    f"• **Memory:** {memory_usage}%\n"
                    f"• **CPU:** {cpu_usage}%"
                ),
                inline=False,
            )

            # Add supported platforms
            embed.add_field(
                name="__🏪 Platform Game__",
                value=("🎯 **Steam** | 🌟 **Epic Games** | 🎲 **GOG** | 🎮 **Origin** | 🎯 **Uplay**"),
                inline=False,
            )

            # Add statistics
            client = interaction.client
            cmd_count = len(client.tree.get_commands()) if isinstance(client, commands.Bot) else 0
            embed.add_field(
                name="__📊 Statistik__",
                value=(
                    f"• **Perintah:** {cmd_count}\n"
                    f"• **Server:** {len(client.guilds)}\n"
                    f"• **Pengguna:** {sum(g.member_count or 0 for g in client.guilds)}\n"
                    f"• **Database:** Cache + JSON\n"
                    f"• **Bahasa:** 🇮🇩 ID, 🇺🇸 EN"
                ),
                inline=False,
            )

            # Add features section
            embed.add_field(
                name="__✨ Fitur Utama__",
                value=(
                    "🔍 Cari promo multi-store\n"
                    "🌍 Harga regional\n"
                    "🔔 Notifikasi wishlist\n"
                    "🏆 Leaderboard promo\n"
                    "📈 Lacak harga\n"
                    "🎮 Rekomendasi game"
                ),
                inline=True,
            )
            embed.add_field(
                name="__💎 Fitur Premium__",
                value=(
                    "⚡ Early access notifikasi\n"
                    "🔍 Filter lanjutan\n"
                    "📊 Analitik harga\n"
                    "🎯 Custom alert\n"
                    "📱 Notifikasi mobile"
                ),
                inline=True,
            )

            # Add links
            invite_link = (
                "https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&scope=bot&permissions=274878220352"
            )
            support_link = "https://discord.gg/yoursupportserver"
            website_link = "https://nekodiscount.com"

            embed.add_field(
                name="__🔗 Link Penting__",
                value=(
                    f"[Invite Bot]({invite_link}) | [Support]({support_link}) | [Website]({website_link})\n"
                    "Laporkan bug: gunakan `/feedback`"
                ),
                inline=False,
            )

            # Add a visual separator
            embed.add_field(name="─────────────────────────────", value="\u200b", inline=False)

            # Add footer and thumbnail
            embed.set_footer(text=f"NekoDiscount Bot v{version} • Diskon game setiap hari!")
            embed.set_thumbnail(url="https://i.imgur.com/your-bot-icon.png")

            # Send response
            await interaction.followup.send(embed=embed)
            logger.info(f"✅ Successfully sent about information to user {interaction.user.id}")

        except Exception as e:
            logger.error(f"❌ Error pada command /about: {e}")
            await interaction.followup.send("❌ Terjadi kesalahan saat memproses perintah.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the AboutCog into the bot."""
    await bot.add_cog(AboutCog(bot))
