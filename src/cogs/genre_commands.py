import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from src.services.deal_pipeline import fetch_deals
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.logger import logger
from src.utils.theme_manager import get_theme

# Cache common genres for autocomplete
_GENRE_CACHE: list[str] = []


async def get_genre_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Provide autocomplete for genre names"""
    # Load genres from cache if available, otherwise populate with common genres
    global _GENRE_CACHE
    if not _GENRE_CACHE:
        # Initial common genres
        _GENRE_CACHE = [
            "Action",
            "Adventure",
            "RPG",
            "Strategy",
            "Simulation",
            "Sports",
            "Racing",
            "Puzzle",
            "Platformer",
            "Shooter",
            "Horror",
            "Survival",
            "Open World",
            "Indie",
            "MMO",
            "Fighting",
            "Casual",
            "Stealth",
            "Battle Royale",
            "MOBA",
        ]
        # Try to load more genres asynchronously
        asyncio.create_task(populate_genre_cache(interaction.client))

    # Filter by current input
    if current:
        choices = [
            app_commands.Choice(name=genre, value=genre) for genre in _GENRE_CACHE if current.lower() in genre.lower()
        ]
    else:
        choices = [
            app_commands.Choice(name=genre, value=genre)
            for genre in _GENRE_CACHE[:25]  # Return first 25 when empty
        ]

    return choices[:25]  # Discord limits to 25 choices


async def populate_genre_cache(bot):
    """Populate genre cache with actual genres from API"""
    try:
        # Use a background task to get genres
        deals = await fetch_deals(region="us", limit=50)

        # Extract genres
        genres = set()
        for deal in deals:
            if "genres" in deal and deal["genres"]:
                for genre in deal["genres"].split(", "):
                    if genre and genre.lower() != "unknown":
                        genres.add(genre)

        # Update cache
        global _GENRE_CACHE
        _GENRE_CACHE = sorted(genres)
        logger.info(f"✅ Genre cache updated with {len(_GENRE_CACHE)} genres")
    except Exception as e:
        logger.error(f"❌ Error populating genre cache: {e}")


class GenreCog(commands.Cog):
    """Cog exposing genre browsing and filtering commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str) -> None:
        embed = discord.Embed(title="❌ Terjadi Kesalahan", description=message, color=discord.Color.red())
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="filtergenre", description="Cari game berdasarkan genre tertentu")
    @app_commands.describe(
        genre="Masukkan genre yang ingin difilter, contoh: RPG, Action, Horror",
        limit="Jumlah hasil yang ingin ditampilkan (default: 20, maks. 50)",
    )
    @app_commands.autocomplete(genre=get_genre_autocomplete)
    async def filtergenre(self, interaction: discord.Interaction, genre: str, limit: int | None = None) -> None:
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /filtergenre dengan genre '{genre}' di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Validasi input
            if not genre or len(genre) < 2:
                await self.send_error_embed(interaction, "Nama genre terlalu pendek. Masukkan setidaknya 2 karakter.")
                return

            # Validate limit and cap at 50 for display
            if limit is not None and (limit < 1 or limit > 50):
                await self.send_error_embed(interaction, "Limit harus antara 1 dan 50.")
                return
            scan_limit = limit if limit and 0 < limit <= 50 else 20

            user_id = str(interaction.user.id)
            region = config_manager.get_user_preference(user_id, "region", "us")

            # Create a unique cache key for genre filtering
            cache_key = f"filter:genre:{genre.lower()}:{region}:{scan_limit}:min{config_manager.get_min_discount()}"
            logger.info(f"🔑 Menggunakan cache key: {cache_key} untuk filter genre '{genre}'")

            # Send status message
            status_msg = await interaction.followup.send(
                f"🎮 **Mencari game dengan genre** `{genre}`...\n\n*Mohon tunggu, sedang mengumpulkan data*",
                wait=True,
            )

            try:
                # Fetch deals with genre filter - increasing sample size to 100 to have more genres to filter from
                logger.info(f"🔍 Memulai pencarian game dengan genre '{genre}' (region: {region}, limit: {scan_limit})")
                fetch_task = asyncio.create_task(
                    fetch_deals(
                        region=region,
                        genre_filter=genre,
                        channel=interaction.channel,
                        limit=100,  # Fetch more games to have better genre coverage
                        cache_key=cache_key,
                        discount_filter=config_manager.get_min_discount(),
                    )
                )

                try:
                    deals = await asyncio.wait_for(fetch_task, timeout=30.0)
                except TimeoutError:
                    await self.send_error_embed(
                        interaction, "⏰ Waktu tunggu habis. Server sedang sibuk, coba lagi nanti."
                    )
                    return
                except Exception as e:
                    logger.error(f"❌ Error saat fetching deals: {e}")
                    await self.send_error_embed(interaction, "Terjadi kesalahan saat mengambil data game.")
                    return

                if not deals:
                    logger.info(f"❌ Tidak ditemukan game dengan genre '{genre}'")
                    await status_msg.edit(
                        content=f"😿 **Tidak ada game genre `{genre}` yang sedang promo**\n\n*Coba genre lain atau periksa pengejaan!*"
                    )
                    return

                # Apply user's requested limit
                if len(deals) > scan_limit:
                    deals = deals[:scan_limit]

                # Hapus pesan status
                await status_msg.delete()

                logger.info(f"✅ Ditemukan {len(deals)} game dengan genre '{genre}'")

                # Create paginated embeds for genre results
                embeds = []
                current_theme = config_manager.config.get("UI_THEME", "colorful")
                theme = get_theme(current_theme)

                # Calculate pages (5 games per page)
                total_pages = (len(deals) + 4) // 5
                logger.info(f"🎨 Membuat {total_pages} halaman hasil pencarian genre")

                for i in range(0, len(deals), 5):  # Show 5 games per page
                    page_deals = deals[i : i + 5]
                    embed = discord.Embed(
                        title=f"🎮 Games dengan Genre: {genre}",
                        description=f"Ditemukan {len(deals)} game dengan genre yang cocok",
                        color=discord.Color.from_rgb(*theme.colors["primary"]),
                    )

                    for deal in page_deals:
                        game_title = deal["title"]
                        store = deal["store"]
                        price = deal["price"]
                        genres = deal.get("genres", "Unknown")

                        # Get store emoji
                        store_emoji = (
                            "🎯"
                            if store == "Steam"
                            else "🌟"
                            if store == "Epic Games"
                            else "🎲"
                            if store == "GOG"
                            else "🎮"
                        )

                        embed.add_field(
                            name=f"{game_title} ({store_emoji} {store})",
                            value=f"💰 **Harga:** {price}\n🏷️ **Genre:** {genres}",
                            inline=False,
                        )
                    # Tambahkan thumbnail jika ada
                    thumb_url = page_deals[0].get("thumbnail") if page_deals else None
                    if thumb_url and (thumb_url.startswith("http://") or thumb_url.startswith("https://")):
                        embed.set_thumbnail(url=thumb_url)
                    else:
                        embed.set_thumbnail(url="https://i.imgur.com/placeholder.png")
                    embed.set_footer(
                        text=f"Page {i // 5 + 1}/{total_pages} • Region: {region.upper()} • Limit: {scan_limit}"
                    )
                    embeds.append(embed)

                # Send embeds with pagination
                if embeds:
                    logger.info(f"📤 Mengirimkan hasil pencarian genre dalam format {len(embeds)} halaman")
                    # Create and send with pagination view
                    pagination_view = PaginationView(embeds)
                    message = await interaction.followup.send(embed=embeds[0], view=pagination_view, wait=True)
                    pagination_view.message = message
                else:
                    logger.warning(f"⚠️ Embed list kosong meskipun ditemukan {len(deals)} game")
                    await self.send_error_embed(
                        interaction, f"Terjadi kesalahan saat memproses hasil pencarian genre `{genre}`."
                    )
            except Exception as e:
                logger.error(f"❌ Error saat mencari genre: {e}")
                await self.send_error_embed(interaction, f"Terjadi kesalahan saat mencari game dengan genre '{genre}'.")
        except Exception as e:
            logger.error(f"❌ Error pada command /filtergenre: {e}")
            try:
                await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses command.")
            except Exception:
                pass

    @app_commands.command(name="listgenres", description="Menampilkan daftar genre yang tersedia untuk filter")
    async def listgenres(self, interaction: discord.Interaction) -> None:
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /listgenres di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            status_msg = await interaction.followup.send(
                "🎮 **Mengambil daftar genre yang tersedia...**\n\n*Mohon tunggu sebentar*",
                wait=True,
            )

            user_id = str(interaction.user.id)
            region = config_manager.get_user_preference(user_id, "region", "us")

            # Fetch a sample of deals to extract genres
            logger.info(f"🔄 Mengambil sampel 50 game dari region {region} untuk ekstraksi genre")
            try:
                fetch_task = asyncio.create_task(fetch_deals(region=region, limit=50))
                try:
                    deals = await asyncio.wait_for(fetch_task, timeout=30.0)
                except TimeoutError:
                    await self.send_error_embed(
                        interaction, "⏰ Waktu tunggu habis. Server sedang sibuk, coba lagi nanti."
                    )
                    return
                except Exception as e:
                    logger.error(f"❌ Error saat fetching deals: {e}")
                    await self.send_error_embed(interaction, "Terjadi kesalahan saat mengambil data game.")
                    return

                if not deals:
                    logger.warning("❌ Tidak bisa mengambil deals untuk ekstraksi genre")
                    await status_msg.edit(content="❌ **Tidak dapat menemukan daftar genre**\n\n*Coba lagi nanti*")
                    return

                # Hapus pesan status
                await status_msg.delete()

                logger.info(f"✅ Berhasil mengambil {len(deals)} game untuk ekstraksi genre")

                # Extract genres from all deals
                all_genres = set()
                for deal in deals:
                    if "genres" in deal and deal["genres"]:
                        genres = deal["genres"].split(", ")
                        for genre in genres:
                            if genre and genre.lower() != "unknown":
                                all_genres.add(genre)

                logger.info(f"🏷️ Berhasil mengekstrak {len(all_genres)} genre unik")

                # Sort genres alphabetically
                sorted_genres = sorted(all_genres)

                if sorted_genres:
                    # Create embeds with genres
                    current_theme = config_manager.config.get("UI_THEME", "colorful")
                    theme = get_theme(current_theme)
                    logger.info(f"🎨 Membuat embed daftar genre dengan tema {current_theme}")

                    embed = discord.Embed(
                        title="🏷️ Genre yang Tersedia",
                        description="Berikut adalah genre yang dapat kamu gunakan untuk filter game menggunakan `/filtergenre`",
                        color=discord.Color.from_rgb(*theme.colors["primary"]),
                    )

                    # Group genres by starting letter for better organization
                    genre_groups: dict[str, list[str]] = {}
                    for genre in sorted_genres:
                        first_letter = genre[0].upper()
                        if first_letter not in genre_groups:
                            genre_groups[first_letter] = []
                        genre_groups[first_letter].append(genre)

                    logger.info(f"📊 Mengelompokkan genre berdasarkan huruf awal ({len(genre_groups)} kelompok)")

                    # Add genres to embed as fields grouped by letter
                    for letter, genres in sorted(genre_groups.items()):
                        embed.add_field(name=f"📌 {letter}", value=", ".join(genres), inline=False)

                    embed.set_footer(text="Gunakan /filtergenre [nama_genre] untuk mencari game dengan genre tertentu")
                    logger.info(f"📤 Mengirimkan embed dengan {len(genre_groups)} grup genre")
                    await interaction.followup.send(embed=embed)
                else:
                    logger.warning("⚠️ Tidak ditemukan genre valid dari sampel game")
                    await interaction.followup.send("❌ **Tidak dapat menemukan daftar genre**\n\n*Coba lagi nanti*")
            except Exception as e:
                logger.error(f"❌ Error saat mengambil genre: {e}")
                await self.send_error_embed(interaction, "Terjadi kesalahan saat mengambil daftar genre.")
        except Exception as e:
            logger.error(f"❌ Error pada command /listgenres: {e}")
            try:
                await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses command.")
            except Exception:
                pass


async def setup(bot: commands.Bot) -> None:
    """Load the GenreCog into the bot."""
    await bot.add_cog(GenreCog(bot))
