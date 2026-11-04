import asyncio
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.constants.colors import EmbedColors
from src.services.fetch_deals import fetch_deals
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.embed_styles import error_embed
from src.utils.logger import logger

# Store names for display with nice capitalization
STORE_NAMES = {"epic": "Epic Games", "steam": "Steam", "gog": "GOG"}

# Store icons
STORE_ICONS = {"epic": "🌟", "steam": "🎯", "gog": "🎲"}

# Store colors using constants
STORE_COLORS = {
    "epic": discord.Color.from_rgb(*EmbedColors.EPIC),
    "steam": discord.Color.from_rgb(*EmbedColors.STEAM),
    "gog": discord.Color.from_rgb(*EmbedColors.GOG),
}


class StoreCog(commands.Cog):
    """Cog exposing per-store deal listing commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="steam", description="Menampilkan game yang sedang diskon di Steam")
    @app_commands.describe(limit="Jumlah hasil yang ingin ditampilkan (default: 20, maks. 50)")
    async def steam(self, interaction: discord.Interaction, limit: int | None = None) -> None:
        try:
            # Call the common function for handling the store filter
            await self.handle_store_command(interaction, "steam", limit)
        except Exception as e:
            logger.error(f"❌ Error pada command /steam: {e}")
            try:
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat memproses command."), ephemeral=True
                )
            except Exception:
                pass

    @app_commands.command(name="epic", description="Menampilkan game yang sedang diskon di Epic Games Store")
    @app_commands.describe(limit="Jumlah hasil yang ingin ditampilkan (default: 20, maks. 50)")
    async def epic(self, interaction: discord.Interaction, limit: int | None = None) -> None:
        try:
            # Call the common function for handling the store filter
            await self.handle_store_command(interaction, "epic", limit)
        except Exception as e:
            logger.error(f"❌ Error pada command /epic: {e}")
            try:
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat memproses command."), ephemeral=True
                )
            except Exception:
                pass

    @app_commands.command(name="gog", description="Menampilkan game yang sedang diskon di GOG")
    @app_commands.describe(limit="Jumlah hasil yang ingin ditampilkan (default: 20, maks. 50)")
    async def gog(self, interaction: discord.Interaction, limit: int | None = None) -> None:
        try:
            # Call the common function for handling the store filter
            await self.handle_store_command(interaction, "gog", limit)
        except Exception as e:
            logger.error(f"❌ Error pada command /gog: {e}")
            try:
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat memproses command."), ephemeral=True
                )
            except Exception:
                pass

    async def handle_store_command(
        self, interaction: discord.Interaction, store: str, limit: int | None = None
    ) -> None:
        """Common function to handle store-specific commands"""
        logger.info(f"🔍 User {interaction.user.id} menjalankan command /{store} di channel {interaction.channel_id}")
        await interaction.response.defer(thinking=True, ephemeral=False)

        user_id = str(interaction.user.id)
        region = config_manager.get_user_preference(user_id, "region", "us")

        # Validate limit and cap at 50 for display
        if limit is not None and (limit < 1 or limit > 50):
            await interaction.followup.send(
                embed=error_embed("Invalid Limit", "Limit harus antara 1 dan 50."), ephemeral=True
            )
            return
        scan_limit = limit if limit and 0 < limit <= 50 else 20

        store_icon = STORE_ICONS.get(store, "🎮")
        store_name = STORE_NAMES.get(store)
        store_color = STORE_COLORS.get(store, discord.Color.blue())

        # Send status message with more details
        status_msg = await interaction.followup.send(
            f"{store_icon} **Mencari Promo di {store_name}...**\n\n"
            + f"> 🔍 Region: **{region.upper()}**\n"
            + f"> 🔢 Limit: **{scan_limit}** game\n\n"
            + "*Sedang mengumpulkan data, mohon tunggu...*",
            wait=True,
        )

        try:
            # Create task for fetching store deals
            fetch_task = asyncio.create_task(
                fetch_deals(
                    region=region,
                    store_filter=store,
                    limit=scan_limit,
                    discount_filter=config_manager.get_min_discount(),
                )
            )
            try:
                deals = await asyncio.wait_for(fetch_task, timeout=30.0)
            except TimeoutError:
                await interaction.followup.send(
                    embed=error_embed("Timeout", "⏰ Waktu tunggu habis. Server sedang sibuk, coba lagi nanti."),
                    ephemeral=True,
                )
                return
            except Exception as e:
                logger.error(f"❌ Error saat fetching deals: {e}")
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat mengambil data promo."), ephemeral=True
                )
                return

            if not deals:
                await status_msg.edit(
                    content=f"😿 **Belum ada promo di {store_name} yang ditemukan**\n\n*Mungkin tidak ada promo yang memenuhi kriteria saat ini*"
                )
                return

            # Delete status message
            await status_msg.delete()

            logger.info(f"✅ Berhasil mendapatkan {len(deals)} deals dari {store_name}")

            # Group deals by 5 per embed
            embeds = []

            # Create summary embed first
            summary_embed = discord.Embed(
                title=f"{store_icon} Promo {store_name}",
                description=f"Ditemukan **{len(deals)}** promo di **{store_name}**",
                color=store_color,
                timestamp=datetime.datetime.now(),
            )

            # Count by type (free vs discounted)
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

            # Add statistics
            summary_embed.add_field(
                name="📊 Statistik",
                value=(f"• 🎁 **{len(free_games)}** game gratis\n" + f"• 💸 **{len(discounted_games)}** game diskon"),
                inline=False,
            )

            # Add thumbnail from first deal
            for deal in deals:
                if deal.get("thumbnail") and deal["thumbnail"].startswith(("http://", "https://")):
                    summary_embed.set_thumbnail(url=deal["thumbnail"])
                    break
            summary_embed.set_footer(text=f"Region: {region.upper()} • Terakhir diperbarui")
            embeds.append(summary_embed)

            # Extract discount percentages for sorting
            for game in discounted_games:
                try:
                    if "Diskon" in game.get("price", ""):
                        discount_text = game.get("price", "")
                        discount_percent = int("".join(filter(str.isdigit, discount_text.split("-")[0])))
                        game["discount_percent"] = discount_percent
                    else:
                        game["discount_percent"] = 0
                except Exception:
                    game["discount_percent"] = 0

            # Sort by free first, then by discount percentage
            discounted_games.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)
            sorted_deals = free_games + discounted_games

            # Limit display to 50 games maximum
            user_display_limit = min(scan_limit, 50)
            sorted_deals = sorted_deals[:user_display_limit]

            # Group in pages of 5 games
            for i in range(0, len(sorted_deals), 5):
                chunk = sorted_deals[i : i + 5]
                page_number = (i // 5) + 1
                total_pages = (len(sorted_deals) + 4) // 5  # Ceiling division

                # Determine color based on content using constants
                if any("gratis" in str(d.get("price", "")).lower() for d in chunk):
                    embed_color = discord.Color.from_rgb(*EmbedColors.SUCCESS)  # Green for free games
                elif any(d.get("discount_percent", 0) >= 80 for d in chunk):
                    embed_color = discord.Color.from_rgb(*EmbedColors.ERROR)  # Red for big discounts
                else:
                    embed_color = store_color  # Store's color

                embed = discord.Embed(
                    title=f"{store_icon} Promo {store_name} (Halaman {page_number}/{total_pages})",
                    color=embed_color,
                    timestamp=datetime.datetime.now(),
                )

                for game in chunk:
                    # Format price info with emoji indicators
                    price = game.get("price", "Unknown")
                    discount_percent = game.get("discount_percent", 0)

                    if "gratis" in str(price).lower() or "free" in str(price).lower():
                        price_display = f"🎁 **Gratis**: {price}"
                    elif discount_percent >= 80:
                        price_display = f"🔥 **Diskon Besar**: {price}"
                    else:
                        price_display = f"💰 **Harga**: {price}"

                    # Format game details
                    value = f"> {price_display}\n"

                    # Add additional info if available
                    if game.get("duration"):
                        value += f"> ⏱️ **Periode**: {game['duration']}\n"

                    # Add genres if available
                    genres = game.get("genres", "")
                    if genres and genres != "Unknown":
                        value += f"> 🏷️ **Genre**: {genres}\n"

                    embed.add_field(name=f"__**{game['title']}**__", value=value, inline=False)

                # Add thumbnail from first game in chunk
                if chunk and chunk[0].get("thumbnail") and chunk[0]["thumbnail"].startswith(("http://", "https://")):
                    embed.set_thumbnail(url=chunk[0]["thumbnail"])

                embed.set_footer(text=f"Halaman {page_number}/{total_pages} • Region: {region.upper()}")
                embeds.append(embed)

            # Send paginated embeds
            if embeds:
                logger.info(f"📤 Mengirimkan {len(embeds)} embed menggunakan pagination")
                pagination_view = PaginationView(embeds)
                message = await interaction.followup.send(embed=embeds[0], view=pagination_view, wait=True)
                pagination_view.message = message
            else:
                logger.warning("⚠️ No embeds created despite having deals data")
                await interaction.followup.send(
                    embed=error_embed("Error", "Terjadi kesalahan saat memproses data promo."), ephemeral=True
                )

        except Exception as e:
            logger.error(f"❌ Error saat memproses deals: {e}")
            await interaction.followup.send(
                embed=error_embed("Error", "Terjadi kesalahan saat memproses data promo."), ephemeral=True
            )


async def setup(bot: commands.Bot) -> None:
    """Load the StoreCog into the bot."""
    await bot.add_cog(StoreCog(bot))
