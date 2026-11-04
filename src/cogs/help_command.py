import discord
from discord import app_commands
from discord.ext import commands

from src.content.help import (
    DETAILED_HELP,
    get_command_descriptions,
)
from src.locales import get_message
from src.services.leaderboard import leaderboard_manager
from src.utils.embed_styles import BOT_ICON_URL, DISCORD_BLURPLE, DISCORD_RED, DIVIDER, EMOJIS
from src.utils.language_manager import language_manager
from src.utils.logger import logger


class HelpCog(commands.Cog):
    """Cog exposing the help command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="help", description="Menampilkan daftar perintah dan panduan penggunaan bot")
    @app_commands.describe(command="Nama perintah spesifik yang ingin dilihat informasi detailnya (opsional)")
    async def help_command(self, interaction: discord.Interaction, command: str | None = None) -> None:
        """Display help information about bot commands"""
        try:
            # Get user language
            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Get localized command descriptions
            cmd_desc = get_command_descriptions(lang)

            # If a specific command is requested, show detailed help for it
            if command:
                await self.show_command_help(interaction, command.lower(), lang)
                return

            # Otherwise show the main help menu
            # Create main help embed
            help_embed = discord.Embed(
                title=f"{EMOJIS['GUIDE']} {get_message('embed.help_title', lang)}",
                description=(f"{get_message('embed.help_welcome', lang)}\n\n{DIVIDER}"),
                color=DISCORD_BLURPLE,
            )

            # Game Deals Category
            help_embed.add_field(
                name=f"{EMOJIS['DEALS']} **{get_message('category.deals', lang)}**",
                value=(
                    f"• `/cek` - {cmd_desc['cek']}\n"
                    f"• `/diskon` - {cmd_desc['diskon']}\n"
                    f"• `/gratis` - {cmd_desc['gratis']}\n"
                    f"• `/filtergenre` - {cmd_desc['filtergenre']}"
                ),
                inline=False,
            )

            # Store Specific Category
            help_embed.add_field(
                name=f"{EMOJIS['STORE']} **{get_message('category.store_filter', lang)}**",
                value=(
                    f"• `/steam` - {cmd_desc['steam']}\n• `/epic` - {cmd_desc['epic']}\n• `/gog` - {cmd_desc['gog']}"
                ),
                inline=False,
            )

            # Wishlist Category
            help_embed.add_field(
                name=f"{EMOJIS['WISHLIST']} **{get_message('category.wishlist', lang)}**",
                value=(
                    f"• `/wishlist` - {cmd_desc['wishlist']}\n"
                    f"• `/addgame` - {cmd_desc['addgame']}\n"
                    f"• `/removegame` - {cmd_desc['removegame']}\n"
                    f"• `/clearwishlist` - {cmd_desc['clearwishlist']}"
                ),
                inline=False,
            )

            # Settings Category
            help_embed.add_field(
                name=f"{EMOJIS['SETTINGS']} **{get_message('category.settings', lang)}**",
                value=(
                    f"• `/setregion` - {cmd_desc['setregion']}\n"
                    f"• `/language` - {cmd_desc['language']}\n"
                    f"• `/setscan` - {cmd_desc['setscan']}\n"
                    f"• `/setdiscount` - {cmd_desc['setdiscount']}\n"
                    f"• `/settheme` - {cmd_desc['settheme']}"
                ),
                inline=False,
            )

            # Info & Support Category
            help_embed.add_field(
                name=f"{EMOJIS['INFO']} **{get_message('category.info', lang)}**",
                value=(
                    f"• `/about` - {cmd_desc['about']}\n"
                    f"• `/feedback` - {cmd_desc['feedback']}\n"
                    f"• `/privacy` - {cmd_desc['privacy']}"
                ),
                inline=False,
            )

            # Notifications Category
            help_embed.add_field(
                name=f"{EMOJIS['NOTIFICATIONS']} **{get_message('category.notifications', lang)}**",
                value=(
                    f"• `/subscribe` - {cmd_desc['subscribe']}\n"
                    f"• `/unsubscribe` - {cmd_desc['unsubscribe']}\n"
                    f"• `/notification_status` - {cmd_desc['notification_status']}\n"
                    f"• `/channel_subscribe` - {cmd_desc['channel_subscribe']}\n"
                    f"• `/channel_unsubscribe` - {cmd_desc['channel_unsubscribe']}"
                ),
                inline=False,
            )

            # How to use detailed help
            help_embed.add_field(
                name=f"{EMOJIS['GUIDE']} **{get_message('misc.how_to_use', lang)}**",
                value=get_message("misc.how_to_use_help", lang),
                inline=False,
            )

            # Set footer
            help_embed.set_footer(text=get_message("footer.bot_tagline", lang), icon_url=BOT_ICON_URL)

            # Send help embed
            await interaction.response.send_message(embed=help_embed, ephemeral=True)
            logger.info(f"{EMOJIS['SUCCESS']} User {interaction.user.id} viewed help menu")

            # Record command usage
            try:
                leaderboard_manager.record_action(interaction.user.id, "commands_used")
            except Exception:
                pass

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in help command: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            error_embed = discord.Embed(
                title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                description=get_message("error.generic", lang),
                color=DISCORD_RED,
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    async def show_command_help(self, interaction: discord.Interaction, command_name: str, lang: str = "en") -> None:
        """Show detailed help for a specific command"""
        try:
            # If command exists in detailed help dictionary
            if command_name in DETAILED_HELP:
                cmd_info = DETAILED_HELP[command_name]

                # Get localized command description
                cmd_desc = get_command_descriptions(lang)
                description = cmd_desc.get(command_name, cmd_info["desc"])

                # Create detailed help embed
                embed = discord.Embed(
                    title=f"{EMOJIS['GUIDE']} {get_message('embed.help_title', lang)}: /{command_name}",
                    description=f"{description}\n\n{DIVIDER}",
                    color=DISCORD_BLURPLE,
                )

                # Usage section
                embed.add_field(
                    name=f"{EMOJIS['INFO']} {get_message('field.usage', lang)}",
                    value=f"`{cmd_info['usage']}`",
                    inline=False,
                )

                # Example section
                embed.add_field(
                    name=f"{EMOJIS['INFO']} {get_message('field.example', lang)}",
                    value=f"`{cmd_info['example']}`",
                    inline=False,
                )

                # Parameters section
                if cmd_info["params"]:
                    params_text = ""
                    for param, desc in cmd_info["params"].items():
                        params_text += f"• **{param}**: {desc}\n"

                    embed.add_field(
                        name=f"{EMOJIS['SETTINGS']} {get_message('field.parameters', lang)}",
                        value=params_text,
                        inline=False,
                    )

                # Notes section
                if cmd_info.get("notes"):
                    embed.add_field(
                        name=f"{EMOJIS['INFO']} {get_message('field.notes', lang)}",
                        value=cmd_info["notes"],
                        inline=False,
                    )

                # Set footer
                embed.set_footer(text=get_message("footer.help", lang), icon_url=BOT_ICON_URL)

                await interaction.response.send_message(embed=embed, ephemeral=True)
                logger.info(
                    f"{EMOJIS['SUCCESS']} User {interaction.user.id} requested detailed help for /{command_name}"
                )
            else:
                # Command not found
                embed = discord.Embed(
                    title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                    description=get_message("error.command_not_found", lang, command=command_name),
                    color=DISCORD_RED,
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in show_command_help for /{command_name}: {e}")
            error_embed = discord.Embed(
                title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                description=get_message("error.generic", lang),
                color=DISCORD_RED,
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the HelpCog into the bot."""
    await bot.add_cog(HelpCog(bot))
