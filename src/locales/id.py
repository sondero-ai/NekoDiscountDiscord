"""
Indonesian language messages for Neko Discount Discord Bot.

Semua pesan yang ditampilkan ke pengguna dipusatkan di sini untuk
kemudahan pemeliharaan dan konsistensi. Pesan mendukung interpolasi
string menggunakan sintaks {placeholder}.
"""

MESSAGES = {
    # ============================================
    # SUCCESS MESSAGES (Pesan Sukses)
    # ============================================
    "success.game_added": "Game **{game_name}** berhasil ditambahkan ke wishlist!",
    "success.game_removed": "Game **{game_name}** berhasil dihapus dari wishlist!",
    "success.wishlist_cleared": "Wishlist kamu telah dibersihkan.",
    "success.region_set": "Region kamu telah diatur ke **{region}** ({currency})",
    "success.language_set": "Bahasa kamu telah diatur ke **Bahasa Indonesia** 🇮🇩",
    "success.theme_changed": "Tema UI telah diubah ke **{theme}**",
    "success.discount_set": "Minimum diskon diatur ke **{percent}%**",
    "success.scan_limit_set": "Limit scan diatur ke **{limit}** hasil per store",
    "success.subscribed": "Kamu akan menerima notifikasi untuk {notification_type} di channel ini.",
    "success.unsubscribed": "Kamu telah berhenti berlangganan {notification_type}.",
    "success.config_reloaded": "Konfigurasi berhasil dimuat ulang",
    "success.feedback_sent": "Feedback kamu telah dikirim ke developer. Terima kasih!",
    # ============================================
    # ERROR MESSAGES (Pesan Error)
    # ============================================
    "error.generic": "Terjadi kesalahan saat memproses permintaan Anda.",
    "error.game_not_found": "Game **{game_name}** tidak ditemukan di wishlist kamu.",
    "error.wishlist_full": "Wishlist kamu sudah penuh (maksimal {max_size} game).",
    "error.game_exists": "Game **{game_name}** sudah ada di wishlist kamu.",
    "error.invalid_region": "Kode region tidak valid. Region yang tersedia: {regions}",
    "error.invalid_language": "Kode bahasa tidak valid. Bahasa yang tersedia: {languages}",
    "error.invalid_theme": "Tema tidak valid. Tema yang tersedia: {themes}",
    "error.invalid_discount": "Persentase harus antara 1 dan 100.",
    "error.invalid_scan_limit": "Limit harus antara 1 dan 100.",
    "error.no_permission": "Kamu tidak memiliki izin untuk menggunakan perintah ini.",
    "error.rate_limited": "Mohon tunggu **{wait_time}** sebelum menggunakan perintah ini lagi.",
    "error.timeout": "Waktu pengambilan data habis. Server sedang sibuk, coba lagi nanti.",
    "error.fetch_failed": "Terjadi kesalahan saat mengambil data promo. Silahkan coba lagi nanti.",
    "error.service_unavailable": "Layanan notifikasi belum siap. Silakan coba lagi nanti.",
    "error.game_name_too_short": "Nama game harus minimal 2 karakter.",
    "error.game_name_too_long": "Nama game terlalu panjang. Maksimum 100 karakter.",
    "error.config_not_found": "File config.json tidak ditemukan!",
    "error.config_invalid": "Format file config.json tidak valid! Pastikan JSON sudah benar.",
    "error.command_not_found": "Perintah `/{command}` tidak ditemukan. Ketik `/help` untuk melihat daftar perintah yang tersedia.",
    # ============================================
    # INFO MESSAGES (Pesan Informasi)
    # ============================================
    "info.wishlist_empty": "Wishlist kamu kosong. Tambahkan game dengan `/addgame <nama_game>`",
    "info.no_deals_found": "Tidak ada promo ditemukan. Coba lagi nanti atau periksa region kamu.",
    "info.fetching_deals": "**Sedang mencari promo game terbaru...**\n> Harap tunggu sebentar...",
    "info.no_free_games": "Tidak ada game gratis yang ditemukan saat ini.",
    "info.not_subscribed": "Kamu tidak berlangganan notifikasi apapun saat ini.",
    "info.cache_cleared": "Cache data telah dihapus. Pencarian berikutnya akan mengambil data baru.",
    "info.no_feedback": "Belum ada feedback yang dikirimkan.",
    # ============================================
    # WARNING MESSAGES (Pesan Peringatan)
    # ============================================
    "warning.wishlist_empty": "Wishlist kamu sudah kosong.",
    "warning.confirm_clear": "Apakah kamu yakin ingin menghapus semua {count} game dari wishlist kamu?",
    "warning.action_irreversible": "Tindakan ini tidak dapat dibatalkan!",
    "warning.cancelled": "Tindakan telah dibatalkan.",
    # ============================================
    # EMBED TITLES (Judul Embed)
    # ============================================
    "embed.deals_title": "Promo Game Terbaru",
    "embed.wishlist_title": "Wishlist Kamu",
    "embed.help_title": "NekoDiscount Bot - Panduan Perintah",
    "embed.error_title": "Error",
    "embed.success_title": "Berhasil",
    "embed.warning_title": "Peringatan",
    "embed.info_title": "Informasi",
    "embed.settings_title": "Pengaturan",
    "embed.notification_title": "Status Notifikasi",
    "embed.feedback_title": "Feedback",
    "embed.about_title": "Tentang NekoDiscount Bot",
    "embed.free_games_title": "Game Gratis Baru Tersedia!",
    "embed.wishlist_discount_title": "Diskon Game di Wishlist Kamu!",
    "embed.all_time_low_title": "Harga Terendah Sepanjang Masa!",
    "embed.confirm_clear_title": "Konfirmasi Penghapusan",
    "embed.stats_title": "Statistik",
    # ============================================
    # EMBED DESCRIPTIONS (Deskripsi Embed)
    # ============================================
    "embed.deals_found": "Ditemukan **{count}** promo game!",
    "embed.deals_found_one": "Ditemukan **1** promo game!",
    "embed.free_section": "Game Gratis",
    "embed.discount_section": "Promo Diskon",
    "embed.daily_title": "Update Promo Game Harian",
    "embed.daily_desc": "Promo terbaik hari ini, diurutkan per tier dan diskon.",
    "embed.wishlist_count": "Berikut adalah {count} game di wishlist kamu:",
    "embed.free_games_desc": "Ada **{count}** game gratis baru yang bisa kamu klaim sekarang:",
    "embed.wishlist_discount_desc": "Hai! Ada game di wishlist kamu yang sedang diskon!",
    "embed.all_time_low_desc": "Game ini mencapai harga terendah sepanjang masa:",
    "embed.help_welcome": "Selamat datang di NekoDiscount Bot! Berikut adalah daftar perintah yang tersedia, dikelompokkan berdasarkan kategori untuk memudahkan penggunaan.",
    "embed.notification_desc": "Status langganan notifikasi kamu saat ini:",
    # ============================================
    # EMBED FIELD LABELS (Label Field Embed)
    # ============================================
    "field.price": "Harga",
    "field.store": "Store",
    "field.genre": "Genre",
    "field.duration": "Periode",
    "field.free_until": "Gratis sampai {date}",
    "field.promo_until": "Promo sampai {date}",
    "field.status": "Status",
    "field.added_at": "Ditambahkan",
    "field.last_checked": "Terakhir Dicek",
    "field.region": "Region",
    "field.original_price": "Harga Asli",
    "field.current_price": "Harga Sekarang",
    "field.previous_lowest": "Harga Terendah Sebelumnya",
    "field.notification_channel": "Channel Notifikasi",
    "field.notification_types": "Jenis Notifikasi",
    "field.manage_notifications": "Kelola Notifikasi",
    "field.statistics": "Statistik",
    "field.free_games_count": "{count} game gratis",
    "field.free_games_count_one": "1 game gratis",
    "field.discounted_games_count": "{count} game diskon",
    "field.discounted_games_count_one": "1 game diskon",
    "field.free": "Gratis",
    "field.tiers": "Sebaran Tier",
    "field.example": "Contoh",
    "field.usage": "Penggunaan",
    "field.parameters": "Parameter",
    "field.notes": "Catatan",
    "field.info": "Info",
    "field.tier": "Tier",
    "field.reviews": "ulasan",
    # ============================================
    # EMBED FOOTERS (Footer Embed)
    # ============================================
    "footer.deals": "Halaman {page}/{total} • Region: {region}",
    "footer.wishlist": "Kamu akan mendapat notifikasi Discord saat game di wishlist sedang diskon!",
    "footer.help": "Ketik /help [command] untuk melihat informasi detail tentang perintah tertentu.",
    "footer.notification_free": "Notifikasi Game Gratis • Gunakan /unsubscribe untuk berhenti",
    "footer.notification_wishlist": "Notifikasi Wishlist • Gunakan /unsubscribe untuk berhenti",
    "footer.notification_all_time_low": "Notifikasi Harga Terendah • Gunakan /unsubscribe untuk berhenti",
    "footer.settings_saved": "Pengaturan server disimpan",
    "footer.language_set": "Semua pesan bot sekarang akan ditampilkan dalam Bahasa Indonesia",
    "footer.currency_format": "Mata uang game akan ditampilkan dalam format ini",
    "footer.last_updated": "Terakhir diperbarui • Halaman {page}/{total}",
    "footer.deals_summary": "Terakhir diperbarui • {count} promo • Region: {region}",
    "footer.daily_more": "...dan {count} promo lainnya",
    "footer.daily_region": "Region: {region}",
    "footer.daily_hint": "Ketik /cek untuk daftar lengkap",
    "footer.bot_tagline": "NekoDiscount Bot • Menghemat adalah Gaya Hidup",
    # ============================================
    # BUTTON LABELS (Label Tombol)
    # ============================================
    "button.confirm": "Konfirmasi",
    "button.cancel": "Batal",
    "button.next": "Selanjutnya",
    "button.previous": "Sebelumnya",
    "button.first": "Pertama",
    "button.last": "Terakhir",
    # ============================================
    # NOTIFICATION TYPES (Jenis Notifikasi)
    # ============================================
    "notification.type.free": "game gratis baru",
    "notification.type.wishlist": "diskon game di wishlist",
    "notification.type.all_time_low": "harga terendah sepanjang masa",
    "notification.type.all": "semua jenis notifikasi",
    # ============================================
    # COMMAND CATEGORIES (Kategori Perintah)
    # ============================================
    "category.deals": "Promo Game",
    "category.store_filter": "Filter Toko",
    "category.wishlist": "Wishlist",
    "category.settings": "Pengaturan",
    "category.notifications": "Notifikasi",
    "category.info": "Informasi & Bantuan",
    # ============================================
    # COMMAND DESCRIPTIONS (Deskripsi Perintah)
    # ============================================
    "cmd.cek": "Menampilkan promo game terbaru dari semua platform",
    "cmd.diskon": "Menampilkan game dengan diskon besar",
    "cmd.gratis": "Menampilkan game yang sedang gratis saat ini",
    "cmd.steam": "Menampilkan promo di platform Steam",
    "cmd.epic": "Menampilkan promo di Epic Games Store",
    "cmd.gog": "Menampilkan promo di platform GOG",
    "cmd.filtergenre": "Mencari promo berdasarkan genre game",
    "cmd.wishlist": "Menampilkan daftar wishlist kamu",
    "cmd.addgame": "Menambahkan game ke wishlist",
    "cmd.removegame": "Menghapus game dari wishlist",
    "cmd.clearwishlist": "Menghapus semua game dari wishlist",
    "cmd.setregion": "Mengubah region harga game (us/id/jp/etc)",
    "cmd.language": "Mengubah bahasa bot (en/id)",
    "cmd.setscan": "Mengubah batas jumlah promo yang dipindai",
    "cmd.setdiscount": "Mengubah batas minimum persentase diskon",
    "cmd.settheme": "Mengubah tema tampilan bot (colorful/minimal/dark)",
    "cmd.subscribe": "Berlangganan notifikasi pribadi",
    "cmd.unsubscribe": "Berhenti berlangganan notifikasi pribadi",
    "cmd.notification_status": "Periksa status langganan notifikasi aktifmu saat ini",
    "cmd.channel_subscribe": "Berlangganan update promo game harian untuk seluruh channel",
    "cmd.channel_unsubscribe": "Berhenti berlangganan update harian untuk channel",
    "cmd.help": "Menampilkan panduan lengkap tentang cara menggunakan bot",
    "cmd.about": "Menampilkan informasi tentang bot dan data penggunaan",
    "cmd.ping": "Memeriksa respons dan latensi bot",
    "cmd.stats": "Tampilkan statistik penggunaan dan informasi server bot",
    "cmd.feedback": "Kirim feedback atau laporan bug kepada developer",
    "cmd.privacy": "Informasi tentang kebijakan privasi dan data yang kami simpan",
    "cmd.remove_my_data": "Hapus semua data pribadi Anda dari bot",
    # ============================================
    # MISC MESSAGES (Pesan Lainnya)
    # ============================================
    "misc.never_checked": "Belum pernah",
    "misc.unknown": "Tidak diketahui",
    "misc.no_info": "Tidak ada info",
    "misc.limited_time": "Waktu terbatas",
    "misc.all_time_low_badge": "**[Harga Terendah!]**",
    "misc.how_to_use": "Cara Menggunakan",
    "misc.how_to_use_help": "Ketik `/help [command]` untuk melihat informasi detail tentang perintah tertentu.\nContoh: `/help cek`",
}
