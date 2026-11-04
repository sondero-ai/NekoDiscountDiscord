"""
Security and privacy utility functions for NekoDiscount bot
"""

import re

import discord

from src.utils.logger import logger


def sanitize_input(text):
    """
    Sanitize user input to prevent injection attacks

    Args:
        text: The text to sanitize

    Returns:
        str: The sanitized text
    """
    if not text:
        return ""

    # Convert to string if not already
    if not isinstance(text, str):
        text = str(text)

    # Remove potentially dangerous characters
    sanitized = re.sub(r"[^\w\s\-_.,!?:;\'\"()[\]{}]", "", text)

    # Limit length
    if len(sanitized) > 1000:
        sanitized = sanitized[:1000]

    return sanitized


def sanitize_search_term(term):
    """
    Sanitize search terms for game searches

    Args:
        term: The search term to sanitize

    Returns:
        str: The sanitized search term
    """
    if not term:
        return ""

    # Convert to string if not already
    if not isinstance(term, str):
        term = str(term)

    # Allow alphanumeric, spaces, and some special characters
    sanitized = re.sub(r"[^\w\s\-_.,!?:;]", "", term)

    # Limit length
    if len(sanitized) > 100:
        sanitized = sanitized[:100]

    return sanitized


async def check_permissions(user_or_interaction, permission=None):
    """
    Check if user has the required permissions

    Args:
        user_or_interaction: The Discord interaction or user ID
        permission: The permission to check (administrator, manage_guild, etc.)

    Returns:
        bool: True if user has permission, False otherwise
    """
    # Handle when user_id is passed directly instead of interaction
    if isinstance(user_or_interaction, (int, str)):
        # For now, check against admin list in config
        from src.utils.config_manager import config_manager

        admin_ids = config_manager.config.get("ADMIN_IDS", [])
        return str(user_or_interaction) in [str(id) for id in admin_ids]

    # Handle interaction object
    interaction = user_or_interaction
    if not interaction.guild:
        return False

    # Check if user is the server owner
    if interaction.user.id == interaction.guild.owner_id:
        return True

    # Check for administrator permission specifically
    if permission == "administrator" and not interaction.user.guild_permissions.administrator:
        return False

    # Check for manage guild permission
    if permission == "manage_guild" and not interaction.user.guild_permissions.manage_guild:
        return False

    # Check for specific permission if provided
    return not (permission and not getattr(interaction.user.guild_permissions, permission, False))


async def check_global_permissions(user_or_interaction, permission="administrator"):
    """Gate commands that mutate process-wide settings.

    These commands (webhooks, /setdiscount, /reload_config, ...) change state for
    every guild the bot is in, so guild-local permissions are not enough: any
    guild owner or administrator could otherwise hijack the whole process.

    Allowed callers:
      * users listed in the bot-wide ``ADMIN_IDS`` config key, or
      * any user passing the guild permission check **when ADMIN_IDS is empty**,
        so a fresh install without an operator list is not locked out.
    """
    from src.utils.config_manager import config_manager

    if isinstance(user_or_interaction, (int, str)):
        user_id = str(user_or_interaction)
    else:
        interaction = user_or_interaction
        if not interaction.guild:
            return False
        user_id = str(interaction.user.id)

    admin_ids = {str(admin_id) for admin_id in config_manager.config.get("ADMIN_IDS", [])}
    if user_id in admin_ids:
        return True

    if not admin_ids:
        logger.warning("ADMIN_IDS is empty in config.json; falling back to guild permissions for a global command")
        if isinstance(user_or_interaction, (int, str)):
            return False
        return await check_permissions(user_or_interaction, permission)

    logger.warning(f"⚠️ User {user_id} denied a global command (not in ADMIN_IDS)")
    return False


async def send_permission_error(interaction):
    """
    Send a permission error message

    Args:
        interaction: The Discord interaction
    """
    embed = discord.Embed(
        title="❌ Izin Ditolak",
        description="Kamu tidak memiliki izin untuk menjalankan perintah ini.",
        color=discord.Color.red(),
    )

    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)

    logger.warning(f"⚠️ User {interaction.user.id} attempted to use a restricted command without permission")


# Privacy policy text
PRIVACY_NOTICE = """
**Kebijakan Privasi NekoDiscount Bot**

NekoDiscount bot mengumpulkan informasi berikut:
• ID Discord pengguna (untuk pengaturan region)
• Pengaturan region game (untuk menampilkan harga yang relevan)
• Data wishlist (jika pengguna menggunakan fitur wishlist)

**Penggunaan Data**:
• Data hanya digunakan untuk menyediakan layanan bot
• Tidak ada data yang dibagikan dengan pihak ketiga
• Data disimpan sebagai file JSON di server bot (tidak dienkripsi)

**Hak Pengguna**:
• `/remove_my_data` - Menghapus semua data pribadi
• `/privacy` - Menampilkan kebijakan privasi lengkap

Dengan menggunakan bot ini, kamu menyetujui pengumpulan data minimal ini untuk layanan bot.
"""

# Define the main privacy policy
FULL_PRIVACY_POLICY = """
**Kebijakan Privasi NekoDiscount Bot**

**1. Data yang Dikumpulkan**
NekoDiscount bot mengumpulkan dan menyimpan:
• ID Discord pengguna
• Pengaturan region untuk harga game
• Wishlist game (jika Anda menggunakan fitur tersebut)
• Data perintah yang dijalankan (untuk debugging dan logging)

**2. Tujuan Pengumpulan Data**
Data dikumpulkan dengan tujuan:
• Menyediakan harga game dalam mata uang yang relevan
• Menyimpan preferensi pengguna (region, wishlist)
• Meningkatkan performa bot dan debugging

**3. Penyimpanan Data**
• Data disimpan secara lokal di server yang aman
• Kami tidak menjual atau membagikan data pengguna dengan pihak ketiga
• Data yang sudah tidak digunakan akan dihapus secara otomatis

**4. Hak Pengguna**
Anda memiliki hak untuk:
• Mengakses data pribadi Anda
• Menghapus data pribadi Anda dengan perintah /remove_my_data
• Meminta informasi tentang data yang disimpan

**5. Keamanan**
• Kami mengimplementasikan langkah-langkah keamanan untuk melindungi data
• Semua input pengguna disanitasi untuk mencegah serangan
• Akses ke command admin dilindungi dengan permission check

**6. Perubahan Kebijakan**
Kami dapat memperbarui kebijakan ini sewaktu-waktu. Perubahan akan diinformasikan melalui server Discord resmi kami.

**7. Kontak**
Jika Anda memiliki pertanyaan tentang kebijakan privasi ini, gunakan perintah /feedback atau hubungi admin server.

Terakhir diperbarui: Juni 2024
"""
