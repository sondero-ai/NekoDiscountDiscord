import asyncio
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.services.fetch_deals import fetch_deals
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.embed_styles import (
    DISCORD_GREEN,
    DISCORD_RED,
    DISCORD_YELLOW,
    DIVIDER,
    EMOJIS,
    create_embed,
    error_embed,
)
from src.utils.logger import logger


class FreeGamesCog(commands.Cog):
    """Cog exposing the free games command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="gratis", description="Temukan game yang sedang 100% gratis untuk diambil secara permanen"
    )
    @app_commands.describe(limit="Jumlah hasil yang ingin ditampilkan (maks. 50)")
    async def gratis(self, interaction: discord.Interaction, limit: int | None = None) -> None:
        try:
            # Get user's preferred region
            user_id = str(interaction.user.id)
            region = config_manager.get_user_preference(user_id, "region", "us")

            # Get default scan limit from config, use 20 if not set
            default_limit = config_manager.get_user_preference(user_id, "scan_limit", 20)

            # Use user input or default, cap at 50
            user_limit = limit if limit and limit > 0 else default_limit
            user_limit = min(user_limit, 50)
            fetch_limit = user_limit * 3  # Fetch more to ensure we get enough free games

            # Log command usage
            logger.info(
                f"{EMOJIS['INFO']} User {user_id} running /gratis command with limit={user_limit}, region={region}"
            )

            # Send initial response
            await interaction.response.defer(thinking=True)
            await interaction.followup.send(
                f"{EMOJIS['TIME']} **Sedang mencari game gratis...**\n> Harap tunggu sebentar..."
            )

            try:
                # Fetch deals with caching
                cache_key = f"free_games:{region}"
                logger.info(f"{EMOJIS['INFO']} Mencoba mengambil data game gratis dari cache dengan key: {cache_key}")

                # Create task for fetching
                fetch_task = asyncio.create_task(
                    fetch_deals(
                        region=region,
                        limit=fetch_limit,  # Ambil lebih banyak data
                        cache_key=cache_key,
                    )
                )

                # Wait with timeout handling
                try:
                    deals = await asyncio.wait_for(fetch_task, timeout=30.0)
                except TimeoutError:
                    timeout_embed = discord.Embed(
                        title=f"{EMOJIS['TIME']} Waktu Habis",
                        description="Waktu tunggu habis. Server sedang sibuk, coba lagi nanti.",
                        color=DISCORD_RED,
                    )
                    await interaction.edit_original_response(embed=timeout_embed)
                    return
                except Exception as e:
                    logger.error(f"{EMOJIS['ERROR']} Error saat fetching deals: {e}")
                    await interaction.edit_original_response(
                        embed=error_embed("Error", "Terjadi kesalahan saat mengambil data game.")
                    )
                    return

                if not deals:
                    logger.info(f"{EMOJIS['WARNING']} Tidak menemukan game gratis")
                    no_games_embed = create_embed(
                        f"{EMOJIS['WARNING']} Tidak Ada Game Gratis",
                        "Tidak ada game gratis yang ditemukan saat ini.\n\nCoba lagi nanti atau cek store secara manual.",
                        DISCORD_YELLOW,
                    )
                    await interaction.edit_original_response(embed=no_games_embed)
                    return

                # Filter untuk game gratis (termasuk diskon 100%) dan BUKAN demo
                freebies = [
                    d
                    for d in deals
                    if (
                        (
                            ("free" in str(d.get("price", "")).lower())
                            or ("gratis" in str(d.get("price", "")).lower())
                            or ("100% off" in str(d.get("price", "")).lower())
                            or ("diskon 100%" in str(d.get("price", "")).lower())
                            or (d.get("price", "") == "0")
                        )
                        and ("demo" not in str(d.get("title", "")).lower())
                        and ("demo" not in str(d.get("genres", "")).lower())
                    )
                ]

                # Batasi hasil akhir ke user_limit (max 50)
                user_display_limit = min(user_limit, 50)
                freebies = freebies[:user_display_limit]

                if not freebies:
                    logger.info(f"{EMOJIS['WARNING']} Tidak ada game gratis setelah filter")
                    no_games_embed = create_embed(
                        f"{EMOJIS['WARNING']} Tidak Ada Game Gratis",
                        "Tidak ada game gratis yang ditemukan saat ini.\n\nCoba lagi nanti atau cek store secara manual.",
                        DISCORD_YELLOW,
                    )
                    await interaction.edit_original_response(embed=no_games_embed)
                    return

                # Create embeds for pagination
                embeds = []

                # Create summary embed
                summary_embed = discord.Embed(
                    title=f"{EMOJIS['FREE']} Game Gratis",
                    description=f"Ditemukan **{len(freebies)}** game gratis!\n\n{DIVIDER}",
                    color=DISCORD_GREEN,
                    timestamp=datetime.datetime.now(),
                )

                # Add statistics
                summary_embed.add_field(
                    name=f"{EMOJIS['STATS']} Statistik",
                    value=(
                        f"• **{len(freebies)}** game gratis ditemukan\n"
                        + f"• 🌍 Region: **{region.upper()}**\n"
                        + f"• {EMOJIS['TIME']} Update: **{datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}**"
                    ),
                    inline=False,
                )

                # Add thumbnail from first game
                if freebies and freebies[0].get("thumbnail"):
                    summary_embed.set_thumbnail(url=freebies[0]["thumbnail"])

                summary_embed.add_field(
                    name=f"{EMOJIS['INFO']} Info",
                    value="Gunakan tombol navigasi di bawah untuk melihat semua game gratis yang tersedia.",
                    inline=False,
                )

                summary_embed.set_footer(text=f"Halaman 1/{(len(freebies) + 4) // 5 + 1} • Region: {region.upper()}")
                embeds.append(summary_embed)

                # Group games by 5 for each page
                for i in range(0, len(freebies), 5):
                    chunk = freebies[i : i + 5]
                    page_number = (i // 5) + 2  # +2 because first page is summary
                    total_pages = (len(freebies) + 4) // 5 + 1  # +1 for summary

                    embed = discord.Embed(
                        title=f"{EMOJIS['FREE']} Game Gratis (Halaman {page_number}/{total_pages})",
                        color=DISCORD_GREEN,
                        timestamp=datetime.datetime.now(),
                    )

                    for game in chunk:
                        # Add details for each game
                        store = game.get("store", "Unknown")
                        duration = game.get("duration", "Tidak ada info")

                        # Format value
                        value = (
                            f"> {EMOJIS['FREE']} **Status**: {game.get('price', 'Gratis')}\n"
                            f"> {EMOJIS['STORE']} **Store**: {store}\n"
                        )

                        # Add duration if available
                        if duration and duration != "Tidak ada info":
                            value += f"> {EMOJIS['TIME']} **Periode**: {duration}\n"

                        # Add genres if available
                        genres = game.get("genres", "")
                        if genres and genres != "Unknown":
                            value += f"> 🏷️ **Genre**: {genres}\n"

                        embed.add_field(name=f"__**{game['title']}**__", value=value, inline=False)

                    # Add thumbnail
                    thumb_url = chunk[0].get("thumbnail") if chunk else None
                    if thumb_url and (thumb_url.startswith("http://") or thumb_url.startswith("https://")):
                        embed.set_thumbnail(url=thumb_url)

                    embed.set_footer(text=f"Halaman {page_number}/{total_pages} • Region: {region.upper()}")
                    embeds.append(embed)

                # Use PaginationView for pagination
                if len(embeds) > 1:
                    logger.info(f"{EMOJIS['INFO']} Mengirimkan {len(embeds)} halaman dengan pagination")
                    pagination_view = PaginationView(embeds)
                    await interaction.edit_original_response(content=None, embed=embeds[0], view=pagination_view)
                    pagination_view.message = await interaction.original_response()
                else:
                    # If we only have one embed, just send it without pagination
                    await interaction.edit_original_response(content=None, embed=embeds[0])

            except Exception as e:
                logger.error(f"{EMOJIS['ERROR']} Error processing free games: {e}")
                await interaction.edit_original_response(
                    embed=error_embed("Error", "Terjadi kesalahan saat memproses data game gratis.")
                )

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in /gratis command: {e}")
            try:
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat menjalankan perintah."), ephemeral=True
                )
            except Exception:
                try:
                    await interaction.response.send_message(
                        embed=error_embed("Error", "Terjadi kesalahan saat menjalankan perintah."), ephemeral=True
                    )
                except Exception:
                    pass


async def setup(bot: commands.Bot) -> None:
    """Load the FreeGamesCog into the bot."""
    await bot.add_cog(FreeGamesCog(bot))
