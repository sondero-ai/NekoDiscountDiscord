import discord
from discord.ext import commands
import asyncio
import os
import sys
import traceback

# Add error handler for Discord HTTP errors
def global_exception_handler(loop, context):
    exception = context.get('exception')
    if isinstance(exception, discord.errors.HTTPException) and exception.code == 10015:
        print(f"WEBHOOK ERROR CAUGHT: {exception}")
        print(f"Error context: {context}")
        print(f"Error details: {traceback.format_exc()}")
    else:
        print(f"Unhandled exception: {context}")

# Add the src directory to the path so we can import from our modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.utils.logger import logger, setup_discord_logging
from src.utils.config_manager import config_manager
from src.utils.theme_manager import setup_theme
from src.utils.language_manager import language_manager
from src.utils.rate_limiter import rate_limiter
from src.utils.embed_styles import BOT_ICON_URL, DIVIDER

# Import from new module structure
from src.constants.colors import EmbedColors
from src.constants.emojis import Emojis

# Initialize intents
intents = discord.Intents.default()
intents.message_content = True

class NekoBot(commands.Bot):
    """Main bot class for NekoDiscount Bot"""

    async def setup_hook(self):
        """Initialize bot and load all command modules"""
        # Set up bot components
        try:
            # Initialize Discord logging if admin channel is configured
            admin_channel_id = config_manager.config.get("ADMIN_CHANNEL_ID")
            if admin_channel_id:
                setup_discord_logging(self, int(admin_channel_id))
                logger.info(f"📝 Discord logging enabled for channel ID {admin_channel_id}")
            else:
                logger.warning("⚠️ Admin channel ID not configured. Discord logging disabled.")

            # Load commands from each module
            await self.load_command_modules()

            # Initialize theme from config
            theme_name = config_manager.config.get("UI_THEME", "colorful")
            setup_theme(theme_name)
            logger.info(f"🎨 UI theme set to: {theme_name}")

            # Check language manager loaded correctly
            language_count = len(language_manager.get_available_languages())
            logger.info(f"🌐 Language manager loaded with {language_count} languages")

            # Sync application commands
            synced = await self.tree.sync()
            logger.info(f"✅ Slash commands synced: {len(synced)} commands")

        except Exception as e:
            logger.error(f"❌ Error during setup: {e}")
            traceback.print_exc()

    async def load_command_modules(self):
        """Load all command modules from the commands directory"""
        commands_path = os.path.join(os.path.dirname(__file__), "src", "commands")
        services_path = os.path.join(os.path.dirname(__file__), "src", "services")

        # Get all Python files in the commands directory
        command_files = [f[:-3] for f in os.listdir(commands_path)
                        if f.endswith('.py') and not f.startswith('__')]

        for command_file in command_files:
            try:
                # Import the module
                module_path = f"src.commands.{command_file}"
                module = __import__(module_path, fromlist=['setup'])

                # Call the setup function to register commands
                if hasattr(module, 'setup'):
                    module.setup(self)
                    logger.info(f"✅ Loaded commands from module: {command_file}")
                else:
                    logger.warning(f"⚠️ Module {command_file} doesn't have a setup function")

            except Exception as e:
                logger.error(f"❌ Failed to load commands from {command_file}: {e}")
                traceback.print_exc()

        # Also load service modules with setup functions
        service_files = [f[:-3] for f in os.listdir(services_path)
                        if f.endswith('.py') and not f.startswith('__')]

        # First load services that other services might depend on
        priority_services = ["price_history", "notification_service"]

        # First process priority services
        for service_name in priority_services:
            if f"{service_name}.py" in [f for f in os.listdir(services_path) if f.endswith('.py')]:
                try:
                    module_path = f"src.services.{service_name}"
                    module = __import__(module_path, fromlist=['setup'])

                    if hasattr(module, 'setup'):
                        module.setup(self)
                        logger.info(f"✅ Loaded priority service from module: {service_name}")
                        # Remove from main list to avoid loading twice
                        if service_name in service_files:
                            service_files.remove(service_name)
                except Exception as e:
                    logger.error(f"❌ Failed to load priority service from {service_name}: {e}")
                    traceback.print_exc()

        # Then load the rest of the services
        for service_file in service_files:
            try:
                # Import the module
                module_path = f"src.services.{service_file}"
                module = __import__(module_path, fromlist=['setup'])

                # Call the setup function if it exists
                if hasattr(module, 'setup'):
                    module.setup(self)
                    logger.info(f"✅ Loaded service from module: {service_file}")

            except Exception as e:
                # Ignore modules without setup function
                if "has no attribute 'setup'" not in str(e):
                    logger.error(f"❌ Failed to load service from {service_file}: {e}")
                    traceback.print_exc()

    async def on_ready(self):
        """Called when the bot is ready"""
        logger.info(f"✅ Bot {self.user} is active!")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="🎮 Game Deals | /help"
            ),
            status=discord.Status.online
        )

        # Log bot statistics
        guild_count = len(self.guilds)
        user_count = sum(guild.member_count for guild in self.guilds)
        logger.info(f"📊 Bot is active in {guild_count} servers with {user_count} total users")

    async def on_guild_join(self, guild):
        """Called when the bot joins a new server"""
        logger.info(f"{Emojis.SUCCESS} Bot joined a new guild: {guild.name} (ID: {guild.id})")

        # Find a default channel to send welcome message
        default_channel = None
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                default_channel = channel
                break

        if default_channel:
            # Get current version
            version = config_manager.config.get("VERSION", "2.0")

            welcome_embed = discord.Embed(
                title=f"{Emojis.DEALS} NekoDiscount Bot - Game Deals #1 di Indonesia",
                description=(
                    f"## Selamat datang di {guild.name}! 👋\n\n"
                    "Saya adalah bot yang akan membantu kamu menemukan promo game terbaik dari berbagai platform gaming populer.\n\n"
                    f"{DIVIDER}"
                ),
                color=EmbedColors.BLURPLE
            )

            welcome_embed.add_field(
                name=f"{Emojis.DEALS} **Fitur Utama**",
                value=(
                    "• `/cek` - Lihat semua promo game terbaru\n"
                    "• `/gratis` - Temukan game yang sedang gratis\n"
                    "• `/diskon` - Filter game dengan diskon besar\n"
                    "• `/steam` - Lihat promo game di Steam\n"
                    "• `/epic` - Lihat promo game di Epic Games\n"
                    "• `/gog` - Lihat promo game di GOG\n"
                    "• `/wishlist` - Kelola wishlist game kamu"
                ),
                inline=True
            )

            welcome_embed.add_field(
                name=f"{Emojis.SETTINGS} **Setup Awal**",
                value=(
                    "• `/setregion` - Set region harga (default: US)\n"
                    "• `/language` - Set bahasa (ID/EN)\n"
                    "• `/subscribe` - Dapatkan notifikasi pribadi\n"
                    "• `/channel_subscribe` - Dapatkan update harian di channel\n"
                    "• `/help` - Lihat semua perintah"
                ),
                inline=True
            )

            welcome_embed.add_field(
                name=f"{Emojis.NOTIFICATIONS} **Sistem Notifikasi**",
                value=(
                    "• Gunakan `/subscribe` untuk notifikasi pribadi\n"
                    "• Dapatkan notifikasi game gratis baru\n"
                    "• Dapatkan notifikasi diskon untuk game di wishlist\n"
                    "• Dapatkan notifikasi harga terendah sepanjang masa\n"
                    "• Gunakan `/channel_subscribe` untuk update channel"
                ),
                inline=False
            )

            # Add a call-to-action message
            welcome_embed.add_field(
                name=f"{Emojis.START} **Mulai Sekarang**",
                value="Ketik `/help` untuk melihat semua perintah atau `/cek` untuk langsung melihat promo game terbaru!",
                inline=False
            )

            # Add guild stats
            welcome_embed.add_field(
                name=f"{Emojis.STATS} **Statistik**",
                value=f"Bot aktif di {len(self.guilds)} server dengan {sum(g.member_count for g in self.guilds)} pengguna",
                inline=False
            )

            welcome_embed.set_footer(
                text=f"NekoDiscount Bot v{version} • Dibuat dengan ❤️ oleh NekoTeam",
                icon_url=BOT_ICON_URL
            )

            welcome_embed.set_thumbnail(url=BOT_ICON_URL)

            try:
                await default_channel.send(embed=welcome_embed)
                logger.info(f"{Emojis.SUCCESS} Sent welcome message to {guild.name} in channel {default_channel.name}")
            except Exception as e:
                logger.error(f"{Emojis.ERROR} Failed to send welcome message to guild {guild.name}: {e}")

    async def on_application_command(self, interaction):
        """
        Called when a slash command is used
        Implements rate limiting for commands
        """
        command_name = interaction.command.name
        user_id = str(interaction.user.id)

        # Check rate limit
        can_proceed = await rate_limiter.apply_rate_limit(interaction, command_name)

        if not can_proceed:
            # The rate limiter has already sent a message to the user
            return

        # Log command usage
        logger.info(f"🔍 User {user_id} used /{command_name} command in server {interaction.guild_id}")

        # Continue with normal command processing
        await self.process_application_commands(interaction)

    async def on_application_command_error(self, interaction, error):
        """Handle application command errors"""
        if isinstance(error, discord.app_commands.errors.CommandOnCooldown):
            # Handle cooldown errors
            error_embed = discord.Embed(
                title=f"{Emojis.TIME} Cooldown",
                description=f"Command sedang dalam cooldown. Coba lagi dalam {error.retry_after:.1f} detik.",
                color=EmbedColors.ERROR
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)
        else:
            # Log other errors
            logger.error(f"{Emojis.ERROR} Error executing command {interaction.command.name}: {error}")
            traceback.print_exc()

            # Notify user
            try:
                error_embed = discord.Embed(
                    title=f"{Emojis.ERROR} Error",
                    description="Terjadi kesalahan saat menjalankan perintah. Administrator bot telah diberitahu.",
                    color=EmbedColors.ERROR
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
            except discord.errors.InteractionResponded:
                try:
                    error_embed = discord.Embed(
                        title=f"{Emojis.ERROR} Error",
                        description="Terjadi kesalahan saat menjalankan perintah. Administrator bot telah diberitahu.",
                        color=EmbedColors.ERROR
                    )
                    await interaction.followup.send(embed=error_embed, ephemeral=True)
                except Exception:
                    pass

def run_bot():
    """Run the NekoDiscount bot with error handling"""
    try:
        # Configure logging
        logger.info("🚀 Bot NekoDiscount sedang memulai...")
        logger.info("📝 Log akan disimpan di logs/bot.log")

        # Set up error handling for the event loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.set_exception_handler(global_exception_handler)

        # Create bot instance with intents
        intents = discord.Intents.default()
        intents.message_content = True
        bot = NekoBot(command_prefix="!", intents=intents)

        # Get token from config manager
        token = config_manager.token
        if not token:
            logger.error("❌ Token Discord tidak ditemukan di file .env atau config.json")
            return

        # Run the bot
        bot.run(token, log_handler=None)
    except Exception as e:
        logger.critical(f"❌ Bot gagal dimulai: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    run_bot()
