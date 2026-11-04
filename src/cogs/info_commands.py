import asyncio
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.services.leaderboard import leaderboard_manager
from src.utils.config_manager import config_manager
from src.utils.embed_styles import DISCORD_BLURPLE, DIVIDER, EMOJIS, error_embed
from src.utils.excel_cache import excel_cache
from src.utils.logger import logger
from src.utils.security import PRIVACY_NOTICE, sanitize_input

# Initialize Excel cache


class InfoCog(commands.Cog):
    """Cog exposing privacy, data removal and feedback commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str) -> None:
        embed = error_embed("Error", message)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="privacy", description="Tampilkan ringkasan kebijakan privasi bot")
    async def privacy(self, interaction: discord.Interaction) -> None:
        """Display a summary of the bot's privacy policy"""
        try:
            logger.info(f"{EMOJIS['INFO']} User {interaction.user.id} menjalankan command /privacy")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Record action in leaderboard if available
            try:
                leaderboard_manager.record_action(interaction.user.id, "commands_used")
            except Exception:
                pass

            # Create embed
            embed = discord.Embed(
                title=f"{EMOJIS['INFO']} Kebijakan Privasi NekoDiscount Bot",
                description=f"{PRIVACY_NOTICE}\n\n{DIVIDER}",
                color=DISCORD_BLURPLE,
                timestamp=datetime.datetime.now(),
            )

            # Add reference to remove_my_data command
            embed.add_field(
                name=f"{EMOJIS['SETTINGS']} Menghapus Data",
                value="Gunakan perintah `/remove_my_data` untuk menghapus semua data pribadi Anda dari bot.",
                inline=False,
            )

            embed.set_footer(text="Privasi pengguna adalah prioritas kami")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error pada command /privacy: {e}")
            await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses permintaan Anda.")

    @app_commands.command(name="remove_my_data", description="Hapus semua data pribadi Anda dari bot")
    async def remove_my_data(self, interaction: discord.Interaction) -> None:
        """Delete all personal data for a user"""
        try:
            logger.info(f"{EMOJIS['INFO']} User {interaction.user.id} menjalankan command /remove_my_data")
            await interaction.response.defer(thinking=True, ephemeral=True)

            user_id = str(interaction.user.id)
            deleted_data = False

            # Delete user settings
            if user_id in config_manager.user_settings:
                del config_manager.user_settings[user_id]
                config_manager.save_user_settings()
                deleted_data = True
                logger.info(f"{EMOJIS['SUCCESS']} Deleted user settings for user {user_id}")

            # Delete wishlist data if wishlist module exists
            try:
                from src.services.wishlist import wishlist_manager

                if wishlist_manager.delete_user_wishlist(user_id):
                    deleted_data = True
                    logger.info(f"{EMOJIS['SUCCESS']} Deleted wishlist data for user {user_id}")
            except ImportError:
                logger.warning(
                    f"{EMOJIS['WARNING']} Wishlist module not available when deleting data for user {user_id}"
                )

            # Create response embed
            if deleted_data:
                embed = discord.Embed(
                    title=f"{EMOJIS['SUCCESS']} Data Dihapus",
                    description=f"Semua data pribadi Anda telah dihapus dari NekoDiscount bot.\n\n{DIVIDER}",
                    color=discord.Color.green(),
                    timestamp=datetime.datetime.now(),
                )

                embed.add_field(
                    name=f"{EMOJIS['INFO']} Informasi",
                    value="Data yang dihapus meliputi pengaturan region dan wishlist Anda.",
                    inline=False,
                )

                embed.add_field(
                    name=f"{EMOJIS['SETTINGS']} Kebijakan Privasi",
                    value="Gunakan perintah `/privacy` untuk melihat kebijakan privasi bot.",
                    inline=False,
                )
            else:
                embed = discord.Embed(
                    title=f"{EMOJIS['INFO']} Tidak Ada Data",
                    description=f"Tidak ada data pribadi yang ditemukan untuk dihapus.\n\n{DIVIDER}",
                    color=DISCORD_BLURPLE,
                    timestamp=datetime.datetime.now(),
                )

            embed.set_footer(text="Privasi Anda adalah prioritas kami")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error pada command /remove_my_data: {e}")
            await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses permintaan Anda.")

    @app_commands.command(name="feedback", description="Kirim feedback atau laporan bug")
    @app_commands.describe(message="Pesan feedback atau laporan bug Anda")
    async def feedback(self, interaction: discord.Interaction, message: str) -> None:
        """Send feedback or bug report"""
        try:
            logger.info(f"{EMOJIS['INFO']} User {interaction.user.id} menjalankan command /feedback")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Sanitize input
            sanitized_message = sanitize_input(message)

            if not sanitized_message:
                await self.send_error_embed(interaction, "Pesan feedback tidak boleh kosong.")
                return

            # Log feedback
            logger.info(f"{EMOJIS['FEEDBACK']} Feedback dari user {interaction.user.id}: {sanitized_message}")

            # Store feedback in cache
            feedback_data = [
                {
                    "user_id": str(interaction.user.id),
                    "username": str(interaction.user),
                    "server_id": str(interaction.guild.id if interaction.guild else "DM"),
                    "server_name": interaction.guild.name if interaction.guild else "DM",
                    "feedback": sanitized_message,
                    "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            ]

            # Get existing feedback data from cache
            existing_feedback = await asyncio.to_thread(excel_cache.get_data, "feedback") or []

            # Add new feedback to existing data
            all_feedback = existing_feedback + feedback_data

            # Store in cache with key 'feedback'
            await asyncio.to_thread(excel_cache.save_data, "feedback", all_feedback)
            logger.info(f"{EMOJIS['SUCCESS']} Feedback saved to cache with key 'feedback'")

            # Get admin channel ID (if configured)
            admin_channel_id = config_manager.config.get("ADMIN_CHANNEL_ID")

            # If admin channel is configured, send feedback there
            if admin_channel_id:
                try:
                    admin_channel = interaction.client.get_channel(int(admin_channel_id))
                    if isinstance(admin_channel, discord.abc.Messageable):
                        feedback_embed = discord.Embed(
                            title=f"{EMOJIS['FEEDBACK']} Feedback Baru",
                            description=f"{sanitized_message}\n\n{DIVIDER}",
                            color=DISCORD_BLURPLE,
                            timestamp=datetime.datetime.now(),
                        )

                        feedback_embed.add_field(
                            name=f"{EMOJIS['INFO']} Info Pengirim",
                            value=f"User: {interaction.user.mention}\nID: {interaction.user.id}\nServer: {interaction.guild.name if interaction.guild else 'DM'}",
                            inline=False,
                        )

                        await admin_channel.send(embed=feedback_embed)
                        logger.info(f"{EMOJIS['SUCCESS']} Feedback sent to admin channel")

                except Exception as e:
                    logger.error(f"{EMOJIS['ERROR']} Error saat mengirim feedback ke admin channel: {e}")

            # Send confirmation to user
            embed = discord.Embed(
                title=f"{EMOJIS['SUCCESS']} Feedback Terkirim",
                description=f"Terima kasih atas feedback Anda! Feedback ini telah dicatat dan akan dipertimbangkan untuk pengembangan bot.\n\n{DIVIDER}",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now(),
            )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error pada command /feedback: {e}")
            await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses permintaan Anda.")


async def setup(bot: commands.Bot) -> None:
    """Load the InfoCog into the bot."""
    await bot.add_cog(InfoCog(bot))
