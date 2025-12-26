import discord
from discord import app_commands
import asyncio
import datetime
from src.utils.logger import logger
from src.utils.config_manager import config_manager
from src.services.fetch_deals import fetch_deals
from src.services.wishlist import WishlistManager
from src.utils.theme_manager import get_theme
from src.utils.security import sanitize_input
from src.services.leaderboard import leaderboard_manager
from src.locales import get_message
from src.utils.language_manager import language_manager
from src.constants.defaults import DEFAULTS

# Initialize WishlistManager
wishlist_manager = WishlistManager()

# Common game titles for autocomplete
_GAME_CACHE = set()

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
        _GAME_CACHE.update([
            "Grand Theft Auto V", "The Witcher 3", "Red Dead Redemption 2",
            "Cyberpunk 2077", "Elden Ring", "Baldur's Gate 3",
            "Counter-Strike 2", "Minecraft", "Fortnite", "Call of Duty",
            "FIFA 23", "Assassin's Creed", "Destiny 2"
        ])
        # Populate in background
        asyncio.create_task(populate_game_cache(interaction.client))

    # Filter by current input
    all_games = list(_GAME_CACHE) + user_games
    if current:
        filtered_games = [
            game for game in all_games
            if current.lower() in game.lower()
        ]
    else:
        filtered_games = all_games[:25]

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

async def send_error_embed(interaction, message, lang="en"):
    """Send an error embed message"""
    embed = discord.Embed(
        title=f"❌ {get_message('embed.error_title', lang)}",
        description=message,
        color=discord.Color.red()
    )
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)

@app_commands.command(name="wishlist", description="Lihat daftar game di wishlist kamu")
async def wishlist(interaction: discord.Interaction):
    """View your game wishlist"""
    try:
        logger.info(f"🔍 User {interaction.user.id} menjalankan command /wishlist di channel {interaction.channel.id}")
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
                description=get_message('info.wishlist_empty', lang),
                color=discord.Color.from_rgb(*theme.colors["primary"])
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        # Create embed with wishlist games
        embed = discord.Embed(
            title=f"💖 {get_message('embed.wishlist_title', lang)}",
            description=get_message('embed.wishlist_count', lang, count=len(user_wishlist)),
            color=discord.Color.from_rgb(*theme.colors["primary"])
        )

        # Add each game to the embed
        for i, game in enumerate(user_wishlist, 1):
            game_name = game.get("title", get_message('misc.unknown', lang))
            game_date = game.get("added_at", get_message('misc.unknown', lang))
            game_last_check = game.get("last_checked", get_message('misc.never_checked', lang))

            # Format dates
            try:
                if game_date != get_message('misc.unknown', lang):
                    date_dt = datetime.datetime.fromisoformat(game_date)
                    game_date = date_dt.strftime("%d-%m-%Y")

                if game_last_check != get_message('misc.never_checked', lang):
                    check_dt = datetime.datetime.fromisoformat(game_last_check)
                    game_last_check = check_dt.strftime("%d-%m-%Y")
            except Exception:
                # If date parsing fails, use the original string
                pass

            embed.add_field(
                name=f"{i}. {game_name}",
                value=f"> 📅 **{get_message('field.added_at', lang)}**: {game_date}\n> 🔍 **{get_message('field.last_checked', lang)}**: {game_last_check}",
                inline=False
            )

        embed.set_footer(text=get_message('footer.wishlist', lang))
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
async def addgame(interaction: discord.Interaction, game_name: str):
    """Add a game to your wishlist"""
    try:
        logger.info(f"🔍 User {interaction.user.id} menjalankan command /addgame dengan game '{game_name}' di channel {interaction.channel.id}")
        await interaction.response.defer(thinking=True, ephemeral=True)

        user_id = str(interaction.user.id)
        lang = language_manager.get_user_language(user_id)

        # Sanitize input
        game_name = sanitize_input(game_name)

        # Validate input
        if not game_name or len(game_name) < 2:
            await send_error_embed(interaction, get_message('error.game_name_too_short', lang), lang)
            return

        if len(game_name) > 100:
            await send_error_embed(interaction, get_message('error.game_name_too_long', lang), lang)
            return

        # Create a proper game object
        game = {
            'title': game_name,
            'added_at': datetime.datetime.now().isoformat(),
            'notify': True
        }

        # Check if wishlist has reached maximum size
        current_wishlist = wishlist_manager.get_wishlist(user_id)
        max_wishlist_size = DEFAULTS.MAX_WISHLIST_SIZE
        if len(current_wishlist) >= max_wishlist_size:
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('error.wishlist_full', lang, max_size=max_wishlist_size),
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        # Check if game already exists in wishlist
        if any(g['title'].lower() == game_name.lower() for g in current_wishlist):
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('error.game_exists', lang, game_name=game_name),
                color=discord.Color.red()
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
                description=get_message('success.game_added', lang, game_name=game_name),
                color=discord.Color.from_rgb(*theme.colors["success"])
            )

            # Add info about notifications
            embed.add_field(
                name=f"🔔 {get_message('field.notification_types', lang)}",
                value=get_message('footer.wishlist', lang),
                inline=False
            )

            # Record wishlist add in leaderboard
            leaderboard_manager.record_action(interaction.user.id, "wishlist_adds")
        else:
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('error.generic', lang),
                color=discord.Color.from_rgb(*theme.colors["error"])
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
async def removegame(interaction: discord.Interaction, game_name: str):
    """Remove a game from your wishlist"""
    try:
        logger.info(f"🔍 User {interaction.user.id} menjalankan command /removegame dengan game '{game_name}' di channel {interaction.channel.id}")
        await interaction.response.defer(thinking=True, ephemeral=True)

        # Record command usage in leaderboard
        leaderboard_manager.record_action(interaction.user.id, "commands_used")

        user_id = str(interaction.user.id)
        lang = language_manager.get_user_language(user_id)

        # Sanitize input
        game_name = sanitize_input(game_name)

        # Validate input
        if not game_name or len(game_name) < 2:
            await send_error_embed(interaction, get_message('error.game_name_too_short', lang), lang)
            return

        # Get user's wishlist
        user_wishlist = wishlist_manager.get_wishlist(user_id)

        # Check if wishlist is empty
        if not user_wishlist:
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('warning.wishlist_empty', lang),
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        # Check if game exists in wishlist
        game_exists = any(game_name.lower() in g['title'].lower() for g in user_wishlist)
        if not game_exists:
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('error.game_not_found', lang, game_name=game_name),
                color=discord.Color.red()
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
                description=get_message('success.game_removed', lang, game_name=game_name),
                color=discord.Color.from_rgb(*theme.colors["success"])
            )
        else:
            embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('error.generic', lang),
                color=discord.Color.from_rgb(*theme.colors["error"])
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
async def clearwishlist(interaction: discord.Interaction):
    """Clear your entire wishlist"""
    try:
        logger.info(f"🔍 User {interaction.user.id} menjalankan command /clearwishlist di channel {interaction.channel.id}")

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
                description=get_message('warning.wishlist_empty', lang),
                color=discord.Color.blue()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # Ask for confirmation
        embed = discord.Embed(
            title=f"⚠️ {get_message('embed.confirm_clear_title', lang)}",
            description=get_message('warning.confirm_clear', lang, count=len(user_wishlist)),
            color=discord.Color.gold()
        )
        embed.add_field(
            name=f"⚠️ {get_message('embed.warning_title', lang)}",
            value=get_message('warning.action_irreversible', lang),
            inline=False
        )

        # Create confirm/cancel buttons
        confirm_button = discord.ui.Button(label=get_message('button.confirm', lang), style=discord.ButtonStyle.danger)
        cancel_button = discord.ui.Button(label=get_message('button.cancel', lang), style=discord.ButtonStyle.secondary)

        # Create view and add buttons
        view = discord.ui.View(timeout=60)  # 60 second timeout
        view.add_item(confirm_button)
        view.add_item(cancel_button)

        # Define button callbacks
        async def confirm_callback(button_interaction):
            # Clear wishlist
            if button_interaction.user.id != interaction.user.id:
                # Different user clicked the button
                await button_interaction.response.send_message(f"❌ {get_message('error.no_permission', lang)}", ephemeral=True)
                return

            # Clear the wishlist
            wishlist_manager.clear_wishlist(user_id)

            # Update message
            success_embed = discord.Embed(
                title=f"✅ {get_message('embed.success_title', lang)}",
                description=get_message('success.wishlist_cleared', lang),
                color=discord.Color.green()
            )

            await button_interaction.response.edit_message(embed=success_embed, view=None)
            logger.info(f"✅ User {interaction.user.id} cleared their wishlist ({len(user_wishlist)} games)")

        async def cancel_callback(button_interaction):
            if button_interaction.user.id != interaction.user.id:
                # Different user clicked the button
                await button_interaction.response.send_message(f"❌ {get_message('error.no_permission', lang)}", ephemeral=True)
                return

            # Update message
            cancel_embed = discord.Embed(
                title=f"❌ {get_message('embed.error_title', lang)}",
                description=get_message('warning.cancelled', lang),
                color=discord.Color.red()
            )

            await button_interaction.response.edit_message(embed=cancel_embed, view=None)

        # Set callbacks
        confirm_button.callback = confirm_callback
        cancel_button.callback = cancel_callback

        # Send the confirmation message
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    except Exception as e:
        logger.error(f"❌ Error pada command /clearwishlist: {e}")
        try:
            lang = language_manager.get_user_language(str(interaction.user.id))
        except Exception:
            lang = "en"
        await interaction.response.send_message(f"❌ {get_message('error.generic', lang)}", ephemeral=True)

# Register commands to a bot
def setup(bot):
    bot.tree.add_command(wishlist)
    bot.tree.add_command(addgame)
    bot.tree.add_command(removegame)
    bot.tree.add_command(clearwishlist)
