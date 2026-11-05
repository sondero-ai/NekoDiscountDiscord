import asyncio
import datetime
from collections import Counter

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.locales import get_count_message, get_message
from src.services.deal_filters import is_free_deal
from src.services.deal_pipeline import fetch_deals
from src.services.notification_formatter import deal_row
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


#: Rows per detail embed. Twelve fields fit Discord's limit comfortably; eight keeps a page
#: readable on a phone and still halves the number of pages the old five-row layout needed.
ROWS_PER_PAGE = 8

#: A page holding a row at or above this discount (or an S-tier row) turns red: the bot already
#: used red for "hot deal" pages.
BIG_DISCOUNT = 80


def _chunk(rows, size):
    return [rows[index : index + size] for index in range(0, len(rows), size)]


def tier_distribution(deals, lang) -> str:
    """``S 3 · A 12 · B 20`` for the tiers present, or ``""`` when nothing carries one."""
    counts = Counter(str(deal.get("tier")) for deal in deals if deal.get("tier"))
    if not counts:
        return ""
    return " · ".join(f"**{tier}** {counts[tier]}" for tier in ("S", "A", "B", "C") if tier in counts)


def build_deal_embeds(deals, region, lang, tier_value="all", deal_count=None) -> list[discord.Embed]:
    """Summary embed plus one group per section, every row in the shared two-line layout.

    Sections keep free giveaways apart from the discounted list; page numbers count the detail
    embeds only, so the summary can no longer claim to be "page 1" of a set it is not part of.
    """
    free_games = [deal for deal in deals if is_free_deal(deal)]
    discounted_games = [deal for deal in deals if not is_free_deal(deal)]
    discounted_games.sort(key=lambda deal: deal.get("discount_percent", 0), reverse=True)

    sections: list[tuple[str, list[dict]]] = []
    if free_games:
        sections.append((f"{EMOJIS['FREE']} {get_message('embed.free_section', lang)}", free_games))
    if discounted_games:
        sections.append((f"{EMOJIS['DISCOUNT']} {get_message('embed.discount_section', lang)}", discounted_games))

    pages: list[tuple[str, list[dict]]] = []
    for section_title, rows in sections:
        chunks = _chunk(rows, ROWS_PER_PAGE)
        for index, chunk in enumerate(chunks, start=1):
            label = section_title if len(chunks) == 1 else f"{section_title} ({index}/{len(chunks)})"
            pages.append((label, chunk))

    summary = discord.Embed(
        title=f"{EMOJIS['DEALS']} {get_message('embed.deals_title', lang)}",
        description=f"{get_count_message('embed.deals_found', lang, deal_count or len(deals))}\n\n{DIVIDER}",
        color=discord.Color.from_rgb(*EmbedColors.SUCCESS) if free_games else DISCORD_BLURPLE,
        timestamp=datetime.datetime.now(),
    )

    statistics = (
        f"• {EMOJIS['FREE']} {get_count_message('field.free_games_count', lang, len(free_games))}\n"
        f"• {EMOJIS['DISCOUNT']} {get_count_message('field.discounted_games_count', lang, len(discounted_games))}\n"
        f"• 🌍 {get_message('field.region', lang)}: **{region.upper()}**"
    )
    if tier_value != "all":
        statistics += f"\n• ⭐ {get_message('field.tier', lang)}: **{tier_value}**"
    summary.add_field(name=f"{EMOJIS['STATS']} {get_message('field.statistics', lang)}", value=statistics, inline=False)

    spread = tier_distribution(deals, lang)
    if spread:
        summary.add_field(name=f"⭐ {get_message('field.tiers', lang)}", value=spread, inline=False)

    summary.set_footer(
        text=get_message("footer.deals_summary", lang, count=deal_count or len(deals), region=region.upper())
    )
    top_thumbnail = deals[0].get("thumbnail") if deals else None
    if top_thumbnail and str(top_thumbnail).startswith(("http://", "https://")):
        summary.set_image(url=top_thumbnail)

    embeds = [summary]
    total_pages = len(pages)
    for index, (page_title, chunk) in enumerate(pages, start=1):
        if chunk and is_free_deal(chunk[0]):
            color = discord.Color.from_rgb(*EmbedColors.SUCCESS)
        elif any(
            str(deal.get("tier")) == "S" or int(deal.get("discount_percent") or 0) >= BIG_DISCOUNT for deal in chunk
        ):
            color = discord.Color.from_rgb(*EmbedColors.ERROR)
        else:
            color = DISCORD_BLURPLE

        embed = discord.Embed(
            title=page_title,
            color=color,
            timestamp=datetime.datetime.now(),
        )
        for deal in chunk:
            name, value = deal_row(deal, lang)
            embed.add_field(name=name, value=value, inline=False)

        thumbnail = chunk[0].get("thumbnail") if chunk else None
        if thumbnail and str(thumbnail).startswith(("http://", "https://")):
            embed.set_thumbnail(url=thumbnail)
        embed.set_footer(text=get_message("footer.deals", lang, page=index, total=total_pages, region=region.upper()))
        embeds.append(embed)

    return embeds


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

            # Free rows first, then the steepest discount. The row layout itself lives in
            # src.services.notification_formatter.deal_row, shared with the daily push.
            free_games = [deal for deal in deals if is_free_deal(deal)]
            discounted_games = [deal for deal in deals if not is_free_deal(deal)]
            discounted_games.sort(key=lambda deal: deal.get("discount_percent", 0), reverse=True)

            user_display_limit = min(scan_limit, 50)
            display_deals = (free_games + discounted_games)[:user_display_limit]

            logger.info(
                f"{EMOJIS['INFO']} Mengurutkan hasil: {len(free_games)} game gratis + "
                f"{len(discounted_games)} game diskon, menampilkan {len(display_deals)} game"
            )

            embeds = build_deal_embeds(display_deals, region, lang, tier_value, deal_count=len(deals))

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
