"""Help content: command tables and per-command documentation.

Split out of ``src/cogs/help_command.py`` so the cog holds command wiring and this module
holds the (long, mostly static) content a translator or operator edits.
"""

from typing import TypedDict

from src.locales import get_message


def get_command_descriptions(lang: str = "en") -> dict:
    """Get command descriptions in the specified language"""
    return {
        # Deals Category
        "cek": get_message("cmd.cek", lang),
        "diskon": get_message("cmd.diskon", lang),
        "gratis": get_message("cmd.gratis", lang),
        "steam": get_message("cmd.steam", lang),
        "epic": get_message("cmd.epic", lang),
        "gog": get_message("cmd.gog", lang),
        "filtergenre": get_message("cmd.filtergenre", lang),
        # Wishlist Category
        "wishlist": get_message("cmd.wishlist", lang),
        "addgame": get_message("cmd.addgame", lang),
        "removegame": get_message("cmd.removegame", lang),
        "clearwishlist": get_message("cmd.clearwishlist", lang),
        # Settings Category
        "setregion": get_message("cmd.setregion", lang),
        "language": get_message("cmd.language", lang),
        "setscan": get_message("cmd.setscan", lang),
        "setdiscount": get_message("cmd.setdiscount", lang),
        "settheme": get_message("cmd.settheme", lang),
        # Notification Category
        "subscribe": get_message("cmd.subscribe", lang),
        "unsubscribe": get_message("cmd.unsubscribe", lang),
        "notification_status": get_message("cmd.notification_status", lang),
        "channel_subscribe": get_message("cmd.channel_subscribe", lang),
        "channel_unsubscribe": get_message("cmd.channel_unsubscribe", lang),
        # Info Category
        "help": get_message("cmd.help", lang),
        "about": get_message("cmd.about", lang),
        "ping": get_message("cmd.ping", lang),
        "stats": get_message("cmd.stats", lang),
        "feedback": get_message("cmd.feedback", lang),
        "privacy": get_message("cmd.privacy", lang),
        "remove_my_data": get_message("cmd.remove_my_data", lang),
    }


# Legacy command descriptions for backward compatibility
COMMAND_DESCRIPTIONS = {
    # Deals Category
    "cek": "Menampilkan promo game terbaru dari semua platform",
    "diskon": "Menampilkan game dengan diskon besar",
    "gratis": "Menampilkan game yang sedang gratis saat ini",
    "steam": "Menampilkan promo di platform Steam",
    "epic": "Menampilkan promo di Epic Games Store",
    "gog": "Menampilkan promo di platform GOG",
    "filtergenre": "Mencari promo berdasarkan genre game",
    # Wishlist Category
    "wishlist": "Menampilkan daftar wishlist kamu",
    "addgame": "Menambahkan game ke wishlist",
    "removegame": "Menghapus game dari wishlist",
    "clearwishlist": "Menghapus semua game dari wishlist",
    # Settings Category
    "setregion": "Mengubah region harga game (us/id/jp/etc)",
    "language": "Mengubah bahasa bot (en/id)",
    "setscan": "Mengubah batas jumlah promo yang dipindai",
    "setdiscount": "Mengubah batas minimum persentase diskon",
    "settheme": "Mengubah tema tampilan bot (colorful/minimal/dark)",
    # Notification Category
    "subscribe": "Berlangganan notifikasi pribadi untuk game gratis, wishlist, atau diskon all-time low",
    "unsubscribe": "Berhenti berlangganan notifikasi pribadi",
    "notification_status": "Periksa status langganan notifikasi aktifmu saat ini",
    "channel_subscribe": "Berlangganan update promo game harian untuk seluruh channel",
    "channel_unsubscribe": "Berhenti berlangganan update harian untuk channel",
    # Info Category
    "help": "Menampilkan panduan lengkap tentang cara menggunakan bot",
    "about": "Menampilkan informasi tentang bot dan data penggunaan",
    "ping": "Memeriksa respons dan latensi bot",
    "stats": "Tampilkan statistik penggunaan dan informasi server bot",
    "feedback": "Kirim feedback atau laporan bug kepada developer",
    "privacy": "Informasi tentang kebijakan privasi dan data yang kami simpan",
    "remove_my_data": "Hapus semua data pribadi Anda dari bot",
}

# Command categories for organization
COMMAND_CATEGORIES = {
    "deals": ["cek", "diskon", "gratis", "steam", "epic", "gog", "filtergenre"],
    "wishlist": ["wishlist", "addgame", "removegame", "clearwishlist"],
    "settings": ["setregion", "language", "settheme", "setscan", "setdiscount"],
    "notifications": ["subscribe", "unsubscribe", "notification_status", "channel_subscribe", "channel_unsubscribe"],
    "info": ["help", "about", "ping", "stats", "feedback", "privacy", "remove_my_data"],
}


# Detailed command help information with examples and parameters
class CommandHelpInfo(TypedDict):
    """Shape of a single entry in DETAILED_HELP."""

    desc: str
    usage: str
    example: str
    params: dict[str, str]
    notes: str


DETAILED_HELP: dict[str, CommandHelpInfo] = {
    "cek": {
        "desc": COMMAND_DESCRIPTIONS["cek"],
        "usage": "/cek [limit]",
        "example": "/cek 30",
        "params": {"limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)"},
        "notes": "Menampilkan semua promo game terbaru, diurutkan dari game gratis diikuti oleh diskon terbesar.",
    },
    "gratis": {
        "desc": COMMAND_DESCRIPTIONS["gratis"],
        "usage": "/gratis [limit]",
        "example": "/gratis 10",
        "params": {"limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)"},
        "notes": "Hanya menampilkan game yang 100% gratis, tidak termasuk demo atau periode free trial.",
    },
    "diskon": {
        "desc": COMMAND_DESCRIPTIONS["diskon"],
        "usage": "/diskon [percentage] [limit]",
        "example": "/diskon 75 20",
        "params": {
            "percentage": "Persentase diskon minimum (opsional, default: 50%)",
            "limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)",
        },
        "notes": "Hasil diurutkan dari diskon tertinggi. Hanya menampilkan game dengan diskon besar.",
    },
    "steam": {
        "desc": COMMAND_DESCRIPTIONS["steam"],
        "usage": "/steam [limit]",
        "example": "/steam 15",
        "params": {"limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)"},
        "notes": "Menampilkan promo khusus dari platform Steam.",
    },
    "epic": {
        "desc": COMMAND_DESCRIPTIONS["epic"],
        "usage": "/epic [limit]",
        "example": "/epic 15",
        "params": {"limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)"},
        "notes": "Menampilkan promo khusus dari Epic Games Store.",
    },
    "gog": {
        "desc": COMMAND_DESCRIPTIONS["gog"],
        "usage": "/gog [limit]",
        "example": "/gog 15",
        "params": {"limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)"},
        "notes": "Menampilkan promo khusus dari platform GOG.",
    },
    "filtergenre": {
        "desc": COMMAND_DESCRIPTIONS["filtergenre"],
        "usage": "/filtergenre [genre] [limit]",
        "example": "/filtergenre RPG 15",
        "params": {
            "genre": "Genre yang ingin dicari (wajib)",
            "limit": "Jumlah hasil yang ingin ditampilkan (opsional, default: 20, maksimal: 50)",
        },
        "notes": "Menampilkan promo untuk game dengan genre yang ditentukan.",
    },
    "wishlist": {
        "desc": COMMAND_DESCRIPTIONS["wishlist"],
        "usage": "/wishlist",
        "example": "/wishlist",
        "params": {},
        "notes": "Daftar wishlist menyimpan hingga 25 game. Anda akan mendapat notifikasi ketika game di wishlist sedang promo.",
    },
    "addgame": {
        "desc": COMMAND_DESCRIPTIONS["addgame"],
        "usage": "/addgame [game]",
        "example": "/addgame Cyberpunk 2077",
        "params": {"game": "Nama game yang ingin ditambahkan ke wishlist (wajib)"},
        "notes": "Nama game sebaiknya spesifik dan akurat untuk memudahkan pencarian.",
    },
    "removegame": {
        "desc": COMMAND_DESCRIPTIONS["removegame"],
        "usage": "/removegame [game]",
        "example": "/removegame Cyberpunk 2077",
        "params": {"game": "Nama game yang ingin dihapus dari wishlist (wajib)"},
        "notes": "Menghapus game tertentu dari wishlist Anda.",
    },
    "clearwishlist": {
        "desc": COMMAND_DESCRIPTIONS["clearwishlist"],
        "usage": "/clearwishlist",
        "example": "/clearwishlist",
        "params": {},
        "notes": "Semua game akan dihapus dari wishlist. Tindakan ini tidak dapat dibatalkan.",
    },
    "setregion": {
        "desc": COMMAND_DESCRIPTIONS["setregion"],
        "usage": "/setregion [region]",
        "example": "/setregion ID",
        "params": {"region": "Kode region (us/eu/id) untuk harga (wajib)"},
        "notes": "Region mempengaruhi mata uang dan ketersediaan game. Gunakan region yang sesuai dengan lokasi Anda.",
    },
    "feedback": {
        "desc": COMMAND_DESCRIPTIONS["feedback"],
        "usage": "/feedback [message]",
        "example": "/feedback Saya menemukan bug saat menggunakan perintah /cek",
        "params": {"message": "Pesan feedback atau laporan bug yang ingin disampaikan (wajib)"},
        "notes": "Feedback Anda akan dikirimkan langsung ke developer bot. Mohon berikan detail yang cukup agar kami dapat memahami saran atau masalah yang Anda laporkan.",
    },
    "subscribe": {
        "desc": COMMAND_DESCRIPTIONS["subscribe"],
        "usage": "/subscribe [type]",
        "example": "/subscribe Game Gratis Baru",
        "params": {"type": "Jenis notifikasi (opsional, default: semua)"},
        "notes": "Tersedia tiga jenis notifikasi: Game gratis baru, diskon untuk game di wishlist, dan game dengan harga terendah sepanjang masa.",
    },
    "unsubscribe": {
        "desc": COMMAND_DESCRIPTIONS["unsubscribe"],
        "usage": "/unsubscribe [type]",
        "example": "/unsubscribe Game Gratis Baru",
        "params": {"type": "Jenis notifikasi yang ingin diberhentikan (opsional, default: semua)"},
        "notes": "Berhenti berlangganan satu jenis notifikasi atau semua notifikasi sekaligus.",
    },
    "notification_status": {
        "desc": COMMAND_DESCRIPTIONS["notification_status"],
        "usage": "/notification_status",
        "example": "/notification_status",
        "params": {},
        "notes": "Menampilkan semua jenis notifikasi yang sedang aktif dan channel tujuan notifikasi.",
    },
    "channel_subscribe": {
        "desc": COMMAND_DESCRIPTIONS["channel_subscribe"],
        "usage": "/channel_subscribe [region] [language]",
        "example": "/channel_subscribe id id",
        "params": {
            "region": "Kode region (us/id/jp) untuk harga (opsional, default: us)",
            "language": "Bahasa (en/id) untuk update (opsional, default: en)",
        },
        "notes": "Berlangganan update harian promo game di channel Discord tertentu. Hanya admin channel yang dapat menggunakan perintah ini.",
    },
    "channel_unsubscribe": {
        "desc": COMMAND_DESCRIPTIONS["channel_unsubscribe"],
        "usage": "/channel_unsubscribe",
        "example": "/channel_unsubscribe",
        "params": {},
        "notes": "Berhenti berlangganan update harian promo game di channel ini. Hanya admin channel yang dapat menggunakan perintah ini.",
    },
}
