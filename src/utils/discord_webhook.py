import asyncio
import datetime
import re
from typing import Any

import aiohttp

from src.utils.config_manager import config_manager
from src.utils.logger import logger

# Discord webhook URLs are credentials: anyone holding one can post to the channel.
# Only the canonical form is accepted so the bot never sends requests to an
# arbitrary host supplied through /webhook_add.
WEBHOOK_URL_PREFIX = "https://discord.com/api/webhooks/"
WEBHOOK_URL_PATTERN = re.compile(r"^[0-9]+/[A-Za-z0-9_.-]+$")


def is_valid_webhook_url(url: object) -> bool:
    """Return True only for a canonical Discord webhook URL."""
    if not isinstance(url, str) or not url.startswith(WEBHOOK_URL_PREFIX):
        return False
    remainder = url[len(WEBHOOK_URL_PREFIX) :].split("?", 1)[0]
    return WEBHOOK_URL_PATTERN.match(remainder) is not None


class WebhookManager:
    """Manages Discord webhook integration for big promo notifications"""

    def __init__(self):
        self.webhooks: dict[str, Any] = {}
        try:
            self.load_webhooks()
        except Exception as e:
            logger.error(f"❌ Error initializing webhook manager: {e}")
            # Initialize with empty webhooks to prevent further errors
            self.webhooks = {}

    def load_webhooks(self):
        """Load webhooks from config"""
        try:
            webhooks = config_manager.config.get("WEBHOOKS", {})
            if webhooks:
                self.webhooks = webhooks
                logger.info(f"✅ Berhasil memuat {len(webhooks)} konfigurasi webhook")
            else:
                logger.info("ℹ️ Tidak ada webhook yang dikonfigurasi")
                self.webhooks = {}  # Ensure it's an empty dict if not present
        except Exception as e:
            logger.error(f"❌ Gagal memuat webhook: {e}")
            self.webhooks = {}  # Reset to empty on error

    def save_webhooks(self):
        """Save webhooks to config"""
        try:
            config_manager.config["WEBHOOKS"] = self.webhooks
            config_manager.save_config()
            logger.info(f"✅ Berhasil menyimpan {len(self.webhooks)} konfigurasi webhook")
        except Exception as e:
            logger.error(f"❌ Gagal menyimpan webhook: {e}")

    async def send_webhook(self, webhook_url, embed_data):
        """Send data to a Discord webhook"""
        try:
            async with aiohttp.ClientSession() as session:
                webhook_data = {"embeds": [embed_data]}

                try:
                    async with session.post(webhook_url, json=webhook_data) as response:
                        if response.status == 204:
                            logger.info("✅ Notifikasi webhook berhasil dikirim")
                            return True
                        else:
                            error_text = await response.text()
                            logger.error(f"❌ Gagal mengirim webhook: {response.status} - {error_text}")

                            # If webhook not found, return special error
                            if response.status == 404:
                                logger.error(f"❌ Webhook tidak ditemukan atau telah dihapus: {webhook_url}")
                                return "not_found"
                            return False
                except aiohttp.ClientConnectorError as e:
                    logger.error(f"❌ Koneksi gagal ke webhook: {e}")
                    return False
                except Exception as e:
                    logger.error(f"❌ Error saat request webhook: {e}")
                    return False
        except Exception as e:
            logger.error(f"❌ Error saat mengirim webhook: {e}")
            return False

    def add_webhook(self, name, url, threshold=75, language="en", enabled=True):
        """Add or update a webhook configuration"""
        if not is_valid_webhook_url(url):
            logger.error(f"❌ Menolak webhook '{name}': URL bukan webhook Discord yang valid")
            return False
        try:
            self.webhooks[name] = {
                "url": url,
                "threshold": threshold,  # Discount percentage threshold for notifications
                "language": language,  # Language for notifications (en/id)
                "enabled": enabled,  # Whether this webhook is active
                "last_sent": None,  # Timestamp of last notification
            }
            self.save_webhooks()
            logger.info(f"✅ Webhook '{name}' berhasil ditambahkan dengan threshold {threshold}%")
            return True
        except Exception as e:
            logger.error(f"❌ Error saat menambahkan webhook: {e}")
            return False

    def remove_webhook(self, name):
        """Remove a webhook configuration"""
        try:
            if name in self.webhooks:
                del self.webhooks[name]
                self.save_webhooks()
                logger.info(f"✅ Webhook '{name}' berhasil dihapus")
                return True
            logger.warning(f"⚠️ Webhook '{name}' tidak ditemukan untuk dihapus")
            return False
        except Exception as e:
            logger.error(f"❌ Error saat menghapus webhook: {e}")
            return False

    def get_webhooks(self):
        """Get all webhook configurations"""
        return self.webhooks.copy()  # Return a copy to prevent modification

    async def notify_big_deal(self, deal, threshold=75):
        """Send notifications for a big deal to all applicable webhooks"""
        sent_count = 0
        webhooks_to_remove = []

        try:
            # Check if deal meets threshold
            discount_percent = deal.get("discount_percent", 0)
            if discount_percent < threshold:
                return 0

            # Create embed data
            thumbnail = deal.get("thumbnail", "")
            store = deal.get("store", "Unknown")
            store_emoji = (
                "🎯" if store == "Steam" else "🌟" if store == "Epic Games" else "🎲" if store == "GOG" else "🎮"
            )

            # Base embed that will be customized for each language
            base_embed: dict[str, Any] = {
                "title": f"{store_emoji} {deal['title']}",
                "color": 15158332,  # Red color for big discounts
                "timestamp": datetime.datetime.now().isoformat(),
                "thumbnail": {"url": thumbnail} if thumbnail else None,
                "footer": {"text": f"NekoDiscount Bot • {datetime.datetime.now().strftime('%Y-%m-%d')}"},
            }

            # Make a copy to avoid modifying during iteration
            webhooks_copy = self.webhooks.copy()

            # Send to each applicable webhook
            for name, webhook in webhooks_copy.items():
                try:
                    if not webhook.get("enabled", True):
                        continue

                    webhook_threshold = webhook.get("threshold", 75)
                    if discount_percent < webhook_threshold:
                        continue

                    # Customize embed based on language
                    embed = base_embed.copy()
                    language = webhook.get("language", "en")

                    if language == "id":
                        embed["description"] = (
                            f"💰 **Harga**: {deal.get('price', 'Unknown')}\n"
                            f"🏪 **Toko**: {store}\n"
                            f"🔥 **Diskon**: {discount_percent}%\n"
                            f"🏷️ **Genre**: {deal.get('genres', 'Unknown')}"
                        )
                        embed["footer"]["text"] = f"NekoDiscount Bot • {datetime.datetime.now().strftime('%d-%m-%Y')}"
                    else:
                        embed["description"] = (
                            f"💰 **Price**: {deal.get('price', 'Unknown')}\n"
                            f"🏪 **Store**: {store}\n"
                            f"🔥 **Discount**: {discount_percent}%\n"
                            f"🏷️ **Genre**: {deal.get('genres', 'Unknown')}"
                        )

                    # Send webhook
                    result = await self.send_webhook(webhook["url"], embed)

                    # Handle result
                    if result == "not_found":
                        # Mark webhook for removal if it doesn't exist anymore
                        webhooks_to_remove.append(name)
                        logger.warning(f"⚠️ Webhook '{name}' tidak ditemukan dan akan dihapus")
                    elif result:
                        sent_count += 1
                        logger.info(
                            f"✅ Notifikasi promo besar berhasil dikirim ke webhook '{name}' ({deal['title']} - {discount_percent}%)"
                        )

                        # Update last sent timestamp
                        self.webhooks[name]["last_sent"] = datetime.datetime.now().isoformat()
                except Exception as e:
                    logger.error(f"❌ Error saat memproses webhook '{name}': {e}")

            # Remove any invalid webhooks
            for name in webhooks_to_remove:
                if name in self.webhooks:
                    del self.webhooks[name]
                    logger.info(f"🗑️ Webhook '{name}' dihapus karena tidak valid")

            if sent_count > 0 or webhooks_to_remove:
                self.save_webhooks()
                if webhooks_to_remove:
                    logger.info(f"✅ {len(webhooks_to_remove)} webhook tidak valid telah dihapus")
                logger.info(f"✅ Total {sent_count} webhook dikirim untuk promo '{deal['title']}'")

            return sent_count
        except Exception as e:
            logger.error(f"❌ Error dalam notify_big_deal: {e}")
            return 0

    async def notify_multiple_deals(self, deals, threshold=75):
        """Send notifications for multiple big deals"""
        try:
            notification_count = 0

            logger.info(f"🔔 Memproses {len(deals)} promo besar untuk notifikasi webhook")

            for deal in deals:
                try:
                    if deal.get("discount_percent", 0) >= threshold:
                        sent = await self.notify_big_deal(deal, threshold)
                        notification_count += sent

                        # Add a small delay between webhook notifications to avoid rate limiting
                        if sent > 0:
                            await asyncio.sleep(1)
                except Exception as deal_error:
                    logger.error(f"❌ Error saat memproses deal {deal.get('title', 'Unknown')}: {deal_error}")
                    continue

            logger.info(f"✅ Total {notification_count} notifikasi webhook terkirim")
            return notification_count
        except Exception as e:
            logger.error(f"❌ Error dalam notify_multiple_deals: {e}")
            return 0


# Global instance
webhook_manager = WebhookManager()
