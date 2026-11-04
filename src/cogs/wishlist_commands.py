import asyncio
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.defaults import DEFAULTS
from src.locales import get_message
from src.services.fetch_deals import fetch_deals
from src.services.leaderboard import leaderboard_manager
from src.services.wishlist import wishlist_manager
from src.utils.config_manager import config_manager
from src.utils.language_manager import language_manager
from src.utils.logger import logger
from src.utils.security import sanitize_input
from src.utils.theme_manager import get_theme

# Use the shared singleton: a second WishlistManager keeps its own copy of
# wishlists.json, so writes made by the cogs were invisible to the notification
# service and each save overwrote the other's changes.

# Common game titles for autocomplete
_GAME_CACHE: set[str] = set()


async def get_game_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Provide autocomplete for game titles"""
    # Get user's wishlist first
    user_id = str(interaction.user.id)
    wishlist = wishlist_manager.get_wishlist(user_id)
    user_games = [game["title"] for game in wishlist]

    # Combine with popular games cache
    global _GAME_CACHE
    if len(_GAME_CACHE) < 10:
        # Initial popular games if cache is empty
        _GAME_CACHE.update(
            [
                "Grand Theft Auto V",
                "The Witcher 3",
                "Red Dead Redemption 2",
                "Cyberpunk 2077",
                "Elden Ring",
                "Baldur's Gate 3",
                "Counter-Strike 2",
                "Minecraft",
                "Fortnite",
                "Call of Duty",
                "FIFA 23",
                "Assassin's Creed",
                "Destiny 2",
            ]
        )
        # Populate in background
        asyncio.create_task(populate_game_cache(interaction.client))

    # Filter by current input
    all_games = list(_GAME_CACHE) + user_games
    filtered_games = [game for game in all_games if current.lower() in game.lower()] if current else all_games[:25]

    # Convert to choices format
    choices = [
        app_commands.Choice(name=game, value=game)
        for game in sorted(set(filtered_games))[:25]  # Remove duplicates and limit to 25
    ]

    return choices


async def populate_game_cache(bot):
    """Populate game cache with popular games from the API"""
    try:
        # Fetch games from multiple regions to get a diverse set
        regions = ["us", "gb", "de"]
        all_games = set()

        for region in regions:
            deals = await fetch_deals(region=region, limit=30)
            game_titles = [deal["title"] for deal in deals if "title" in deal]
            all_games.update(game_titles)

        # Update global cache
        global _GAME_CACHE
        _GAME_CACHE.update(all_games)
        logger.info(f"✅ Game cache updated with {len(_GAME_CACHE)} titles")
    except Exception as e:
        logger.error(f"❌ Error populating game cache: {e}")


class ClearWishlistConfirmView(discord.ui.View):
    """Confirmation view for /clearwishlist with confirm and cancel buttons."""

    def __init__(self, invoker_id: int, lang: str, game_count: int) -> None:
        super().__init__(timeout=60)  # 60 second timeout
        self.invoker_id = invoker_id
        self.lang = lang
        self.game_count = game_count
        # Localized labels are applied here because the decorator runs at class creation time.
        self.confirm_button.label = get_message("button.confirm", lang)
        self.cancel_button.label = get_message("button.cancel", lang)

    async def _reject_foreign_click(self, interaction: discord.Interaction) -> bool:
        """Reply with a permission error when someone else clicks a button."""
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                f"❌ {get_message('error.no_permission', self.lang)}", ephemeral=True
            )
            return True
        return False

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm_button(
        self, interaction: discord.Interaction, button: discord.ui.Button["ClearWishlistConfirmView"]
    ) -> None:
        if await self._reject_foreign_click(interaction):
            return

        # Clear the wishlist
        wishlist_manager.clear_wishlist(str(self.invoker_id))

        # Update message
        success_embed = discord.Embed(
            title=f"✅ {get_message('embed.success_title', self.lang)}",
            description=get_message("success.wishlist_cleared", self.lang),
            color=discord.Color.green(),
        )

        await interaction.response.edit_message(embed=success_embed, view=None)
        logger.info(f"✅ User {self.invoker_id} cleared their wishlist ({self.game_count} games)")

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_button(
        self, interaction: discord.Interaction, button: discord.ui.Button["ClearWishlistConfirmView"]
    ) -> None:
        if await self._reject_foreign_click(interaction):
            return

        # Update message
        cancel_embed = discord.Embed(
            title=f"❌ {get_message('embed.error_title', self.lang)}",
            description=get_message("warning.cancelled", self.lang),
            color=discord.Color.red(),
        )

        await interaction.response.edit_message(embed=cancel_embed, view=None)


class WishlistCog(commands.Cog):
    """Cog exposing wishlist management commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str, lang: str = "en") -> None:
        """Send an error embed message"""
        embed = discord.Embed(
            title=f"❌ {get_message('embed.error_title', lang)}", description=message, color=discord.Color.red()
        )
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="wishlist", description="Lihat daftar game di wishlist kamu")
    async def wishlist(self, interaction: discord.Interaction) -> None:
        """View your game wishlist"""
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /wishlist di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Record command usage in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)
            user_wishlist = wishlist_manager.get_wishlist(user_id)

            # Get UI theme
            current_theme = config_manager.config.get("UI_THEME", "colorful")
            theme = get_theme(current_theme)

            if not user_wishlist:
                embed = discord.Embed(
                    title=f"💖 {get_message('embed.wishlist_title', lang)}",
                    description=get_message("info.wishlist_empty", lang),
                    color=discord.Color.from_rgb(*theme.colors["primary"]),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Create embed with wishlist games
            embed = discord.Embed(
                title=f"💖 {get_message('embed.wishlist_title', lang)}",
                description=get_message("embed.wishlist_count", lang, count=len(user_wishlist)),
                color=discord.Color.from_rgb(*theme.colors["primary"]),
            )

            # Add each game to the embed
            for i, game in enumerate(user_wishlist, 1):
                game_name = game.get("title", get_message("misc.unknown", lang))
                game_date = game.get("added_at", get_message("misc.unknown", lang))
                game_last_check = game.get("last_checked", get_message("misc.never_checked", lang))

                # Format dates
                try:
                    if game_date != get_message("misc.unknown", lang):
                        date_dt = datetime.datetime.fromisoformat(game_date)
                        game_date = date_dt.strftime("%d-%m-%Y")

                    if game_last_check != get_message("misc.never_checked", lang):
                        check_dt = datetime.datetime.fromisoformat(game_last_check)
                        game_last_check = check_dt.strftime("%d-%m-%Y")
                except Exception:
                    # If date parsing fails, use the original string
                    pass

                embed.add_field(
                    name=f"{i}. {game_name}",
                    value=f"> 📅 **{get_message('field.added_at', lang)}**: {game_date}\n> 🔍 **{get_message('field.last_checked', lang)}**: {game_last_check}",
                    inline=False,
                )

            embed.set_footer(text=get_message("footer.wishlist", lang))
            embed.timestamp = datetime.datetime.now()

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada command /wishlist: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await interaction.followup.send(f"❌ {get_message('error.generic', lang)}", ephemeral=True)

    @app_commands.command(name="addgame", description="Tambahkan game ke wishlist")
    @app_commands.describe(game_name="Nama game yang ingin ditambahkan ke wishlist")
    async def addgame(self, interaction: discord.Interaction, game_name: str) -> None:
        """Add a game to your wishlist"""
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /addgame dengan game '{game_name}' di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=True)

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Sanitize input
            game_name = sanitize_input(game_name)

            # Validate input
            if not game_name or len(game_name) < 2:
                await self.send_error_embed(interaction, get_message("error.game_name_too_short", lang), lang)
                return

            if len(game_name) > 100:
                await self.send_error_embed(interaction, get_message("error.game_name_too_long", lang), lang)
                return

            # Create a proper game object
            game = {"title": game_name, "added_at": datetime.datetime.now().isoformat(), "notify": True}

            # Check if wishlist has reached maximum size
            current_wishlist = wishlist_manager.get_wishlist(user_id)
            max_wishlist_size = DEFAULTS.MAX_WISHLIST_SIZE
            if len(current_wishlist) >= max_wishlist_size:
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("error.wishlist_full", lang, max_size=max_wishlist_size),
                    color=discord.Color.red(),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Check if game already exists in wishlist
            if any(g["title"].lower() == game_name.lower() for g in current_wishlist):
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("error.game_exists", lang, game_name=game_name),
                    color=discord.Color.red(),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Add game to wishlist
            result = wishlist_manager.add_game(user_id, game)

            # Get UI theme
            current_theme = config_manager.config.get("UI_THEME", "colorful")
            theme = get_theme(current_theme)

            if result:
                embed = discord.Embed(
                    title=f"✅ {get_message('embed.success_title', lang)}",
                    description=get_message("success.game_added", lang, game_name=game_name),
                    color=discord.Color.from_rgb(*theme.colors["success"]),
                )

                # Add info about notifications
                embed.add_field(
                    name=f"🔔 {get_message('field.notification_types', lang)}",
                    value=get_message("footer.wishlist", lang),
                    inline=False,
                )

                # Record wishlist add in leaderboard
                leaderboard_manager.record_action(interaction.user.id, "wishlist_adds")
            else:
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("error.generic", lang),
                    color=discord.Color.from_rgb(*theme.colors["error"]),
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada command /addgame: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await interaction.followup.send(f"❌ {get_message('error.generic', lang)}", ephemeral=True)

    @app_commands.command(name="removegame", description="Hapus game dari wishlist")
    @app_commands.describe(game_name="Nama game yang ingin dihapus dari wishlist")
    async def removegame(self, interaction: discord.Interaction, game_name: str) -> None:
        """Remove a game from your wishlist"""
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /removegame dengan game '{game_name}' di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=True)

            # Record command usage in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Sanitize input
            game_name = sanitize_input(game_name)

            # Validate input
            if not game_name or len(game_name) < 2:
                await self.send_error_embed(interaction, get_message("error.game_name_too_short", lang), lang)
                return

            # Get user's wishlist
            user_wishlist = wishlist_manager.get_wishlist(user_id)

            # Check if wishlist is empty
            if not user_wishlist:
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("warning.wishlist_empty", lang),
                    color=discord.Color.red(),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Check if game exists in wishlist
            game_exists = any(game_name.lower() in g["title"].lower() for g in user_wishlist)
            if not game_exists:
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("error.game_not_found", lang, game_name=game_name),
                    color=discord.Color.red(),
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return

            # Remove from wishlist
            result = wishlist_manager.remove_game(user_id, game_name)

            # Get UI theme
            current_theme = config_manager.config.get("UI_THEME", "colorful")
            theme = get_theme(current_theme)

            if result:
                embed = discord.Embed(
                    title=f"✅ {get_message('embed.success_title', lang)}",
                    description=get_message("success.game_removed", lang, game_name=game_name),
                    color=discord.Color.from_rgb(*theme.colors["success"]),
                )
            else:
                embed = discord.Embed(
                    title=f"❌ {get_message('embed.error_title', lang)}",
                    description=get_message("error.generic", lang),
                    color=discord.Color.from_rgb(*theme.colors["error"]),
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada command /removegame: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await interaction.followup.send(f"❌ {get_message('error.generic', lang)}", ephemeral=True)

    @app_commands.command(name="clearwishlist", description="Hapus semua game dari wishlist kamu")
    async def clearwishlist(self, interaction: discord.Interaction) -> None:
        """Clear your entire wishlist"""
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /clearwishlist di channel {interaction.channel_id}"
            )

            # Record command usage in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "commands_used")

            # Check if user has a wishlist
            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)
            user_wishlist = wishlist_manager.get_wishlist(user_id)

            if not user_wishlist:
                # Wishlist is already empty
                embed = discord.Embed(
                    title=f"ℹ️ {get_message('embed.info_title', lang)}",
                    description=get_message("warning.wishlist_empty", lang),
                    color=discord.Color.blue(),
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return

            # Ask for confirmation
            embed = discord.Embed(
                title=f"⚠️ {get_message('embed.confirm_clear_title', lang)}",
                description=get_message("warning.confirm_clear", lang, count=len(user_wishlist)),
                color=discord.Color.gold(),
            )
            embed.add_field(
                name=f"⚠️ {get_message('embed.warning_title', lang)}",
                value=get_message("warning.action_irreversible", lang),
                inline=False,
            )

            # Create confirm/cancel view
            view = ClearWishlistConfirmView(interaction.user.id, lang, len(user_wishlist))

            # Send the confirmation message
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

        except Exception as e:
            logger.error(f"❌ Error pada command /clearwishlist: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            await interaction.response.send_message(f"❌ {get_message('error.generic', lang)}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the WishlistCog into the bot."""
    await bot.add_cog(WishlistCog(bot))
