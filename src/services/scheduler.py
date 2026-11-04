import asyncio
import datetime
import discord
from discord import app_commands
from src.utils.logger import logger
from src.utils.config_manager import config_manager
from src.services.fetch_deals import fetch_deals
from src.services.wishlist import WishlistManager
from src.utils.discord_webhook import webhook_manager
from src.services.leaderboard import leaderboard_manager
from src.utils.security import check_permissions, send_permission_error

# Initialize WishlistManager
wishlist_manager = WishlistManager()

# Global dictionary to store scheduled tasks
scheduled_tasks = {}

# Add a function to schedule the daily update
async def schedule_daily_update(bot):
    """Schedule the daily update task"""
    try:
        # Check if task already exists
        if "daily_update" in scheduled_tasks:
            # Cancel existing task
            scheduled_tasks["daily_update"].cancel()

        # Create new task
        task = asyncio.create_task(daily_update_loop(bot))
        scheduled_tasks["daily_update"] = task

        logger.info("✅ Scheduler update harian berhasil dimulai")
        return True
    except Exception as e:
        logger.error(f"❌ Error saat menjadwalkan update harian: {e}")
        return False

async def daily_update_loop(bot):
    """Loop that runs the daily update at the scheduled time"""
    try:
        while True:
            # Get current time
            now = datetime.datetime.now()

            # Get scheduled hour from config (default: 9 AM)
            scheduled_hour = config_manager.config.get("UPDATE_HOUR", 9)

            # Calculate time until next update
            if now.hour >= scheduled_hour:
                # Schedule for tomorrow at the same wall-clock time
                next_update = (now + datetime.timedelta(days=1)).replace(
                    hour=scheduled_hour, minute=0, second=0, microsecond=0
                )
            else:
                # Schedule for today
                next_update = now.replace(hour=scheduled_hour, minute=0, second=0, microsecond=0)

            # Calculate seconds until next update
            seconds_until_update = (next_update - now).total_seconds()

            # Log wait time
            wait_hours = seconds_until_update / 3600
            logger.info(f"⏱️ Update harian berikutnya akan berjalan dalam {wait_hours:.1f} jam")

            # Wait until the scheduled time
            await asyncio.sleep(seconds_until_update)

            # Run the update
            logger.info("🔄 Menjalankan update harian terjadwal")
            await send_daily_update(bot)

            # Wait a bit before checking again
            await asyncio.sleep(60)

    except asyncio.CancelledError:
        logger.info("⏹️ Scheduler update harian dihentikan")
    except Exception as e:
        logger.error(f"❌ Error dalam loop update harian: {e}")
        # Try to restart the loop
        await asyncio.sleep(300)  # Wait 5 minutes before restarting
        asyncio.create_task(daily_update_loop(bot))

async def send_daily_update(bot):
    """Send the daily update to all subscribed channels"""
    try:
        # Get channels from config
        subscribed_channels = config_manager.config.get("SUBSCRIBED_CHANNELS", {})

        if not subscribed_channels:
            logger.info("ℹ️ Tidak ada channel berlangganan untuk update harian")
            return

        # Fetch deals for each region
        region_deals = {}

        # Default scan limit
        scan_limit = config_manager.config.get("SCAN_LIMIT", 25)

        # Fetch deals for each region
        for region in ["us", "id"]:
            try:
                deals = await fetch_deals(region=region, limit=scan_limit)
                if deals:
                    # Sort by discount percentage
                    deals.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)
                    region_deals[region] = deals
                    logger.info(f"✅ Berhasil mendapatkan {len(deals)} promo untuk region {region}")
            except Exception as e:
                logger.error(f"❌ Error saat mengambil promo untuk region {region}: {e}")

        if not region_deals:
            logger.error("❌ Gagal mengambil promo untuk semua region")
            return

        # Send notification to Discord webhooks for big deals
        big_deals = []
        for region, deals in region_deals.items():
            for deal in deals:
                if deal.get("discount_percent", 0) >= 75:  # 75% or higher discount
                    big_deals.append(deal)

        if big_deals:
            logger.info(f"🔥 Ditemukan {len(big_deals)} promo besar (diskon 75%+)")
            # Send webhook notifications asynchronously
            asyncio.create_task(webhook_manager.notify_multiple_deals(big_deals, 75))

        # Process each channel
        for channel_id, settings in subscribed_channels.items():
            try:
                # Get channel object
                channel = bot.get_channel(int(channel_id))
                if not channel:
                    logger.warning(f"⚠️ Channel {channel_id} tidak ditemukan, menghapus dari langganan")
                    del subscribed_channels[channel_id]
                    continue

                # Get channel region
                region = settings.get("region", "us")

                # Check if we have deals for this region
                if region not in region_deals:
                    logger.warning(f"⚠️ Tidak ada promo tersedia untuk region {region}")
                    continue

                deals = region_deals[region]

                # Get language preference
                language = settings.get("language", "en")

                # Create and send the daily update
                await send_daily_update_to_channel(channel, deals, region, language)
                logger.info(f"✅ Mengirim update harian ke channel {channel.name} ({channel_id})")

            except Exception as e:
                logger.error(f"❌ Error saat mengirim update harian ke channel {channel_id}: {e}")

        # Save subscribed channels (in case any were removed)
        config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
        config_manager.save_config()

    except Exception as e:
        logger.error(f"❌ Error saat mengirim update harian: {e}")

async def send_daily_update_to_channel(channel, deals, region, language="en"):
    """Send a daily update to a specific channel"""
    try:
        if not deals:
            return

        # Format title and description based on language
        if language == "id":
            title = "🎮 Update Promo Game Harian"
            description = "Berikut adalah promo game terbaik hari ini!"
        else:
            title = "🎮 Daily Game Deals Update"
            description = "Check out today's best game deals!"

        # Create embed
        embed = discord.Embed(
            title=title,
            description=description,
            color=discord.Color.blue()
        )

        # Add the top 5 deals
        top_deals = deals[:5]
        for deal in top_deals:
            store = deal.get("store", "Unknown")
            store_emoji = "🎯" if store == "Steam" else "🌟" if store == "Epic Games" else "🎲" if store == "GOG" else "🎮"

            embed.add_field(
                name=f"{store_emoji} {deal.get('title', 'Unknown')}",
                value=f"💰 **{'Harga' if language == 'id' else 'Price'}:** {deal.get('price', 'Unknown')}\n"
                     f"🔥 **{'Diskon' if language == 'id' else 'Discount'}:** {deal.get('discount_percent', 0)}%",
                inline=False
            )

        # Add thumbnail
        if top_deals and top_deals[0].get("thumbnail"):
            embed.set_thumbnail(url=top_deals[0].get("thumbnail"))

        # Add footer
        if len(deals) > 5:
            remaining = len(deals) - 5
            if language == "id":
                footer_text = f"...dan {remaining} promo lainnya • Region: {region.upper()}"
            else:
                footer_text = f"...and {remaining} more deals • Region: {region.upper()}"
        else:
            if language == "id":
                footer_text = f"Region: {region.upper()}"
            else:
                footer_text = f"Region: {region.upper()}"

        embed.set_footer(text=footer_text)
        embed.timestamp = datetime.datetime.now()

        # Send embed
        await channel.send(embed=embed)

    except Exception as e:
        logger.error(f"❌ Error saat mengirim update harian ke channel: {e}")
        raise

@app_commands.command(name="channel_subscribe", description="Berlangganan update promo game harian untuk channel")
@app_commands.describe(
    region="Region for game prices (us/id/jp)",
    language="Language for updates (en/id)"
)
async def channel_subscribe(interaction: discord.Interaction, region: str = "us", language: str = "en"):
    """Subscribe a channel to daily game deals updates"""
    try:
        # Check permissions
        if not await check_permissions(interaction, "manage_channels"):
            await send_permission_error(interaction)
            return

        logger.info(f"🔍 Pengguna {interaction.user.id} berlangganan channel {interaction.channel.id} untuk update harian")
        await interaction.response.defer(thinking=True, ephemeral=False)

        # Validate region
        valid_regions = ["us", "id", "jp"]
        if region.lower() not in valid_regions:
            await interaction.followup.send(f"❌ Region tidak valid. Region yang valid: {', '.join(valid_regions)}")
            return

        # Validate language
        valid_languages = ["en", "id"]
        if language.lower() not in valid_languages:
            await interaction.followup.send(f"❌ Bahasa tidak valid. Bahasa yang valid: {', '.join(valid_languages)}")
            return

        # Get subscribed channels from config
        subscribed_channels = config_manager.config.get("SUBSCRIBED_CHANNELS", {})

        # Convert channel_id to string
        channel_id = str(interaction.channel_id)

        # Add or update channel subscription
        subscribed_channels[channel_id] = {
            "region": region.lower(),
            "language": language.lower(),
            "last_update": None
        }

        # Save to config
        config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
        config_manager.save_config()

        # Create success embed
        embed = discord.Embed(
            title="✅ Berhasil Berlangganan Update Channel",
            description="Channel ini akan menerima update promo game harian dengan pengaturan berikut:",
            color=discord.Color.green()
        )

        embed.add_field(name="🌐 Region", value=region.upper(), inline=True)
        embed.add_field(name="🔤 Bahasa", value=language.upper(), inline=True)

        # Info how to use personal notifications
        embed.add_field(
            name="💡 Perbedaan dengan /subscribe",
            value="Perintah ini untuk notifikasi channel, sedangkan `/subscribe` untuk notifikasi pribadi.",
            inline=False
        )

        # Info on how to unsubscribe
        embed.add_field(
            name="ℹ️ Info",
            value="Untuk berhenti berlangganan update channel, gunakan perintah `/channel_unsubscribe`",
            inline=False
        )

        # Send success message
        await interaction.followup.send(embed=embed)

        # Track action
        leaderboard_manager.record_action(interaction.user.id, "subscriptions")

    except Exception as e:
        logger.error(f"❌ Error saat berlangganan: {e}")
        await interaction.followup.send("❌ Terjadi kesalahan saat mencoba berlangganan. Silakan coba lagi nanti.")

@app_commands.command(name="channel_unsubscribe", description="Berhenti berlangganan update promo game harian di channel ini")
async def channel_unsubscribe(interaction: discord.Interaction):
    """Unsubscribe a channel from daily game deals updates"""
    try:
        # Check permissions
        if not await check_permissions(interaction, "manage_channels"):
            await send_permission_error(interaction)
            return

        logger.info(f"🔍 Pengguna {interaction.user.id} berhenti berlangganan channel {interaction.channel.id} dari update harian")
        await interaction.response.defer(thinking=True, ephemeral=False)

        # Get subscribed channels from config
        subscribed_channels = config_manager.config.get("SUBSCRIBED_CHANNELS", {})

        # Convert channel_id to string
        channel_id = str(interaction.channel_id)

        # Check if channel is subscribed
        if channel_id not in subscribed_channels:
            await interaction.followup.send("❌ Channel ini tidak berlangganan update harian")
            return

        # Remove subscription
        del subscribed_channels[channel_id]

        # Save to config
        config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
        config_manager.save_config()

        # Send success message
        embed = discord.Embed(
            title="✅ Berhenti Berlangganan Channel",
            description="Channel ini telah berhenti menerima update promo game harian.",
            color=discord.Color.blue()
        )

        # Info how to use personal notifications
        embed.add_field(
            name="💡 Notifikasi Pribadi",
            value="Perintah ini hanya untuk notifikasi channel. Untuk mengelola notifikasi pribadi, gunakan `/subscribe` dan `/unsubscribe`.",
            inline=False
        )

        # Info on how to subscribe again
        embed.add_field(
            name="ℹ️ Info",
            value="Untuk berlangganan kembali, gunakan perintah `/channel_subscribe`",
            inline=False
        )

        await interaction.followup.send(embed=embed)

    except Exception as e:
        logger.error(f"❌ Error saat berhenti berlangganan: {e}")
        await interaction.followup.send("❌ Terjadi kesalahan saat mencoba berhenti berlangganan. Silakan coba lagi nanti.")

# Register commands to a bot
def setup(bot):
    # Register commands
    bot.tree.add_command(channel_subscribe)
    bot.tree.add_command(channel_unsubscribe)

    # Start the scheduler
    asyncio.create_task(schedule_daily_update(bot))

    logger.info("✅ Loaded service from module: scheduler")
