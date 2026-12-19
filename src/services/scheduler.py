import asyncio
import datetime

import discord

from src.locales import get_message
from src.services.cache import deal_cache
from src.services.deal_pipeline import deal_cache_key, fetch_deals
from src.services.notification_formatter import deal_row, store_emoji
from src.utils.config_manager import config_manager
from src.utils.discord_webhook import webhook_manager
from src.utils.logger import log_event, logger

# Running background tasks keyed by name
scheduled_tasks: dict[str, asyncio.Task[None]] = {}


def start_daily_update(bot: discord.Client) -> asyncio.Task[None]:
    """Start the daily update loop and return its task."""
    stop_daily_update()
    task = asyncio.create_task(daily_update_loop(bot))
    scheduled_tasks["daily_update"] = task
    logger.info("✅ Scheduler update harian berhasil dimulai")
    return task


def stop_daily_update() -> None:
    """Cancel the daily update loop if it is running."""
    task = scheduled_tasks.pop("daily_update", None)
    if task is not None:
        task.cancel()


async def daily_update_loop(bot: discord.Client) -> None:
    """Loop that runs the daily update at the scheduled time"""
    try:
        while True:
            # Drop expired cache entries once per cycle so the database cannot grow
            # forever (clear_expired was never called before).
            await deal_cache.aclear_expired()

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


async def _warm_browse_cache(region: str, deals: list[dict], min_discount: int) -> None:
    """Store the ``/cek`` listing for ``region`` from the rows the daily scan already holds.

    The daily push is unfiltered, so it cannot write the /cek key itself. One filter pass
    over the fetched rows (no extra store request) means the first /cek after the push is
    a cache hit instead of another three second scan. The key layout comes from the
    pipeline, so the command and this warm always agree on it.
    """
    browsable = [deal for deal in deals if deal.get("discount_percent", 0) >= min_discount]
    if not browsable:
        return
    await deal_cache.aset(deal_cache_key(region, min_discount), browsable)
    log_event(logger, "browse_cache_warmed", region=region, deals=len(browsable))


async def send_daily_update(bot: discord.Client) -> None:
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
        min_discount = config_manager.get_min_discount()

        # Fetch deals for each region
        for region in ["us", "id"]:
            try:
                deals = await fetch_deals(region=region, limit=scan_limit)
                if deals:
                    # Warm the /cek listing before the daily sort reorders the shared list:
                    # the pipeline's tier-then-discount order is what a cold /cek would store.
                    try:
                        await _warm_browse_cache(region, deals, min_discount)
                    except Exception as e:
                        logger.warning(f"⚠️ Gagal mengisi cache /cek untuk region {region}: {e}")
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
        for _region, deals in region_deals.items():
            for deal in deals:
                if deal.get("discount_percent", 0) >= 75:  # 75% or higher discount
                    big_deals.append(deal)

        if big_deals:
            logger.info(f"🔥 Ditemukan {len(big_deals)} promo besar (diskon 75%+)")
            # Send webhook notifications asynchronously
            asyncio.create_task(webhook_manager.notify_multiple_deals(big_deals, 75))

        # Process each channel. Stale ids are collected and removed after the loop:
        # deleting inside the iteration raises "dictionary changed size during
        # iteration" as soon as two channels are missing, which aborted the whole
        # daily push.
        stale_channel_ids: list[str] = []
        for channel_id, settings in list(subscribed_channels.items()):
            try:
                # Get channel object
                channel = bot.get_channel(int(channel_id))
                if not channel:
                    logger.warning(f"⚠️ Channel {channel_id} tidak ditemukan, menghapus dari langganan")
                    stale_channel_ids.append(channel_id)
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
                if not isinstance(channel, discord.abc.Messageable):
                    logger.warning(f"⚠️ Channel {channel_id} is not messageable, skipping")
                    continue
                await send_daily_update_to_channel(channel, deals, region, language)
                channel_name = getattr(channel, "name", str(channel_id))
                logger.info(f"✅ Mengirim update harian ke channel {channel_name} ({channel_id})")

            except Exception as e:
                logger.error(f"❌ Error saat mengirim update harian ke channel {channel_id}: {e}")

        # Drop subscriptions pointing at channels the bot can no longer see
        for channel_id in stale_channel_ids:
            subscribed_channels.pop(channel_id, None)

        # Save subscribed channels (in case any were removed)
        config_manager.config["SUBSCRIBED_CHANNELS"] = subscribed_channels
        config_manager.save_config()

    except Exception as e:
        logger.error(f"❌ Error saat mengirim update harian: {e}")


async def send_daily_update_to_channel(
    channel: discord.abc.Messageable, deals: list[dict], region: str, language: str = "en"
) -> None:
    """Send a daily update to a specific channel"""
    try:
        if not deals:
            return

        embed = build_daily_update_embed(deals, region, language)
        await channel.send(embed=embed)

    except Exception as e:
        logger.error(f"❌ Error saat mengirim update harian ke channel: {e}")
        raise


def build_daily_update_embed(deals: list[dict], region: str, language: str = "en") -> discord.Embed:
    """The daily push embed: the five best rows, every string localized.

    Rows come from the shared ``deal_row`` layout, so a push row and a ``/cek`` row for the
    same game read identically; each title links to its store page.
    """
    embed = discord.Embed(
        title=f"🎮 {get_message('embed.daily_title', language)}",
        description=get_message("embed.daily_desc", language),
        color=discord.Color.blue(),
    )

    top_deals = deals[:5]
    for deal in top_deals:
        name, value = deal_row(deal, language, show_genres=False)
        embed.add_field(name=f"{store_emoji(deal.get('store'))} {name}", value=value, inline=False)

    if top_deals and top_deals[0].get("thumbnail"):
        embed.set_thumbnail(url=top_deals[0]["thumbnail"])

    footer_parts = [get_message("footer.daily_region", language, region=region.upper())]
    if len(deals) > len(top_deals):
        footer_parts.insert(0, get_message("footer.daily_more", language, count=len(deals) - len(top_deals)))
    footer_parts.append(get_message("footer.daily_hint", language))
    embed.set_footer(text=" • ".join(footer_parts))
    embed.timestamp = datetime.datetime.now()
    return embed
