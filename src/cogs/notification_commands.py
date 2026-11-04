import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from src.services.notification_scheduler import start_notification_service, stop_notification_service
from src.utils.embed_styles import EMOJIS, error_embed, success_embed, warning_embed
from src.utils.logger import logger

# Define notification types and their descriptions
NOTIFICATION_TYPES = {
    "free": "Game gratis baru yang tersedia",
    "wishlist": "Game di wishlist kamu yang sedang diskon",
    "all_time_low": "Game yang mencapai harga terendah sepanjang masa",
}


# Function to get notification service
def get_notification_service():
    """Get the initialized notification service instance"""
    from src.services.notification_scheduler import notification_service

    return notification_service


class NotificationCog(commands.Cog):
    """Cog exposing personal notification subscription commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._task: asyncio.Task[None] | None = None

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Start the notification service once the bot is connected."""
        if self._task is None or self._task.done():
            self._task = await start_notification_service(self.bot)
            logger.info("✅ Notification commands registered")

    async def cog_unload(self) -> None:
        """Stop the periodic notification checks."""
        stop_notification_service(self._task)
        self._task = None

    @app_commands.command(name="subscribe", description="Berlangganan notifikasi game deals")
    @app_commands.describe(type="Jenis notifikasi yang ingin kamu terima")
    @app_commands.choices(
        type=[
            app_commands.Choice(name="Game Gratis Baru", value="free"),
            app_commands.Choice(name="Diskon Game Wishlist", value="wishlist"),
            app_commands.Choice(name="Harga Terendah Sepanjang Masa", value="all_time_low"),
            app_commands.Choice(name="Semua Notifikasi", value="all"),
        ]
    )
    async def subscribe(self, interaction: discord.Interaction, type: str = "all") -> None:
        """Command to subscribe to game deal notifications"""
        await interaction.response.defer(ephemeral=True)

        try:
            user_id = str(interaction.user.id)
            channel_id = interaction.channel_id

            # Get notification service
            notification_service = get_notification_service()

            # Check if notification service is initialized
            if not notification_service:
                await interaction.followup.send(
                    embed=error_embed("Service Error", "Layanan notifikasi belum siap. Silakan coba lagi nanti."),
                    ephemeral=True,
                )
                return

            # Subscribe user
            success = await notification_service.subscribe_user(user_id, channel_id, type)

            if success:
                # Determine what they subscribed to for the message
                if type == "all":
                    notification_description = "semua jenis notifikasi"
                else:
                    notification_description = NOTIFICATION_TYPES.get(type, "notifikasi")

                await interaction.followup.send(
                    embed=success_embed(
                        "Berhasil Berlangganan",
                        f"Kamu akan menerima notifikasi untuk {notification_description} di channel ini.\n\n"
                        f"Gunakan `/unsubscribe` jika ingin berhenti berlangganan.",
                    ),
                    ephemeral=True,
                )

                logger.info(f"✅ User {user_id} subscribed to {type} notifications in channel {channel_id}")
            else:
                await interaction.followup.send(
                    embed=error_embed(
                        "Gagal Berlangganan", "Terjadi kesalahan saat mencoba berlangganan. Silakan coba lagi nanti."
                    ),
                    ephemeral=True,
                )

        except Exception as e:
            logger.error(f"❌ Error in subscribe command: {e}")
            await interaction.followup.send(
                embed=error_embed("Error", "Terjadi kesalahan saat memproses permintaan."), ephemeral=True
            )

    @app_commands.command(name="unsubscribe", description="Berhenti berlangganan notifikasi game deals")
    @app_commands.describe(type="Jenis notifikasi yang ingin kamu berhenti langganan (default: semua)")
    @app_commands.choices(
        type=[
            app_commands.Choice(name="Game Gratis Baru", value="free"),
            app_commands.Choice(name="Diskon Game Wishlist", value="wishlist"),
            app_commands.Choice(name="Harga Terendah Sepanjang Masa", value="all_time_low"),
            app_commands.Choice(name="Semua Notifikasi", value="all"),
        ]
    )
    async def unsubscribe(self, interaction: discord.Interaction, type: str = "all") -> None:
        """Command to unsubscribe from game deal notifications"""
        await interaction.response.defer(ephemeral=True)

        try:
            user_id = str(interaction.user.id)

            # Get notification service
            notification_service = get_notification_service()

            # Check if notification service is initialized
            if not notification_service:
                await interaction.followup.send(
                    embed=error_embed("Service Error", "Layanan notifikasi belum siap. Silakan coba lagi nanti."),
                    ephemeral=True,
                )
                return

            # Unsubscribe user
            success = await notification_service.unsubscribe_user(user_id, type)

            if success:
                # Determine what they unsubscribed from for the message
                if type == "all":
                    notification_description = "semua jenis notifikasi"
                else:
                    notification_description = NOTIFICATION_TYPES.get(type, "notifikasi")

                await interaction.followup.send(
                    embed=success_embed(
                        "Berhasil Berhenti Berlangganan",
                        f"Kamu telah berhenti berlangganan {notification_description}.\n\n"
                        f"Gunakan `/subscribe` jika ingin berlangganan kembali.",
                    ),
                    ephemeral=True,
                )

                logger.info(f"✅ User {user_id} unsubscribed from {type} notifications")
            else:
                await interaction.followup.send(
                    embed=warning_embed("Tidak Berlangganan", "Kamu tidak berlangganan notifikasi apapun saat ini."),
                    ephemeral=True,
                )

        except Exception as e:
            logger.error(f"❌ Error in unsubscribe command: {e}")
            await interaction.followup.send(
                embed=error_embed("Error", "Terjadi kesalahan saat memproses permintaan."), ephemeral=True
            )

    @app_commands.command(name="notification_status", description="Cek status langganan notifikasi kamu")
    async def notification_status(self, interaction: discord.Interaction) -> None:
        """Command to check subscription status"""
        await interaction.response.defer(ephemeral=True)

        try:
            user_id = str(interaction.user.id)

            # Get notification service
            notification_service = get_notification_service()

            # Check if notification service is initialized
            if not notification_service:
                await interaction.followup.send(
                    embed=error_embed("Service Error", "Layanan notifikasi belum siap. Silakan coba lagi nanti."),
                    ephemeral=True,
                )
                return

            # Get subscription data
            user_subscription = notification_service.subscribed_users.get(user_id)

            if not user_subscription:
                await interaction.followup.send(
                    embed=warning_embed(
                        "Tidak Berlangganan",
                        "Kamu tidak berlangganan notifikasi apapun saat ini.\n\n"
                        "Gunakan `/subscribe` untuk mulai berlangganan notifikasi.",
                    ),
                    ephemeral=True,
                )
                return

            # Create subscription status embed
            status_embed = discord.Embed(
                title=f"{EMOJIS['NOTIFICATIONS']} Status Notifikasi",
                description="Status langganan notifikasi kamu saat ini:",
                color=discord.Color.blue(),
            )

            # Get subscribed types
            subscribed_types = user_subscription.get("types", [])
            channel_id = user_subscription.get("channel_id")

            # Add field for channel
            if channel_id:
                channel = interaction.guild.get_channel(channel_id) if interaction.guild else None
                channel_name = f"#{channel.name}" if channel else f"Unknown Channel ({channel_id})"
                status_embed.add_field(name="📬 Channel Notifikasi", value=channel_name, inline=False)

            # Add subscribed types
            status_value = ""
            for ntype, description in NOTIFICATION_TYPES.items():
                if ntype in subscribed_types:
                    status_value += f"✅ **{description}**\n"
                else:
                    status_value += f"❌ {description}\n"

            status_embed.add_field(
                name="🔔 Jenis Notifikasi", value=status_value or "Tidak ada notifikasi yang diaktifkan", inline=False
            )

            # Add management instructions
            status_embed.add_field(
                name="⚙️ Kelola Notifikasi",
                value=("• `/subscribe` - Berlangganan notifikasi\n• `/unsubscribe` - Berhenti berlangganan"),
                inline=False,
            )

            await interaction.followup.send(embed=status_embed, ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error in notification_status command: {e}")
            await interaction.followup.send(
                embed=error_embed("Error", "Terjadi kesalahan saat memproses permintaan."), ephemeral=True
            )


async def setup(bot: commands.Bot) -> None:
    """Load the NotificationCog into the bot."""
    await bot.add_cog(NotificationCog(bot))
