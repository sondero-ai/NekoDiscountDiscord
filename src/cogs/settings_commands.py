import datetime
import json
import os

import discord
from discord import app_commands
from discord.ext import commands

from src.locales import get_message
from src.utils.config_manager import config_manager
from src.utils.excel_cache import ExcelCache
from src.utils.language_manager import language_manager
from src.utils.logger import logger
from src.utils.security import (
    check_global_permissions,
    sanitize_input,
    send_permission_error,
)
from src.utils.theme_manager import get_theme, setup_theme

# Config keys whose values are credentials and must never be echoed back to Discord.
SENSITIVE_KEY_MARKERS = ("TOKEN", "WEBHOOK", "SECRET", "PASSWORD", "API_KEY", "PRIVATE_KEY")


def is_sensitive_key(key: str) -> bool:
    """Return True when a config key holds a credential."""
    return any(marker in key.upper() for marker in SENSITIVE_KEY_MARKERS)


def format_config_value(key: str, value: object) -> str:
    """Render a config value for display, masking credentials."""
    if is_sensitive_key(key):
        return "`<redacted>`"
    return f"`{value}`"


async def language_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Provide autocomplete suggestions for languages"""
    languages = {"en": "English 🇺🇸", "id": "Indonesian 🇮🇩"}

    if current:
        # Filter based on current input
        filtered_langs = {
            code: name
            for code, name in languages.items()
            if current.lower() in code.lower() or current.lower() in name.lower()
        }
    else:
        filtered_langs = languages

    # Convert to choices format
    choices = [app_commands.Choice(name=name, value=code) for code, name in filtered_langs.items()]

    return choices[:25]  # Discord limits to 25 choices


class SettingsCog(commands.Cog):
    """Cog exposing user and bot configuration commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str, lang: str = "en") -> None:
        """Send an error message as an ephemeral message"""
        embed = discord.Embed(
            title=f"❌ {get_message('embed.error_title', lang)}", description=message, color=discord.Color.red()
        )
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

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

            # Validate language
            available_langs = language_manager.get_available_languages()
            if bahasa not in available_langs:
                await self.send_error_embed(
                    interaction,
                    get_message("error.invalid_language", current_lang, languages=", ".join(available_langs)),
                    current_lang,
                )
                return

            # Set user language
            success = language_manager.set_user_language(user_id, bahasa)

            if success:
                # Use the new language for the response
                embed = discord.Embed(
                    title=f"✅ {get_message('embed.success_title', bahasa)}",
                    description=get_message("success.language_set", bahasa),
                    color=discord.Color.green(),
                )
                embed.set_footer(text=get_message("footer.language_set", bahasa))

                await interaction.followup.send(embed=embed, ephemeral=True)
                logger.info(f"✅ Bahasa untuk pengguna {user_id} diatur ke {bahasa}")
            else:
                await self.send_error_embed(interaction, get_message("error.generic", current_lang), current_lang)

        except Exception as e:
            logger.error(f"❌ Error saat mengatur bahasa: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await self.send_error_embed(interaction, get_message("error.generic", lang), lang)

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

            # Validate region
            valid_regions = ["us", "id", "jp"]
            if kode_region.lower() not in valid_regions:
                await self.send_error_embed(
                    interaction, get_message("error.invalid_region", lang, regions=", ".join(valid_regions)), lang
                )
                return

            # Map region to currency
            currency_map = {"us": "USD ($)", "id": "IDR (Rp)", "jp": "JPY (¥)"}

            # Update user settings using the proper method
            config_manager.set_user_preference(user_id, "region", kode_region.lower())

            # Clear all cache to ensure fresh data with new region
            excel_cache = ExcelCache()
            excel_cache.clear_all()
            logger.info(f"🔄 Cleared all cache after region change for user {user_id}")

            # Create response based on language
            embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', lang)}",
                description=get_message(
                    "success.region_set", lang, region=kode_region.upper(), currency=currency_map[kode_region.lower()]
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
            logger.info(f"✅ Region untuk pengguna {user_id} diatur ke {kode_region.lower()}")

        except Exception as e:
            logger.error(f"❌ Error saat mengatur region: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await self.send_error_embed(interaction, get_message("error.generic", lang), lang)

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

            if persen < 1 or persen > 100:
                await self.send_error_embed(interaction, get_message("error.invalid_discount", lang), lang)
                return

            # Persist to config.json and apply immediately, without a restart
            config_manager.config["MIN_DISCOUNT"] = persen
            config_manager.min_discount = persen
            config_manager.save_config()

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
            await self.send_error_embed(interaction, get_message("error.generic", lang), lang)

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

            if limit < 1 or limit > 100:
                await self.send_error_embed(interaction, get_message("error.invalid_scan_limit", lang), lang)
                return

            # Update config
            config_manager.config["SCAN_LIMIT"] = limit
            config_manager.save_config()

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
            await self.send_error_embed(interaction, get_message("error.generic", lang), lang)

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

            # Validate theme
            valid_themes = ["colorful", "dark", "minimal"]
            if tema.lower() not in valid_themes:
                await interaction.response.send_message(
                    get_message("error.invalid_theme", lang, themes=", ".join(valid_themes)), ephemeral=True
                )
                return

            await interaction.response.defer(thinking=True, ephemeral=True)

            # Update theme
            tema_name = tema.lower()
            try:
                # Update the theme in memory
                setup_theme(tema_name)

                # Update in config
                config_manager.config["UI_THEME"] = tema_name
                config_manager.save_config()

                # Show example embed with new theme
                tema_obj = get_theme(tema_name)

                example_embed = discord.Embed(
                    title=f"{tema_obj.get_emoji('success')} {get_message('embed.success_title', lang)}",
                    description=get_message("success.theme_changed", lang, theme=tema_name.capitalize()),
                    color=tema_obj.get_color("primary"),
                    timestamp=datetime.datetime.now(),
                )

                example_embed.add_field(
                    name=f"🎮 {get_message('field.example', lang)}",
                    value=f"> {tema_obj.get_store_emoji('Steam')} **{get_message('field.store', lang)}**: Steam\n> {tema_obj.get_emoji('price')} **{get_message('field.price', lang)}**: 75% off\n> {tema_obj.get_emoji('duration')} **{get_message('field.duration', lang)}**: 3 days",
                    inline=False,
                )

                example_embed.add_field(
                    name=f"🎨 {get_message('embed.settings_title', lang)}",
                    value=f"Emoji: {tema_obj.get_emoji('free')} {tema_obj.get_emoji('discount_high')} {tema_obj.get_emoji('discount_medium')}\nFooter: {tema_obj.get_footer_text()}",
                    inline=False,
                )

                example_embed.set_footer(text=tema_obj.get_footer_text())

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

                # Generate summary of changes (credentials are never echoed back)
                changes = []
                for key in set(list(old_config.keys()) + list(config_manager.config.keys())):
                    if key not in old_config:
                        changes.append(f"➕ Added: `{key}` = {format_config_value(key, config_manager.config[key])}")
                    elif key not in config_manager.config:
                        changes.append(f"➖ Removed: `{key}`")
                    elif old_config[key] != config_manager.config[key]:
                        changes.append(
                            f"🔄 Changed: `{key}` from {format_config_value(key, old_config[key])} "
                            f"to {format_config_value(key, config_manager.config[key])}"
                        )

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
