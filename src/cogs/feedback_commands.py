import csv
import datetime
import io

import discord
from discord import app_commands
from discord.ext import commands

from src.services.cache import deal_cache
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.logger import logger
from src.utils.security import send_permission_error
from src.utils.theme_manager import get_theme


def _feedback_to_csv(feedback_list):
    """Render feedback entries as CSV text (stdlib only)."""
    columns = ["user_id", "username", "timestamp", "rating", "message"]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for entry in feedback_list:
        writer.writerow({column: entry.get(column, "") for column in columns})
    return buffer.getvalue()


# Define the admin user ID
ADMIN_USER_ID = "619038954154360853"


class FeedbackCommandsCog(commands.Cog):
    """Cog exposing the feedback review and export commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str) -> None:
        """Send an error embed message"""
        embed = discord.Embed(title="❌ Error", description=message, color=discord.Color.red())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="viewfeedback", description="Lihat semua feedback yang telah dikirim (Admin Only)")
    async def viewfeedback(self, interaction: discord.Interaction) -> None:
        """View all feedback (Admin only)"""
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /viewfeedback di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Check if user is the specific admin
            if str(interaction.user.id) != ADMIN_USER_ID:
                logger.warning(f"⚠️ User {interaction.user.id} attempted to use /viewfeedback without permission")
                await send_permission_error(interaction)
                return

            # Get feedback data from cache
            feedback_list = await deal_cache.aget("feedback")

            # Get UI theme
            current_theme = config_manager.config.get("UI_THEME", "colorful")
            theme = get_theme(current_theme)

            if not feedback_list:
                embed = discord.Embed(
                    title="📋 Feedback",
                    description="Belum ada feedback yang dikirimkan.",
                    color=discord.Color.from_rgb(*theme.colors["primary"]),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Create paginated embeds for feedback
            embeds = []

            # Sort feedback by timestamp (newest first)
            try:
                feedback_list = sorted(
                    feedback_list,
                    key=lambda x: datetime.datetime.strptime(x.get("created_at", "2000-01-01"), "%Y-%m-%d %H:%M:%S"),
                    reverse=True,
                )
            except Exception as e:
                logger.error(f"❌ Error sorting feedback: {e}")
                # Continue with unsorted list if sorting fails

            # Create embeds (5 feedback items per page)
            for i in range(0, len(feedback_list), 5):
                chunk = feedback_list[i : i + 5]

                embed = discord.Embed(
                    title=f"📋 Semua Feedback ({i + 1}-{min(i + 5, len(feedback_list))} dari {len(feedback_list)})",
                    description="Menampilkan feedback yang dikirim oleh pengguna.",
                    color=discord.Color.from_rgb(*theme.colors["primary"]),
                )

                for idx, feedback in enumerate(chunk, 1):
                    username = feedback.get("username", "Unknown")
                    user_id = feedback.get("user_id", "Unknown")
                    server = feedback.get("server_name", "Unknown")
                    message = feedback.get("feedback", "No message")
                    created_at = feedback.get("created_at", "Unknown time")

                    embed.add_field(
                        name=f"Feedback #{i + idx}",
                        value=f"**Dari:** {username} (ID: {user_id})\n**Server:** {server}\n**Waktu:** {created_at}\n**Pesan:** {message}",
                        inline=False,
                    )

                embeds.append(embed)

            # Send embeds with pagination if more than one page
            if len(embeds) > 1:
                pagination_view = PaginationView(embeds)
                message = await interaction.followup.send(
                    embed=embeds[0], view=pagination_view, ephemeral=True, wait=True
                )
                pagination_view.message = message
            else:
                await interaction.followup.send(embed=embeds[0], ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada command /viewfeedback: {e}")
            await interaction.followup.send("❌ Terjadi kesalahan saat memproses permintaan Anda.", ephemeral=True)

    @app_commands.command(
        name="exportfeedback", description="Ekspor feedback yang tersimpan dalam cache ke file CSV (Admin Only)"
    )
    async def exportfeedback(self, interaction: discord.Interaction) -> None:
        """Export cached feedback to a CSV file (Admin only)"""
        try:
            logger.info(f"🔍 User {interaction.user.id} menjalankan command /exportfeedback")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Check if user is the specific admin
            if str(interaction.user.id) != ADMIN_USER_ID:
                logger.warning(f"⚠️ User {interaction.user.id} attempted to use /exportfeedback without permission")
                await send_permission_error(interaction)
                return

            # Get feedback data from cache
            feedback_list = await deal_cache.aget("feedback")

            if not feedback_list:
                embed = discord.Embed(
                    title="📋 Feedback Cache",
                    description="Belum ada feedback yang tersimpan dalam cache.",
                    color=discord.Color.from_rgb(
                        *get_theme(config_manager.config.get("UI_THEME", "colorful")).colors["primary"]
                    ),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            try:
                # Build the CSV with the standard library: pandas is not a runtime
                # dependency of this bot.
                csv_text = _feedback_to_csv(feedback_list)

                date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                file = discord.File(
                    io.BytesIO(csv_text.encode()),
                    filename=f"feedback_export_{date_str}.csv",
                )

                # Send the file
                embed = discord.Embed(
                    title="✅ Feedback Exported",
                    description=f"Berhasil mengekspor {len(feedback_list)} feedback ke file CSV.",
                    color=discord.Color.green(),
                    timestamp=datetime.datetime.now(),
                )

                await interaction.followup.send(embed=embed, file=file, ephemeral=True)
                logger.info(f"✅ User {interaction.user.id} successfully exported {len(feedback_list)} feedback items")
            except (OSError, ValueError) as exc:
                logger.error(f"❌ Error: could not build the feedback CSV: {exc}")
                await interaction.followup.send(
                    "❌ Export gagal: file CSV tidak bisa dibuat. Coba lagi nanti.", ephemeral=True
                )

        except Exception as e:
            logger.error(f"❌ Error pada command /exportfeedback: {e}")
            await interaction.followup.send("❌ Terjadi kesalahan saat memproses permintaan Anda.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the FeedbackCommandsCog into the bot."""
    await bot.add_cog(FeedbackCommandsCog(bot))
