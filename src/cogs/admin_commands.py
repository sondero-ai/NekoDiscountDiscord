import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.utils.discord_webhook import webhook_manager
from src.utils.language_manager import language_manager
from src.utils.logger import logger
from src.utils.security import check_global_permissions, send_permission_error


class AdminCog(commands.Cog):
    """Cog exposing the operator webhook commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="webhook_add", description="Tambahkan webhook Discord untuk notifikasi promo besar")
    @app_commands.describe(
        nama="Nama untuk webhook ini",
        url="URL webhook Discord",
        threshold="Persentase diskon minimum untuk mengaktifkan notifikasi (default: 75)",
        language="Bahasa untuk notifikasi (en/id)",
    )
    async def webhook_add(
        self, interaction: discord.Interaction, nama: str, url: str, threshold: int = 75, language: str = "en"
    ):
        """Add a Discord webhook for big deal notifications"""
        try:
            # Check permissions (bot-wide operator: webhooks are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            logger.info(f"🔍 Pengguna {interaction.user.id} menambahkan webhook '{nama}'")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Validate threshold
            if threshold < 1 or threshold > 100:
                await interaction.followup.send("❌ **Error**: Threshold harus antara 1 dan 100", ephemeral=True)
                return

            # Validate language
            if language not in ["en", "id"]:
                await interaction.followup.send("❌ **Error**: Bahasa harus 'en' atau 'id'", ephemeral=True)
                return

            # Validate URL format
            if not url.startswith("https://discord.com/api/webhooks/"):
                await interaction.followup.send("❌ **Error**: URL Discord webhook tidak valid", ephemeral=True)
                return

            # Add webhook (the manager re-validates the URL and refuses bad ones)
            if not webhook_manager.add_webhook(nama, url, threshold, language):
                await interaction.followup.send(
                    "❌ **Error**: Webhook gagal disimpan, periksa URL-nya.", ephemeral=True
                )
                return

            # Get user's language for response
            user_lang = language_manager.get_user_language(str(interaction.user.id))

            # Create response based on language
            if user_lang == "id":
                embed = discord.Embed(
                    title="✅ Webhook Ditambahkan",
                    description=f"Webhook **{nama}** berhasil ditambahkan",
                    color=discord.Color.green(),
                )
                embed.add_field(
                    name="⚙️ Pengaturan",
                    value=f"• **Bahasa**: {'Indonesia 🇮🇩' if language == 'id' else 'Inggris 🇺🇸'}\n• **Batas Diskon**: {threshold}%",
                    inline=False,
                )
                embed.set_footer(text="Notifikasi akan dikirim untuk diskon yang melebihi batas")
            else:
                embed = discord.Embed(
                    title="✅ Webhook Added",
                    description=f"Webhook **{nama}** successfully added",
                    color=discord.Color.green(),
                )
                embed.add_field(
                    name="⚙️ Settings",
                    value=f"• **Language**: {'Indonesian 🇮🇩' if language == 'id' else 'English 🇺🇸'}\n• **Discount Threshold**: {threshold}%",
                    inline=False,
                )
                embed.set_footer(text="Notifications will be sent for discounts exceeding the threshold")

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Webhook '{nama}' berhasil ditambahkan dengan threshold {threshold}%")

        except Exception as e:
            logger.error(f"❌ Error saat menambahkan webhook: {e}")
            await interaction.followup.send(f"❌ **Error**: {str(e)}", ephemeral=True)

    @app_commands.command(name="webhook_remove", description="Hapus webhook Discord")
    @app_commands.describe(nama="Nama webhook untuk dihapus")
    async def webhook_remove(self, interaction: discord.Interaction, nama: str) -> None:
        """Remove a Discord webhook"""
        try:
            # Check permissions (bot-wide operator: webhooks are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            logger.info(f"🔍 Pengguna {interaction.user.id} menghapus webhook '{nama}'")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Check if webhook exists
            webhooks = webhook_manager.get_webhooks()
            if nama not in webhooks:
                await interaction.followup.send(f"❌ **Error**: Webhook '{nama}' tidak ditemukan", ephemeral=True)
                return

            # Remove webhook
            webhook_manager.remove_webhook(nama)

            # Get user's language for response
            user_lang = language_manager.get_user_language(str(interaction.user.id))

            # Create response based on language
            if user_lang == "id":
                embed = discord.Embed(
                    title="✅ Webhook Dihapus",
                    description=f"Webhook **{nama}** berhasil dihapus",
                    color=discord.Color.green(),
                )
            else:
                embed = discord.Embed(
                    title="✅ Webhook Removed",
                    description=f"Webhook **{nama}** successfully removed",
                    color=discord.Color.green(),
                )

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Webhook '{nama}' berhasil dihapus")

        except Exception as e:
            logger.error(f"❌ Error saat menghapus webhook: {e}")
            await interaction.followup.send(f"❌ **Error**: {str(e)}", ephemeral=True)

    @app_commands.command(name="webhook_list", description="Lihat semua webhook yang terdaftar")
    async def webhook_list(self, interaction: discord.Interaction) -> None:
        """List all configured webhooks"""
        try:
            # Check permissions (bot-wide operator: webhooks are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            logger.info(f"🔍 Pengguna {interaction.user.id} melihat daftar webhook")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Get webhooks
            webhooks = webhook_manager.get_webhooks()

            # Get user's language for response
            user_lang = language_manager.get_user_language(str(interaction.user.id))

            # Create response based on language
            if user_lang == "id":
                title = "📋 Daftar Webhook"
                no_webhooks = "Tidak ada webhook yang dikonfigurasi"
                webhook_count = f"{len(webhooks)} webhook terdaftar"
                last_sent = "Terakhir dikirim"
                never_sent = "Belum pernah digunakan"
            else:
                title = "📋 Webhook List"
                no_webhooks = "No webhooks configured"
                webhook_count = f"{len(webhooks)} webhooks registered"
                last_sent = "Last sent"
                never_sent = "Never sent"

            embed = discord.Embed(
                title=title, description=webhook_count if webhooks else no_webhooks, color=discord.Color.blue()
            )

            # Add fields for each webhook
            for name, config in webhooks.items():
                threshold = config.get("threshold", 75)
                language = config.get("language", "en")
                enabled = config.get("enabled", True)
                last_sent_time = config.get("last_sent")

                # Format last sent time
                if last_sent_time:
                    try:
                        dt = datetime.datetime.fromisoformat(last_sent_time)
                        if user_lang == "id":
                            last_sent_str = f"{last_sent}: {dt.strftime('%d-%m-%Y %H:%M')}"
                        else:
                            last_sent_str = f"{last_sent}: {dt.strftime('%Y-%m-%d %H:%M')}"
                    except Exception:
                        last_sent_str = last_sent
                else:
                    last_sent_str = never_sent

                # Create field
                field_value = (
                    f"• **URL**: {config['url'][:30]}...\n"
                    f"• **Threshold**: {threshold}%\n"
                    f"• **Language**: {'Indonesian 🇮🇩' if language == 'id' else 'English 🇺🇸'}\n"
                    f"• **Enabled**: {'✅' if enabled else '❌'}\n"
                    f"• **{last_sent_str}**"
                )

                embed.add_field(name=f"📮 {name}", value=field_value, inline=False)

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Menampilkan {len(webhooks)} webhook")

        except Exception as e:
            logger.error(f"❌ Error saat menampilkan daftar webhook: {e}")
            await interaction.followup.send(f"❌ **Error**: {str(e)}", ephemeral=True)

    @app_commands.command(name="webhook_test", description="Kirim notifikasi test ke webhook")
    @app_commands.describe(nama="Nama webhook untuk menguji")
    async def webhook_test(self, interaction: discord.Interaction, nama: str) -> None:
        """Send a test notification to a webhook"""
        try:
            # Check permissions (bot-wide operator: webhooks are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            logger.info(f"🔍 Pengguna {interaction.user.id} menguji webhook '{nama}'")
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Check if webhook exists
            webhooks = webhook_manager.get_webhooks()
            if nama not in webhooks:
                await interaction.followup.send(f"❌ **Error**: Webhook '{nama}' tidak ditemukan", ephemeral=True)
                return

            webhook_config = webhooks[nama]
            url = webhook_config.get("url")
            lang = webhook_config.get("language", "en")

            # Create test notification
            if lang == "id":
                title = "🧪 Notifikasi Test"
                description = "Ini adalah notifikasi test untuk memverifikasi webhook bekerja dengan baik."
                footer = "NekoDiscount Bot • Test Notification"
            else:
                title = "🧪 Test Notification"
                description = "This is a test notification to verify the webhook is working correctly."
                footer = "NekoDiscount Bot • Test Notification"

            payload = {
                "title": title,
                "description": description,
                "color": 16776960,  # Yellow
                "timestamp": datetime.datetime.now().isoformat(),
                "footer": {"text": footer},
            }

            # Send test notification
            success = await webhook_manager.send_webhook(url, payload)

            # Get user's language for response
            user_lang = language_manager.get_user_language(str(interaction.user.id))

            # Create response based on language
            if success:
                if user_lang == "id":
                    embed = discord.Embed(
                        title="✅ Test Berhasil",
                        description=f"Notifikasi test berhasil dikirim ke webhook **{nama}**",
                        color=discord.Color.green(),
                    )
                else:
                    embed = discord.Embed(
                        title="✅ Test Successful",
                        description=f"Test notification successfully sent to webhook **{nama}**",
                        color=discord.Color.green(),
                    )
            else:
                if user_lang == "id":
                    embed = discord.Embed(
                        title="❌ Test Gagal",
                        description=f"Gagal mengirim notifikasi test ke webhook **{nama}**",
                        color=discord.Color.red(),
                    )
                    embed.add_field(
                        name="Kemungkinan Alasan",
                        value="• URL webhook tidak valid\n• Webhook dihapus di Discord\n• Masalah jaringan\n• Rate limit Discord",
                        inline=False,
                    )
                else:
                    embed = discord.Embed(
                        title="❌ Test Failed",
                        description=f"Failed to send test notification to webhook **{nama}**",
                        color=discord.Color.red(),
                    )
                    embed.add_field(
                        name="Possible Reasons",
                        value="• Invalid webhook URL\n• Webhook deleted in Discord\n• Network issues\n• Discord rate limits",
                        inline=False,
                    )

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Test webhook untuk '{nama}' {'berhasil' if success else 'gagal'}")

        except Exception as e:
            logger.error(f"❌ Error saat menguji webhook: {e}")
            await interaction.followup.send(f"❌ **Error**: {str(e)}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the AdminCog into the bot."""
    await bot.add_cog(AdminCog(bot))
