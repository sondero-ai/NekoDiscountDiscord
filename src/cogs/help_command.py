from typing import TypedDict

import discord
from discord import app_commands
from discord.ext import commands

from src.locales import get_message
from src.services.leaderboard import leaderboard_manager
from src.utils.embed_styles import BOT_ICON_URL, DISCORD_BLURPLE, DISCORD_RED, DIVIDER, EMOJIS
from src.utils.language_manager import language_manager
from src.utils.logger import logger


# Command descriptions - these will be fetched from locales dynamically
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


class HelpCog(commands.Cog):
    """Cog exposing the help command."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="help", description="Menampilkan daftar perintah dan panduan penggunaan bot")
    @app_commands.describe(command="Nama perintah spesifik yang ingin dilihat informasi detailnya (opsional)")
    async def help_command(self, interaction: discord.Interaction, command: str | None = None) -> None:
        """Display help information about bot commands"""
        try:
            # Get user language
            user_id = str(interaction.user.id)
            lang = language_manager.get_user_language(user_id)

            # Get localized command descriptions
            cmd_desc = get_command_descriptions(lang)

            # If a specific command is requested, show detailed help for it
            if command:
                await self.show_command_help(interaction, command.lower(), lang)
                return

            # Otherwise show the main help menu
            # Create main help embed
            help_embed = discord.Embed(
                title=f"{EMOJIS['GUIDE']} {get_message('embed.help_title', lang)}",
                description=(f"{get_message('embed.help_welcome', lang)}\n\n{DIVIDER}"),
                color=DISCORD_BLURPLE,
            )

            # Game Deals Category
            help_embed.add_field(
                name=f"{EMOJIS['DEALS']} **{get_message('category.deals', lang)}**",
                value=(
                    f"• `/cek` - {cmd_desc['cek']}\n"
                    f"• `/diskon` - {cmd_desc['diskon']}\n"
                    f"• `/gratis` - {cmd_desc['gratis']}\n"
                    f"• `/filtergenre` - {cmd_desc['filtergenre']}"
                ),
                inline=False,
            )

            # Store Specific Category
            help_embed.add_field(
                name=f"{EMOJIS['STORE']} **{get_message('category.store_filter', lang)}**",
                value=(
                    f"• `/steam` - {cmd_desc['steam']}\n• `/epic` - {cmd_desc['epic']}\n• `/gog` - {cmd_desc['gog']}"
                ),
                inline=False,
            )

            # Wishlist Category
            help_embed.add_field(
                name=f"{EMOJIS['WISHLIST']} **{get_message('category.wishlist', lang)}**",
                value=(
                    f"• `/wishlist` - {cmd_desc['wishlist']}\n"
                    f"• `/addgame` - {cmd_desc['addgame']}\n"
                    f"• `/removegame` - {cmd_desc['removegame']}\n"
                    f"• `/clearwishlist` - {cmd_desc['clearwishlist']}"
                ),
                inline=False,
            )

            # Settings Category
            help_embed.add_field(
                name=f"{EMOJIS['SETTINGS']} **{get_message('category.settings', lang)}**",
                value=(
                    f"• `/setregion` - {cmd_desc['setregion']}\n"
                    f"• `/language` - {cmd_desc['language']}\n"
                    f"• `/setscan` - {cmd_desc['setscan']}\n"
                    f"• `/setdiscount` - {cmd_desc['setdiscount']}\n"
                    f"• `/settheme` - {cmd_desc['settheme']}"
                ),
                inline=False,
            )

            # Info & Support Category
            help_embed.add_field(
                name=f"{EMOJIS['INFO']} **{get_message('category.info', lang)}**",
                value=(
                    f"• `/about` - {cmd_desc['about']}\n"
                    f"• `/feedback` - {cmd_desc['feedback']}\n"
                    f"• `/privacy` - {cmd_desc['privacy']}"
                ),
                inline=False,
            )

            # Notifications Category
            help_embed.add_field(
                name=f"{EMOJIS['NOTIFICATIONS']} **{get_message('category.notifications', lang)}**",
                value=(
                    f"• `/subscribe` - {cmd_desc['subscribe']}\n"
                    f"• `/unsubscribe` - {cmd_desc['unsubscribe']}\n"
                    f"• `/notification_status` - {cmd_desc['notification_status']}\n"
                    f"• `/channel_subscribe` - {cmd_desc['channel_subscribe']}\n"
                    f"• `/channel_unsubscribe` - {cmd_desc['channel_unsubscribe']}"
                ),
                inline=False,
            )

            # How to use detailed help
            help_embed.add_field(
                name=f"{EMOJIS['GUIDE']} **{get_message('misc.how_to_use', lang)}**",
                value=get_message("misc.how_to_use_help", lang),
                inline=False,
            )

            # Set footer
            help_embed.set_footer(text=get_message("footer.bot_tagline", lang), icon_url=BOT_ICON_URL)

            # Send help embed
            await interaction.response.send_message(embed=help_embed, ephemeral=True)
            logger.info(f"{EMOJIS['SUCCESS']} User {interaction.user.id} viewed help menu")

            # Record command usage
            try:
                leaderboard_manager.record_action(interaction.user.id, "commands_used")
            except Exception:
                pass

        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in help command: {e}")
            try:
                lang = language_manager.get_user_language(str(interaction.user.id))
            except Exception:
                lang = "en"
            error_embed = discord.Embed(
                title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                description=get_message("error.generic", lang),
                color=DISCORD_RED,
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    async def show_command_help(self, interaction: discord.Interaction, command_name: str, lang: str = "en") -> None:
        """Show detailed help for a specific command"""
        try:
            # If command exists in detailed help dictionary
            if command_name in DETAILED_HELP:
                cmd_info = DETAILED_HELP[command_name]

                # Get localized command description
                cmd_desc = get_command_descriptions(lang)
                description = cmd_desc.get(command_name, cmd_info["desc"])

                # Create detailed help embed
                embed = discord.Embed(
                    title=f"{EMOJIS['GUIDE']} {get_message('embed.help_title', lang)}: /{command_name}",
                    description=f"{description}\n\n{DIVIDER}",
                    color=DISCORD_BLURPLE,
                )

                # Usage section
                embed.add_field(
                    name=f"{EMOJIS['INFO']} {get_message('field.usage', lang)}",
                    value=f"`{cmd_info['usage']}`",
                    inline=False,
                )

                # Example section
                embed.add_field(
                    name=f"{EMOJIS['INFO']} {get_message('field.example', lang)}",
                    value=f"`{cmd_info['example']}`",
                    inline=False,
                )

                # Parameters section
                if cmd_info["params"]:
                    params_text = ""
                    for param, desc in cmd_info["params"].items():
                        params_text += f"• **{param}**: {desc}\n"

                    embed.add_field(
                        name=f"{EMOJIS['SETTINGS']} {get_message('field.parameters', lang)}",
                        value=params_text,
                        inline=False,
                    )

                # Notes section
                if cmd_info.get("notes"):
                    embed.add_field(
                        name=f"{EMOJIS['INFO']} {get_message('field.notes', lang)}",
                        value=cmd_info["notes"],
                        inline=False,
                    )

                # Set footer
                embed.set_footer(text=get_message("footer.help", lang), icon_url=BOT_ICON_URL)

                await interaction.response.send_message(embed=embed, ephemeral=True)
                logger.info(
                    f"{EMOJIS['SUCCESS']} User {interaction.user.id} requested detailed help for /{command_name}"
                )
            else:
                # Command not found
                embed = discord.Embed(
                    title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                    description=get_message("error.command_not_found", lang, command=command_name),
                    color=DISCORD_RED,
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            logger.error(f"{EMOJIS['ERROR']} Error in show_command_help for /{command_name}: {e}")
            error_embed = discord.Embed(
                title=f"{EMOJIS['ERROR']} {get_message('embed.error_title', lang)}",
                description=get_message("error.generic", lang),
                color=DISCORD_RED,
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Load the HelpCog into the bot."""
    await bot.add_cog(HelpCog(bot))
