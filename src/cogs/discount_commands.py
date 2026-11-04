import asyncio
import datetime
import re

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.services.deal_pipeline import fetch_deals, sanitize_cache_key
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.logger import logger
from src.utils.security import sanitize_input


class DiscountCog(commands.Cog):
    """Cog exposing the discount search command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_error_embed(self, interaction: discord.Interaction, message: str) -> None:
        embed = discord.Embed(title="❌ Terjadi Kesalahan", description=message, color=discord.Color.red())
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="diskon", description="Menampilkan game dengan diskon ≥ 50%")
    @app_commands.describe(
        limit="Jumlah hasil yang ingin ditampilkan (maks. 50)",
        min_percent="Minimum persentase diskon (default: 50%)",
        store="Toko yang ingin dicari (steam, epic, gog atau kosongkan untuk semua)",
    )
    async def diskon(
        self,
        interaction: discord.Interaction,
        limit: int | None = None,
        min_percent: int = 50,
        store: str | None = None,
    ):
        try:
            logger.info(
                f"🔍 User {interaction.user.id} menjalankan command /diskon di channel {interaction.channel_id}"
            )
            await interaction.response.defer(thinking=True, ephemeral=False)

            # Validasi input
            user_id = str(interaction.user.id)
            region = config_manager.get_user_preference(user_id, "region", "us")

            if limit is not None and (limit < 1 or limit > 50):
                await self.send_error_embed(interaction, "Limit harus antara 1 dan 50.")
                return

            if min_percent < 1 or min_percent > 100:
                await self.send_error_embed(interaction, "Persentase diskon harus antara 1 dan 100.")
                return

            # Normalize store filter
            store_filter = None
            if store:
                # Sanitize input
                store = sanitize_input(store)
                store = store.lower()
                if store in ["steam", "epic", "gog"]:
                    store_filter = store
                else:
                    await self.send_error_embed(
                        interaction, "Toko harus salah satu dari: steam, epic, gog, atau kosongkan untuk semua."
                    )
                    return

            scan_limit = limit if limit and 0 < limit <= 50 else config_manager.config.get("SCAN_LIMIT", 100)

            # Update status message to include store info if specified
            store_info = f"dari **{store_filter.upper()}**" if store_filter else "dari **semua toko**"

            status_msg = await interaction.followup.send(
                f"💸 **Mengecek Game Diskon ≥{min_percent}% {store_info}...**\n\n"
                + f"> 🔍 Region: **{region.upper()}**\n"
                + f"> 🔢 Limit: **{scan_limit}** game\n\n"
                + "*Mencari diskon terbaik untuk kamu...*",
                wait=True,
            )

            try:
                # Create and sanitize cache key, include store filter in key
                cache_key = f"discount_games:{region}:{min_percent}:{store_filter or 'all'}"
                cache_key = sanitize_cache_key(cache_key)
                logger.info(f"🔍 Mencoba mengambil data game diskon dari cache dengan key: {cache_key}")

                # Fetch deals with timeout
                fetch_task = asyncio.create_task(
                    fetch_deals(
                        region=region,
                        limit=scan_limit * 2,  # Fetch more to filter by discount
                        store_filter=store_filter,
                        cache_key=cache_key,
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
                    await self.send_error_embed(interaction, "Terjadi kesalahan saat mengambil data promo.")
                    return

                # Filter for discounted games
                logger.info(f"✅ Fetched {len(deals)} total deals, filtering for discounts ≥{min_percent}%")

                # Ensure discount_percent is calculated for all games
                # Note: This should already be done in fetch_deals, but we do it again for safety
                for game in deals:
                    if "discount_percent" not in game:
                        price_text = game.get("price", "")
                        if "Diskon" in price_text or "diskon" in price_text:
                            try:
                                match = re.search(r"diskon\s+(\d+)%", price_text.lower())
                                if match:
                                    game["discount_percent"] = int(match.group(1))
                                else:
                                    game["discount_percent"] = int(
                                        "".join(filter(str.isdigit, price_text.split("-")[0]))
                                    )
                            except Exception:
                                game["discount_percent"] = 0

                # Filter by minimum discount percentage
                discounts = [d for d in deals if d.get("discount_percent", 0) >= min_percent]

                # Sort by discount percentage (highest first)
                discounts.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)

                # Apply scan limit after filtering - limit display to user requested limit
                user_display_limit = min(scan_limit, 50)
                discounts = discounts[:user_display_limit]

                if not discounts:
                    logger.info(f"😿 Tidak menemukan game dengan diskon ≥{min_percent}%")
                    await status_msg.edit(
                        content=f"😿 **Tidak ada game dengan diskon ≥{min_percent}% saat ini**\n\n*Coba lagi nanti atau periksa region kamu~*"
                    )
                    return

                # Delete status message now that we have results
                await status_msg.delete()

                logger.info(f"✅ Berhasil mendapatkan {len(discounts)} game diskon ≥{min_percent}%")

                # Count by store
                store_counts: dict[str, int] = {}
                for game in discounts:
                    store = game["store"]
                    store_counts[store] = store_counts.get(store, 0) + 1

                # Create embeds (5 games per embed)
                embeds = []

                # Store emojis for consistency
                store_emojis = {"Epic Games": "🌟", "Steam": "🎯", "GOG": "🎲"}

                # First embed will be a summary with enhanced visuals
                summary_embed = discord.Embed(
                    title=f"💸 Game Diskon ≥{min_percent}% Saat Ini",
                    description=f"Ditemukan **{len(discounts)}** game dengan diskon besar:",
                    color=discord.Color.from_rgb(*EmbedColors.WARNING),  # Yellow for discounts
                    timestamp=datetime.datetime.now(),
                )

                for store, count in store_counts.items():
                    emoji = store_emojis.get(store, "🎮")
                    summary_embed.add_field(name=f"{emoji} {store}", value=f"**{count}** game diskon", inline=True)

                # Add highest discount percentage info with special formatting
                if discounts:
                    highest_discount = max([game.get("discount_percent", 0) for game in discounts])

                    # Format highest discount blocks with emoji indicators
                    discount_indicators = ""
                    if highest_discount >= 90:
                        discount_indicators = "🔥🔥🔥 **DISKON GILA!** 🔥🔥🔥"
                    elif highest_discount >= 80:
                        discount_indicators = "🔥🔥 **DISKON BESAR!** 🔥🔥"
                    elif highest_discount >= 70:
                        discount_indicators = "🔥 **DISKON KEREN!** 🔥"

                    # Get top 3 games with highest discount
                    top_games = sorted(discounts, key=lambda x: x.get("discount_percent", 0), reverse=True)[:3]
                    top_games_text = "\n".join(
                        [f"• **{game['title']}** - *Diskon {game.get('discount_percent', 0)}%*" for game in top_games]
                    )

                    summary_embed.add_field(
                        name=f"🏆 Diskon Tertinggi: {highest_discount}% {discount_indicators}",
                        value=top_games_text,
                        inline=False,
                    )

                summary_embed.set_footer(text=f"Region: {region.upper()} • Terakhir diperbarui")

                # Add thumbnail to summary from first game with highest discount
                thumbnail_added = False
                for game in sorted(discounts[:5], key=lambda x: x.get("discount_percent", 0), reverse=True):
                    if game.get("thumbnail") and game["thumbnail"].startswith(("http://", "https://")):
                        try:
                            summary_embed.set_thumbnail(url=game["thumbnail"])
                            logger.info(
                                f"🖼️ Menambahkan thumbnail dari game dengan diskon {game.get('discount_percent')}%: {game['title']}"
                            )
                            thumbnail_added = True
                            break
                        except Exception as e:
                            logger.error(f"❌ Error saat menambahkan thumbnail: {e}")

                if not thumbnail_added:
                    logger.warning("⚠️ Tidak ada thumbnail yang dapat ditampilkan untuk summary embed")

                embeds.append(summary_embed)

                # Group the discounts into chunks of 5
                for i in range(0, len(discounts), 5):
                    chunk = discounts[i : i + 5]
                    page_number = (i // 5) + 1
                    total_pages = (len(discounts) + 4) // 5  # Ceiling division

                    # Determine color based on discount range in this chunk using constants
                    highest_chunk_discount = max([game.get("discount_percent", 0) for game in chunk])
                    if highest_chunk_discount >= 80:
                        embed_color = discord.Color.from_rgb(*EmbedColors.ERROR)  # Red for big discounts
                    elif highest_chunk_discount >= 70:
                        embed_color = discord.Color.from_rgb(230, 126, 34)  # Orange for good discounts
                    else:
                        embed_color = discord.Color.from_rgb(*EmbedColors.WARNING)  # Yellow for regular discounts

                    embed = discord.Embed(
                        title=f"💸 Game Diskon ≥{min_percent}% (Halaman {page_number}/{total_pages})",
                        color=embed_color,
                        timestamp=datetime.datetime.now(),
                    )

                    for game in chunk:
                        store_emoji = store_emojis.get(game["store"], "🎮")

                        # Format to show discount percentage prominently
                        discount_percent = game.get("discount_percent", 0)

                        # Add different emoji indicators based on discount percentage
                        if discount_percent >= 90:
                            discount_emoji = "💥"
                            discount_desc = "**SUPER DISKON!**"
                        elif discount_percent >= 80:
                            discount_emoji = "🔥"
                            discount_desc = "**DISKON BESAR!**"
                        elif discount_percent >= 70:
                            discount_emoji = "💰"
                            discount_desc = "**DISKON BAGUS!**"
                        else:
                            discount_emoji = "💸"
                            discount_desc = "**Diskon**"

                        embed.add_field(
                            name=f"__**{game['title']}**__",
                            value=f"> {store_emoji} **Store**: {game['store']}\n> {discount_emoji} {discount_desc}: {game['price']}\n> 📊 **Diskon**: {discount_percent}%",
                            inline=False,
                        )

                    # Add thumbnail from the first game in this chunk with a thumbnail
                    chunk_thumbnail_added = False
                    for game in chunk:
                        if game.get("thumbnail") and game["thumbnail"].startswith(("http://", "https://")):
                            try:
                                embed.set_thumbnail(url=game["thumbnail"])
                                chunk_thumbnail_added = True
                                break
                            except Exception as e:
                                logger.error(f"❌ Error menambahkan thumbnail: {e}")
                    if not chunk_thumbnail_added:
                        embed.set_thumbnail(url="https://i.imgur.com/placeholder.png")

                    embed.set_footer(text=f"Halaman {page_number}/{total_pages} • Region: {region.upper()}")
                    embeds.append(embed)

                # Send embeds with pagination view
                if len(embeds) > 1:
                    logger.info(f"📤 Mengirimkan {len(embeds)} halaman dengan pagination")
                    pagination_view = PaginationView(embeds)
                    message = await interaction.followup.send(embed=embeds[0], view=pagination_view, wait=True)
                    pagination_view.message = message
                else:
                    # If we only have one embed, just send it without pagination
                    await interaction.followup.send(embed=embeds[0])

            except Exception as e:
                logger.error(f"❌ Error dalam pemrosesan deals diskon: {e}")
                await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses data promo.")

        except Exception as e:
            logger.error(f"❌ Error pada command /diskon: {e}")
            try:
                await self.send_error_embed(interaction, "Terjadi kesalahan saat memproses command.")
            except Exception:
                pass


async def setup(bot: commands.Bot) -> None:
    """Load the DiscountCog into the bot."""
    await bot.add_cog(DiscountCog(bot))
