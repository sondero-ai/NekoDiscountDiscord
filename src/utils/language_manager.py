from src.utils.logger import logger
from src.utils.config_manager import config_manager

class LanguageManager:
    """Manages language localization for the bot"""

    def __init__(self):
        self.translations = {}
        self.default_language = "en"
        self.user_languages = {}
        self.load_translations()
        self.load_user_languages()

    def load_translations(self):
        """Load translations from the built-in translations"""
        try:
            # Default English translations
            self.translations["en"] = {
                # General
                "error_occurred": "An error occurred",
                "command_processed": "Command processed successfully",

                # Deal information
                "price": "Price",
                "store": "Store",
                "discount": "Discount",
                "genre": "Genre",
                "free_game": "Free Game",
                "free_games": "Free Games",
                "deals_found": "Deals Found",
                "no_deals_found": "No deals found",
                "big_discounts": "Big Discounts",
                "game_deals": "Game Deals",
                "daily_update": "Daily Update",
                "ends_in_days": "Ends in {days} days",
                "ends_today": "Ends today!",
                "end_date_unknown": "End date unknown",

                # Commands
                "search_in_progress": "Search in progress...",
                "please_wait": "Please wait",
                "collecting_data": "Collecting data",
                "results_for": "Results for",
                "page": "Page",
                "region": "Region",
                "limit": "Limit",

                # Wishlist
                "wishlist_title": "Your Wishlist",
                "wishlist_empty": "Your wishlist is empty",
                "wishlist_added": "Added to wishlist",
                "wishlist_removed": "Removed from wishlist",
                "wishlist_alert": "Wishlist Game Alert!",

                # Genres
                "available_genres": "Available Genres",
                "genre_search": "Searching for games with genre",
                "genre_not_found": "No games found with that genre",

                # Notifications
                "notification_enabled": "Notifications enabled",
                "notification_disabled": "Notifications disabled",

                # Scheduler
                "daily_deals_title": "Daily Game Deals Update",
                "check_out_deals": "Check out these amazing deals!",
                "and_more": "...and {count} more",

                # Settings
                "settings_updated": "Settings updated",
                "current_settings": "Current Settings",

                # Help
                "help_title": "Help and Commands",
                "command_list": "Command List",
                "command_description": "Description",

                # Discord webhook
                "webhook_added": "Webhook added successfully",
                "webhook_removed": "Webhook removed successfully",
                "webhook_list": "Webhook List",
                "webhook_notification": "Big Discount Alert!"
            }

            # Indonesian translations
            self.translations["id"] = {
                # General
                "error_occurred": "Terjadi kesalahan",
                "command_processed": "Perintah berhasil diproses",

                # Deal information
                "price": "Harga",
                "store": "Toko",
                "discount": "Diskon",
                "genre": "Genre",
                "free_game": "Game Gratis",
                "free_games": "Game Gratis",
                "deals_found": "Promo Ditemukan",
                "no_deals_found": "Tidak ada promo yang ditemukan",
                "big_discounts": "Diskon Besar",
                "game_deals": "Promo Game",
                "daily_update": "Update Harian",
                "ends_in_days": "Berakhir dalam {days} hari",
                "ends_today": "Berakhir hari ini!",
                "end_date_unknown": "Tanggal berakhir tidak diketahui",

                # Commands
                "search_in_progress": "Pencarian sedang berlangsung...",
                "please_wait": "Mohon tunggu",
                "collecting_data": "Mengumpulkan data",
                "results_for": "Hasil untuk",
                "page": "Halaman",
                "region": "Region",
                "limit": "Batas",

                # Wishlist
                "wishlist_title": "Wishlist Kamu",
                "wishlist_empty": "Wishlist kamu kosong",
                "wishlist_added": "Ditambahkan ke wishlist",
                "wishlist_removed": "Dihapus dari wishlist",
                "wishlist_alert": "Pemberitahuan Game Wishlist!",

                # Genres
                "available_genres": "Genre yang Tersedia",
                "genre_search": "Mencari game dengan genre",
                "genre_not_found": "Tidak ada game yang ditemukan dengan genre tersebut",

                # Notifications
                "notification_enabled": "Notifikasi diaktifkan",
                "notification_disabled": "Notifikasi dinonaktifkan",

                # Scheduler
                "daily_deals_title": "Update Promo Game Harian",
                "check_out_deals": "Lihat promo game terbaik hari ini!",
                "and_more": "...dan {count} lainnya",

                # Settings
                "settings_updated": "Pengaturan diperbarui",
                "current_settings": "Pengaturan Saat Ini",

                # Help
                "help_title": "Bantuan dan Perintah",
                "command_list": "Daftar Perintah",
                "command_description": "Deskripsi",

                # Discord webhook
                "webhook_added": "Webhook berhasil ditambahkan",
                "webhook_removed": "Webhook berhasil dihapus",
                "webhook_list": "Daftar Webhook",
                "webhook_notification": "Pemberitahuan Diskon Besar!"
            }

            logger.info(f"✅ Berhasil memuat terjemahan untuk {len(self.translations)} bahasa")

        except Exception as e:
            logger.error(f"❌ Error saat memuat terjemahan: {e}")

    def load_user_languages(self):
        """Load user language preferences"""
        try:
            # Load from config manager
            user_languages = config_manager.config.get("USER_LANGUAGES", {})
            self.user_languages = user_languages
            logger.info(f"✅ Berhasil memuat preferensi bahasa untuk {len(self.user_languages)} pengguna")
        except Exception as e:
            logger.error(f"❌ Error saat memuat bahasa pengguna: {e}")

    def save_user_languages(self):
        """Save user language preferences"""
        try:
            config_manager.config["USER_LANGUAGES"] = self.user_languages
            config_manager.save_config()
            logger.info(f"✅ Berhasil menyimpan preferensi bahasa untuk {len(self.user_languages)} pengguna")
        except Exception as e:
            logger.error(f"❌ Error saat menyimpan bahasa pengguna: {e}")

    def get_text(self, key, language="en", **kwargs):
        """Get translated text for a key"""
        # If language is not supported, fall back to default
        if language not in self.translations:
            language = self.default_language

        # Get the translation
        translation = self.translations[language].get(key, key)

        # Format with kwargs if provided
        if kwargs:
            try:
                translation = translation.format(**kwargs)
            except KeyError as e:
                logger.warning(f"⚠️ Format key hilang dalam terjemahan: {e}")
            except Exception as e:
                logger.error(f"❌ Error saat memformat terjemahan: {e}")

        return translation

    def set_user_language(self, user_id, language):
        """Set a user's preferred language"""
        # Validate language
        if language not in self.translations:
            logger.warning(f"⚠️ Percobaan mengatur bahasa tidak valid '{language}' untuk pengguna {user_id}")
            return False

        # Set preference
        self.user_languages[str(user_id)] = language
        self.save_user_languages()
        logger.info(f"✅ Bahasa untuk pengguna {user_id} diatur ke {language}")
        return True

    def get_user_language(self, user_id):
        """Get a user's preferred language"""
        return self.user_languages.get(str(user_id), self.default_language)

    def get_available_languages(self):
        """Get list of available languages"""
        return list(self.translations.keys())

# Global instance
language_manager = LanguageManager()
