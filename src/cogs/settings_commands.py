import json
import os

import discord
from discord import app_commands
from discord.ext import commands

from src.locales import get_message
from src.services.user_preferences import (
    CURRENCY_LABELS,
    VALID_REGIONS,
    VALID_THEMES,
    set_language,
    set_min_discount,
    set_region,
    set_scan_limit,
    set_theme,
)
from src.ui.autocomplete import language_autocomplete
from src.ui.embeds import send_error
from src.ui.theme_preview import theme_preview_embed
from src.utils.config_display import describe_config_changes
from src.utils.config_manager import config_manager
from src.utils.language_manager import language_manager
from src.utils.logger import logger
from src.utils.security import (
    check_global_permissions,
    sanitize_input,
    send_permission_error,
)
from src.utils.theme_manager import get_theme, setup_theme


class SettingsCog(commands.Cog):
    """Cog exposing user and bot configuration commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="language", description="Atur bahasa pilihan kamu (id/en)")
    @app_commands.describe(bahasa="Bahasa pilihan kamu")
    @app_commands.autocomplete(bahasa=language_autocomplete)
    async def language(self, interaction: discord.Interaction, bahasa: str) -> None:
        """Set your preferred language"""
        try:
            logger.info(f"🔍 Pengguna {interaction.user.id} menjalankan perintah /language dengan bahasa '{bahasa}'")
            await interaction.response.defer(thinking=True, ephemeral=True)

            user_id = str(interaction.user.id)
            current_lang = language_manager.get_user_language(user_id)

            if not set_language(user_id, bahasa):
                await send_error(
                    interaction,
                    get_message(
                        "error.invalid_language",
                        current_lang,
                        languages=", ".join(language_manager.get_available_languages()),
                    ),
                    current_lang,
                )
                return

            # Use the new language for the response
            embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', bahasa)}",
                description=get_message("success.language_set", bahasa),
                color=discord.Color.green(),
            )
            embed.set_footer(text=get_message("footer.language_set", bahasa))

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Bahasa untuk pengguna {user_id} diatur ke {bahasa}")

        except Exception as e:
            logger.error(f"❌ Error saat mengatur bahasa: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await send_error(interaction, get_message("error.generic", lang), lang)

    @app_commands.command(name="setregion", description="Atur region mata uang untuk harga game (us/id/jp)")
    @app_commands.describe(kode_region="Kode region: us (USD), id (IDR), jp (JPY)")
    async def setregion(self, interaction: discord.Interaction, kode_region: str) -> None:
        """Set your currency region"""
        try:
            logger.info(
                f"🔍 Pengguna {interaction.user.id} menjalankan perintah /setregion dengan region '{kode_region}'"
            )
            await interaction.response.defer(thinking=True, ephemeral=True)

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            region = await set_region(user_id, kode_region)
            if region is None:
                await send_error(
                    interaction, get_message("error.invalid_region", lang, regions=", ".join(VALID_REGIONS)), lang
                )
                return

            # Create response based on language
            embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', lang)}",
                description=get_message(
                    "success.region_set", lang, region=region.upper(), currency=CURRENCY_LABELS[region]
                ),
                color=discord.Color.green(),
            )
            embed.add_field(
                name=f"📢 {get_message('field.info', lang)}",
                value=get_message("info.cache_cleared", lang),
                inline=False,
            )
            embed.set_footer(text=get_message("footer.currency_format", lang))

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Region untuk pengguna {user_id} diatur ke {region}")

        except Exception as e:
            logger.error(f"❌ Error saat mengatur region: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await send_error(interaction, get_message("error.generic", lang), lang)

    @app_commands.command(name="setdiscount", description="Atur persentase minimum diskon untuk promo")
    @app_commands.describe(persen="Nilai persentase diskon minimum (1-100)")
    async def setdiscount(self, interaction: discord.Interaction, persen: int) -> None:
        """Set minimum discount percentage"""
        try:
            logger.info(f"🔍 Pengguna {interaction.user.id} menjalankan perintah /setdiscount dengan nilai {persen}")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Check permission (bot-wide operator: these settings are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            await interaction.response.defer(thinking=True, ephemeral=True)

            if not set_min_discount(persen):
                await send_error(interaction, get_message("error.invalid_discount", lang), lang)
                return

            # Create success embed
            embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', lang)}",
                description=get_message("success.discount_set", lang, percent=persen),
                color=discord.Color.green(),
            )

            embed.add_field(
                name=f"ℹ️ {get_message('field.info', lang)}",
                value=get_message("field.notes", lang)
                if lang == "id"
                else "Games with discounts below this value will not be displayed when searching for deals. This setting applies to all users.",
                inline=False,
            )

            embed.set_footer(text=get_message("footer.settings_saved", lang))

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Minimum diskon diperbarui ke {persen}%")

        except Exception as e:
            logger.error(f"❌ Error pada perintah /setdiscount: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await send_error(interaction, get_message("error.generic", lang), lang)

    @app_commands.command(name="setscan", description="Atur jumlah hasil scan per toko (maksimal 100)")
    @app_commands.describe(limit="Jumlah hasil maksimum per store (1-100)")
    async def setscan(self, interaction: discord.Interaction, limit: int) -> None:
        """Set scan results limit"""
        try:
            logger.info(f"🔍 Pengguna {interaction.user.id} menjalankan perintah /setscan dengan nilai {limit}")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Check permission (bot-wide operator: these settings are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            await interaction.response.defer(thinking=True, ephemeral=True)

            if not set_scan_limit(limit):
                await send_error(interaction, get_message("error.invalid_scan_limit", lang), lang)
                return

            # Create success embed
            embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', lang)}",
                description=get_message("success.scan_limit_set", lang, limit=limit),
                color=discord.Color.green(),
            )

            embed.add_field(
                name=f"ℹ️ {get_message('field.info', lang)}",
                value=get_message("field.notes", lang)
                if lang == "id"
                else "This setting determines the maximum number of results fetched from each store (Steam, Epic, GOG). Higher values provide more results but take longer.",
                inline=False,
            )

            embed.set_footer(text=get_message("footer.settings_saved", lang))

            await interaction.followup.send(embed=embed, ephemeral=True)
            logger.info(f"✅ Limit scan diperbarui ke {limit}")

        except Exception as e:
            logger.error(f"❌ Error pada perintah /setscan: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await send_error(interaction, get_message("error.generic", lang), lang)

    @app_commands.command(name="settheme", description="Ubah tema UI bot (hanya admin)")
    @app_commands.describe(tema="Tema UI (colorful, dark, minimal)")
    async def settheme(self, interaction: discord.Interaction, tema: str) -> None:
        """Set UI theme"""
        try:
            logger.info(f"🎨 Pengguna {interaction.user.id} menjalankan perintah /settheme dengan parameter {tema}")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Check permission (bot-wide operator: these settings are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            # Sanitize input
            tema = sanitize_input(tema)

            if tema.lower() not in VALID_THEMES:
                await interaction.response.send_message(
                    get_message("error.invalid_theme", lang, themes=", ".join(VALID_THEMES)), ephemeral=True
                )
                return

            await interaction.response.defer(thinking=True, ephemeral=True)

            # Update theme
            tema_name = tema.lower()
            try:
                # Update the theme in memory
                setup_theme(tema_name)
                set_theme(tema_name)

                # Show example embed with new theme
                tema_obj = get_theme(tema_name)

                example_embed = theme_preview_embed(tema_obj, lang)

                await interaction.followup.send(embed=example_embed, ephemeral=True)
                logger.info(f"✅ Tema diubah ke {tema_name}")

            except Exception as e:
                logger.error(f"❌ Error saat mengatur tema: {e}")
                await interaction.followup.send(f"❌ {get_message('error.generic', lang)}: {str(e)}", ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada perintah /settheme: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            try:
                await interaction.followup.send(f"⚠️ {get_message('error.generic', lang)}", ephemeral=True)
            except Exception:
                pass

    @app_commands.command(name="reload_config", description="Muat ulang konfigurasi dari config.json (hanya admin)")
    async def reload_config(self, interaction: discord.Interaction) -> None:
        """Reload configuration"""
        try:
            logger.info(f"🔄 Pengguna {interaction.user.id} menjalankan perintah /reload_config")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Check permission (bot-wide operator: these settings are process-global)
            if not await check_global_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            await interaction.response.defer(thinking=True, ephemeral=True)

            old_config = config_manager.config.copy()

            try:
                # The loaders return fresh state; it has to be assigned back or the
                # command reloads nothing and reports "no changes" forever.
                config_manager.config = config_manager._load_config()
                config_manager.user_settings = config_manager._load_user_settings()
                if os.getenv("MIN_DISCOUNT") is None:
                    config_manager.min_discount = config_manager._coerce_min_discount(
                        config_manager.config.get("MIN_DISCOUNT")
                    )

                changes = describe_config_changes(old_config, config_manager.config)

                if changes:
                    summary = "\n".join(changes)
                    await interaction.followup.send(
                        f"✅ {get_message('success.config_reloaded', lang)}\n\n{summary}", ephemeral=True
                    )
                else:
                    await interaction.followup.send(
                        f"✅ {get_message('success.config_reloaded', lang)}", ephemeral=True
                    )

                logger.info("✅ Konfigurasi berhasil dimuat ulang")

            except FileNotFoundError:
                await interaction.followup.send(f"❌ {get_message('error.config_not_found', lang)}", ephemeral=True)
                logger.error("❌ File config.json tidak ditemukan selama proses reload")

            except json.JSONDecodeError:
                await interaction.followup.send(f"❌ {get_message('error.config_invalid', lang)}", ephemeral=True)
                logger.error("❌ Format JSON tidak valid di config.json selama proses reload")

        except Exception as e:
            logger.error(f"❌ Error saat reload config: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            try:
                await interaction.followup.send(f"❌ {get_message('error.generic', lang)}: {str(e)}", ephemeral=True)
            except Exception:
                pass


async def setup(bot: commands.Bot) -> None:
    """Load the SettingsCog into the bot."""
    await bot.add_cog(SettingsCog(bot))
