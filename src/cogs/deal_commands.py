import asyncio
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.locales import get_message
from src.services.deal_pipeline import fetch_deals
from src.services.price_history import add_price_point, is_all_time_low
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.embed_styles import DISCORD_BLURPLE, DIVIDER, EMOJIS
from src.utils.language_manager import language_manager
from src.utils.logger import logger

# Define store icons and colors for consistency (using constants)
store_icons = {
    "Steam": EMOJIS.get("STORE", "🏪") + " Steam",
    "Epic": EMOJIS.get("STORE", "🏪") + " Epic",
    "GOG": EMOJIS.get("STORE", "🏪") + " GOG",
}

# Store colors now use constants
store_colors = {
    "Steam": EmbedColors.STEAM_LIST,
    "Epic": EmbedColors.EPIC_LIST,
    "GOG": EmbedColors.GOG_LIST,
}


class DealCog(commands.Cog):
    """Cog exposing the general deals browsing command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="cek", description="Tampilkan semua promo game terbaru dari berbagai platform gaming")
    @app_commands.describe(
        limit="Jumlah hasil yang ingin ditampilkan (default: 20, maks. 50)",
        tier="Hanya tampilkan game pada kualitas tier ini ke atas (default: all)",
    )
    @app_commands.choices(
        tier=[
            app_commands.Choice(name="all — semua tier (default)", value="all"),
            app_commands.Choice(name="S — review terbanyak", value="S"),
            app_commands.Choice(name="A — populer", value="A"),
            app_commands.Choice(name="B — cukup dikenal", value="B"),
        ]
    )
    async def cek(
        self,
        interaction: discord.Interaction,
        limit: int | None = None,
        tier: app_commands.Choice[str] | None = None,
    ) -> None:
        try:
            # Get user's preferred region from config
            user_id = str(interaction.user.id)
            region = config_manager.get_user_preference(user_id, "region", "us") or "us"
            lang = language_manager.get_user_language(user_id)

            # Get scan limit from config
            scan_limit = config_manager.get_user_preference(user_id, "scan_limit", 20)

            # Override with user's input if provided
            if limit and limit > 0:
                scan_limit = min(limit, 50)  # Cap at 50

            # Log command usage
            logger.info(
                f"{EMOJIS['INFO']} User {user_id} running /cek command with limit={scan_limit}, region={region}"
            )

            # Defer the response first
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Create status message
            status_msg = await interaction.followup.send(
                f"{EMOJIS['TIME']} {get_message('info.fetching_deals', lang)}", wait=True
            )

            # First check if in cache (the minimum discount is part of the key so a
            # /setdiscount change is not served from a stale cache entry)
            min_discount = config_manager.get_min_discount()
            tier_value = tier.value if tier else "all"
            cache_key = f"all_deals:{region}:min{min_discount}:tier{tier_value}"

            # Create task for fetching
            fetch_task = asyncio.create_task(
                fetch_deals(
                    region=region,
                    limit=scan_limit,
                    cache_key=cache_key,
                    discount_filter=min_discount,
                    tier_filter=tier_value,
                )
            )

            # Wait with timeout handling
            try:
                deals = await asyncio.wait_for(fetch_task, timeout=25.0)
            except TimeoutError:
                await status_msg.edit(content=f"{EMOJIS['ERROR']} {get_message('error.timeout', lang)}")
                return
            except Exception as e:
                logger.error(f"{EMOJIS['ERROR']} Error saat fetching deals: {e}")
                await status_msg.edit(content=f"{EMOJIS['ERROR']} {get_message('error.fetch_failed', lang)}")
                return

            # Save price history for all deals
            for deal in deals:
                # Add region info to deal for price history tracking
                deal["region"] = region
                # Track price history asynchronously without waiting
                asyncio.create_task(add_price_point(deal, region))

            # Ensure all games have required fields
            for deal in deals:
                if not deal.get("store_icon"):
                    deal["store_icon"] = store_icons.get(deal.get("store", "Steam"), f"{EMOJIS['STORE']}")
                if not deal.get("store_color"):
                    deal["store_color"] = store_colors.get(deal.get("store", "Steam"), [0, 0, 0])
                if "discount_percent" not in deal:
                    from src.services.deal_filters import get_discount_percentage

                    deal["discount_percent"] = get_discount_percentage(deal.get("price", ""))
                if not deal.get("duration"):
                    deal["duration"] = "Tidak ada info"
                if not deal.get("thumbnail"):
                    deal["thumbnail"] = "https://i.imgur.com/placeholder.png"

                # Check if this game is at its all-time low price
                deal["is_all_time_low"] = await is_all_time_low(deal)

            if not deals:
                logger.info(f"{EMOJIS['WARNING']} Tidak menemukan promo game apapun")
                await status_msg.edit(content=f"{EMOJIS['WARNING']} {get_message('info.no_deals_found', lang)}")
                return
            await status_msg.delete()

            # Sort deals by discount percentage (highest first)
            # First identify free games
            free_games = [
                d
                for d in deals
                if any(
                    [
                        "free" in str(d.get("price", "")).lower(),
                        "gratis" in str(d.get("price", "")).lower(),
                        "100% off" in str(d.get("price", "")).lower(),
                        d.get("price", "") == "0",
                    ]
                )
            ]

            discounted_games = [d for d in deals if d not in free_games]

            # Sort discounted games by discount percentage
            discounted_games.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)

            # Combine free and discounted games
            sorted_deals = free_games + discounted_games

            # Limit display to max 50 games
            user_display_limit = min(scan_limit, 50)
            sorted_deals = sorted_deals[:user_display_limit]

            logger.info(
                f"{EMOJIS['INFO']} Mengurutkan hasil: {len(free_games)} game gratis + {len(discounted_games)} game diskon, menampilkan {len(sorted_deals)} game"
            )

            # Create embeds for each group of 5 games
            embeds = []

            # Create summary embed
            summary_embed = discord.Embed(
                title=f"{EMOJIS['DEALS']} {get_message('embed.deals_title', lang)}",
                description=f"{get_message('embed.deals_found', lang, count=len(deals))}\n\n{DIVIDER}",
                color=DISCORD_BLURPLE,
                timestamp=datetime.datetime.now(),
            )

            # Add statistics
            statistics_lines = (
                f"• {EMOJIS['FREE']} {get_message('field.free_games_count', lang, count=len(free_games))}\n"
                + f"• {EMOJIS['DISCOUNT']} {get_message('field.discounted_games_count', lang, count=len(discounted_games))}\n"
                + f"• 🌍 {get_message('field.region', lang)}: **{region.upper()}**"
            )
            if tier_value != "all":
                statistics_lines += f"\n• ⭐ {get_message('field.tier', lang)}: **{tier_value}**"

            summary_embed.add_field(
                name=f"{EMOJIS['STATS']} {get_message('field.statistics', lang)}",
                value=statistics_lines,
                inline=False,
            )

            # Add thumbnail from first deal
            if deals and deals[0].get("thumbnail"):
                summary_embed.set_thumbnail(url=deals[0]["thumbnail"])

            summary_embed.set_footer(
                text=f"{get_message('footer.last_updated', lang, page=1, total=len(sorted_deals) // 5 + 1)}"
            )
            embeds.append(summary_embed)

            # Create embeds for each group of 5 games
            for i in range(0, len(sorted_deals), 5):
                chunk = sorted_deals[i : i + 5]
                page_number = (i // 5) + 1
                total_pages = (len(sorted_deals) + 4) // 5

                # Determine color based on content using constants
                if any("gratis" in str(d.get("price", "")).lower() for d in chunk):
                    embed_color = discord.Color.from_rgb(*EmbedColors.SUCCESS)  # Green for free games
                elif any(d.get("discount_percent", 0) >= 80 for d in chunk):
                    embed_color = discord.Color.from_rgb(*EmbedColors.ERROR)  # Red for big discounts
                else:
                    embed_color = DISCORD_BLURPLE  # Default blurple

                embed = discord.Embed(
                    title=f"{EMOJIS['DEALS']} {get_message('embed.deals_title', lang)} ({get_message('footer.deals', lang, page=page_number, total=total_pages, region=region.upper()).split('•')[0].strip()})",
                    color=embed_color,
                    timestamp=datetime.datetime.now(),
                )

                for game in chunk:
                    # Format price info with emoji indicators
                    if "gratis" in str(game.get("price", "")).lower() or "free" in str(game.get("price", "")).lower():
                        price_display = f"{EMOJIS['FREE']} **{get_message('field.status', lang)}**: {game['price']}"
                    elif game.get("discount_percent", 0) >= 80:
                        price_display = f"{EMOJIS['DISCOUNT']} **{get_message('field.price', lang)}**: {game['price']}"
                    else:
                        price_display = f"💰 **{get_message('field.price', lang)}**: {game['price']}"

                    # Add all-time low badge if applicable
                    if game.get("is_all_time_low"):
                        price_display += f" 📉 {get_message('misc.all_time_low_badge', lang)}"

                    # Add duration if available
                    duration = game.get("duration", "")
                    duration_text = (
                        f"\n> {EMOJIS['TIME']} **{get_message('field.duration', lang)}**: {duration}"
                        if duration
                        else ""
                    )

                    # Add store info
                    store_info = f"\n> {game['store_icon']} **{get_message('field.store', lang)}**: {game['store']}"

                    # Add genres if available
                    genres = game.get("genres", "Unknown")
                    genres_text = (
                        f"\n> 🏷️ **{get_message('field.genre', lang)}**: {genres}"
                        if genres and genres != "Unknown"
                        else ""
                    )

                    embed.add_field(
                        name=f"__**{game['title']}**__",
                        value=f"> {price_display}{duration_text}{store_info}{genres_text}",
                        inline=False,
                    )

                # Add thumbnail
                thumb_url = chunk[0].get("thumbnail") if chunk else None
                if thumb_url and (thumb_url.startswith("http://") or thumb_url.startswith("https://")):
                    embed.set_thumbnail(url=thumb_url)
                else:
                    embed.set_thumbnail(url="https://i.imgur.com/placeholder.png")

                embed.set_footer(
                    text=get_message("footer.deals", lang, page=page_number, total=total_pages, region=region.upper())
                )
                embeds.append(embed)

            # Use PaginationView for pagination
            if len(embeds) > 1:
                logger.info(f"{EMOJIS['INFO']} Mengirimkan {len(embeds)} halaman dengan pagination")
                pagination_view = PaginationView(embeds)
                message = await interaction.followup.send(embed=embeds[0], view=pagination_view, wait=True)
                pagination_view.message = message
            else:
                # If we only have one embed, just send it without pagination
                await interaction.followup.send(embed=embeds[0])

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in /cek command: {e}")
            # Get user language for error message
            try:
                user_id = str(interaction.user.id)
                lang = language_manager.get_user_language(user_id)
            except Exception:
                lang = "en"
            error_message = f"{EMOJIS['ERROR']} **{get_message('embed.error_title', lang)}**\n> {get_message('error.generic', lang)}"

            # Try to edit the status message if it exists
            try:
                # Check if we have a status_msg variable defined
                if "status_msg" in locals():
                    await status_msg.edit(content=error_message)
                else:
                    await interaction.followup.send(content=error_message)
            except Exception:
                # If message doesn't exist or can't be edited, send a new one
                try:
                    await interaction.followup.send(content=error_message)
                except Exception as inner_error:
                    logger.error(f"{EMOJIS['ERROR']} Failed to send error message: {inner_error}")


async def setup(bot: commands.Bot) -> None:
    """Load the DealCog into the bot."""
    await bot.add_cog(DealCog(bot))
