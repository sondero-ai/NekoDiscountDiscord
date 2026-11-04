import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.services.deal_pipeline import fetch_deals
from src.services.wishlist import wishlist_manager
from src.ui.pagination import PaginationView
from src.utils.config_manager import config_manager
from src.utils.logger import logger
from src.utils.security import check_permissions, send_permission_error
from src.utils.theme_manager import get_theme


class SchedulerCommandsCog(commands.Cog):
    """Manual trigger for the daily promo push.

    The module used to be called ``test_scheduler`` and the class ``TestSchedulerCog``,
    which read like pytest code in a production tree; the command name ``/test_scheduler``
    is unchanged.
    """

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="test_scheduler", description="Test pengiriman promo otomatis tanpa menunggu jadwal")
    async def test_scheduler(self, interaction: discord.Interaction) -> None:
        """Test pengiriman promo otomatis tanpa menunggu jadwal"""
        try:
            # Check permission - only admins should be able to test
            if not await check_permissions(interaction, "administrator"):
                await send_permission_error(interaction)
                return

            # Send immediate response first
            await interaction.response.send_message("🔄 Memulai test pengiriman promo...")

            logger.info("🔄 Memulai test pengiriman promo...")

            # Use same parameters as the daily scheduler
            region = "us"
            scan_limit = config_manager.config.get("SCAN_LIMIT", 50)

            # Use a test-specific cache key to avoid interfering with the actual scheduler
            cache_key = f"test_scheduler_deals:{region}:{datetime.datetime.now().strftime('%Y%m%d%H%M')}"

            logger.info(f"🔍 Fetching deals for scheduler test with region {region} and limit {scan_limit}")

            # Fetch deals with the test cache key
            deals = await fetch_deals(region=region, limit=scan_limit, cache_key=cache_key)

            if not deals:
                await interaction.followup.send("❌ Tidak ada promo yang ditemukan")
                return

            logger.info(f"✅ Retrieved {len(deals)} deals for scheduler test")

            # Filter deals the same way the scheduler does
            freebies = [
                d
                for d in deals
                if "free" in str(d.get("price", "")).lower() or "gratis" in str(d.get("price", "")).lower()
            ]
            discounts = [d for d in deals if d.get("discount_percent", 0) >= 50]

            # Sort by discount percentage
            discounts.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)

            logger.info(f"📊 Found {len(freebies)} free games and {len(discounts)} discounted games")

            # Send a summary message first
            summary_embed = discord.Embed(
                title="🧪 Test Scheduler Summary",
                description="Berikut adalah ringkasan hasil test scheduler",
                color=discord.Color.blue(),
                timestamp=datetime.datetime.now(),
            )

            summary_embed.add_field(
                name="📊 Statistik",
                value=f"• 🎁 **{len(freebies)}** game gratis\n• 💰 **{len(discounts)}** game diskon (≥50%)",
                inline=False,
            )

            if freebies or discounts:
                # Show what would be sent to guilds
                guild_embed = discord.Embed(
                    title="🎮 Daily Game Deals Update",
                    description="Check out these amazing deals!",
                    color=discord.Color.purple(),
                    timestamp=datetime.datetime.now(),
                )

                if freebies:
                    free_text = "\n".join([f"• **{game['title']}** - {game['store']}" for game in freebies[:3]])
                    if len(freebies) > 3:
                        free_text += f"\n• *...and {len(freebies) - 3} more*"
                    guild_embed.add_field(name="🎁 Free Games", value=free_text, inline=False)

                if discounts:
                    discount_text = "\n".join(
                        [
                            f"• **{game['title']}** - {game.get('discount_percent', 0)}% off ({game['store']})"
                            for game in discounts[:3]
                        ]
                    )
                    if len(discounts) > 3:
                        discount_text += f"\n• *...and {len(discounts) - 3} more*"
                    guild_embed.add_field(name="💸 Big Discounts", value=discount_text, inline=False)

                guild_embed.set_footer(text="Use /diskon to see all current deals")

                # Add thumbnails
                if freebies and freebies[0].get("thumbnail"):
                    summary_embed.set_thumbnail(url=freebies[0]["thumbnail"])

                await interaction.followup.send(embed=summary_embed)
                await interaction.followup.send(
                    "✅ Berikut contoh embed yang akan dikirim ke server:", embed=guild_embed
                )

            # Send freebies first with the actual format
            if freebies:
                # Create embed for free games
                current_theme = config_manager.config.get("UI_THEME", "colorful")
                theme = get_theme(current_theme)
                embed = discord.Embed(
                    title="🎁 Game Gratis Hari Ini!",
                    description="Berikut adalah game GRATIS yang bisa kamu klaim sekarang:",
                    color=discord.Color.from_rgb(*theme.colors["success"]),
                    timestamp=datetime.datetime.now(),
                )

                # Add fields for each free game
                for game in freebies[:5]:  # Limit to 5 free games
                    title = game["title"]
                    store = game["store"]
                    end_date = game.get("end_date", "Unknown")

                    # Format end date nicely if available
                    if end_date and end_date.lower() not in ["unknown", "tidak diketahui"]:
                        try:
                            # Try to parse the date
                            end_date_obj = datetime.datetime.strptime(end_date, "%Y-%m-%d")
                            days_left = (end_date_obj - datetime.datetime.now()).days

                            if days_left > 0:
                                time_left = f"⏰ Berakhir dalam {days_left} hari"
                            else:
                                time_left = "⏰ Berakhir hari ini!"
                        except Exception:
                            time_left = f"⏰ Berakhir: {end_date}"
                    else:
                        time_left = "⏰ Periode tidak diketahui"

                    embed.add_field(name=f"{title} ({store})", value=f"{time_left}", inline=False)

                # Add thumbnail from the first game
                if freebies and freebies[0].get("thumbnail"):
                    embed.set_thumbnail(url=freebies[0]["thumbnail"])

                embed.set_footer(text=f"NekoDiscount Bot • Tanggal: {datetime.datetime.now().strftime('%d-%m-%Y')}")

                # Send the embed as an example
                await interaction.followup.send("🎮 Contoh embed game gratis:", embed=embed)

            # Now display discounted games with pagination
            if discounts:
                # Create pagination embeds
                embeds = []
                current_theme = config_manager.config.get("UI_THEME", "colorful")
                theme = get_theme(current_theme)

                for i in range(0, min(len(discounts), 15), 5):  # Up to 15 games, 5 per page
                    page_discounts = discounts[i : i + 5]

                    embed = discord.Embed(
                        title="🔥 Diskon Game Terbaik Hari Ini!",
                        description="Game dengan diskon terbesar hari ini:",
                        color=discord.Color.from_rgb(*theme.colors["warning"]),
                        timestamp=datetime.datetime.now(),
                    )

                    for game in page_discounts:
                        title = game["title"]
                        store = game["store"]
                        price = game["price"]
                        discount = game.get("discount_percent", 0)

                        embed.add_field(
                            name=f"{title} ({store})",
                            value=f"💰 **Harga**: {price}\n🔥 **Diskon**: {discount}%",
                            inline=False,
                        )

                    # Add thumbnail from the first game on the first page
                    if i == 0 and page_discounts and page_discounts[0].get("thumbnail"):
                        embed.set_thumbnail(url=page_discounts[0]["thumbnail"])

                    embed.set_footer(
                        text=f"NekoDiscount Bot • Halaman {i // 5 + 1}/{min((len(discounts) + 4) // 5, 3)}"
                    )
                    embeds.append(embed)

                # Send with pagination
                if embeds:
                    await interaction.followup.send("🎮 Contoh embed game diskon (dengan pagination):")
                    pagination_view = PaginationView(embeds)
                    message = await interaction.followup.send(embed=embeds[0], view=pagination_view, wait=True)
                    pagination_view.message = message

            # Test wishlist notification example
            test_user = interaction.user
            user_id = str(test_user.id)
            wishlist = wishlist_manager.get_wishlist(user_id)

            if wishlist:
                await interaction.followup.send("🧪 Contoh notifikasi wishlist:")

                # Create sample wishlist notification
                embed = discord.Embed(
                    title="🎮 Wishlist Game Alert!",
                    description="Game dari wishlist kamu sedang promo!",
                    color=discord.Color.gold(),
                    timestamp=datetime.datetime.now(),
                )

                # Add example matches
                for _i, game in enumerate(wishlist[:3]):
                    # Get a matching game from deals if possible, or use a placeholder
                    matching_deal = None
                    for deal in deals:
                        if game["title"].lower() in deal["title"].lower():
                            matching_deal = deal
                            break

                    if matching_deal:
                        embed.add_field(
                            name=f"🎮 {matching_deal['title']}",
                            value=f"> 💰 **Harga**: {matching_deal['price']}\n> 🏪 **Store**: {matching_deal['store']}",
                            inline=False,
                        )
                    else:
                        # Create placeholder example
                        embed.add_field(
                            name=f"🎮 {game['title']}",
                            value="> 💰 **Harga**: Diskon 75%\n> 🏪 **Store**: Steam\n> ⚠️ **CONTOH NOTIFICATION**",
                            inline=False,
                        )

                # Add thumbnail and footer
                if wishlist[0].get("thumbnail"):
                    embed.set_thumbnail(url=wishlist[0]["thumbnail"])
                embed.set_footer(text="Gunakan /wishlist untuk lihat semua wishlist kamu")

                await interaction.followup.send(embed=embed)
            else:
                await interaction.followup.send("ℹ️ Kamu tidak memiliki wishlist untuk dijadikan contoh notifikasi")

            # Send completion message
            await interaction.followup.send("✅ Test scheduler berhasil! Semua contoh output sudah ditampilkan.")

        except Exception as e:
            logger.error(f"❌ Error saat test scheduler: {e}")
            await interaction.followup.send(f"❌ Test gagal: {str(e)}")


async def setup(bot: commands.Bot) -> None:
    """Load the scheduler command cog into the bot."""
    await bot.add_cog(SchedulerCommandsCog(bot))
