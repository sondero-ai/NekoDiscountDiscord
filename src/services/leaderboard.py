import datetime
import discord
from discord import app_commands
from src.utils.logger import logger
from src.utils.config_manager import config_manager
from src.utils.language_manager import language_manager

class LeaderboardManager:
    """Manages user leaderboard for promo hunters"""

    def __init__(self):
        self.leaderboard_data = {}
        self.load_leaderboard()

    def load_leaderboard(self):
        """Load leaderboard data from config"""
        try:
            leaderboard = config_manager.config.get("LEADERBOARD", {})
            if leaderboard:
                self.leaderboard_data = leaderboard
                logger.info(f"✅ Berhasil memuat data leaderboard untuk {len(leaderboard)} pengguna")
            else:
                logger.info("ℹ️ Tidak ada data leaderboard ditemukan, menginisialisasi leaderboard kosong")
                self.leaderboard_data = {}
        except Exception as e:
            logger.error(f"❌ Error saat memuat leaderboard: {e}")
            self.leaderboard_data = {}

    def save_leaderboard(self):
        """Save leaderboard data to config"""
        try:
            config_manager.config["LEADERBOARD"] = self.leaderboard_data
            config_manager.save_config()
            logger.info(f"✅ Berhasil menyimpan data leaderboard untuk {len(self.leaderboard_data)} pengguna")
        except Exception as e:
            logger.error(f"❌ Error saat menyimpan leaderboard: {e}")

    def record_action(self, user_id, action_type, value=1):
        """Record a user action in the leaderboard

        Args:
            user_id: Discord user ID
            action_type: Type of action ("deals_viewed", "wishlist_adds", "commands_used")
            value: Points to add (default: 1)
        """
        user_id = str(user_id)

        # Initialize user data if not exists
        if user_id not in self.leaderboard_data:
            self.leaderboard_data[user_id] = {
                "points": 0,
                "deals_viewed": 0,
                "wishlist_adds": 0,
                "commands_used": 0,
                "last_action": datetime.datetime.now().isoformat(),
                "join_date": datetime.datetime.now().isoformat()
            }

        # Update stats based on action type
        if action_type == "deals_viewed":
            self.leaderboard_data[user_id]["deals_viewed"] += value
            # Each deal viewed is worth 1 point
            points = value
        elif action_type == "wishlist_adds":
            self.leaderboard_data[user_id]["wishlist_adds"] += value
            # Each wishlist add is worth 5 points
            points = value * 5
        elif action_type == "commands_used":
            self.leaderboard_data[user_id]["commands_used"] += value
            # Each command used is worth 2 points
            points = value * 2
        else:
            # Unknown action type
            return False

        # Update total points and timestamp
        self.leaderboard_data[user_id]["points"] += points
        self.leaderboard_data[user_id]["last_action"] = datetime.datetime.now().isoformat()

        # Save after every 10 actions (to avoid excessive I/O)
        if (self.leaderboard_data[user_id]["deals_viewed"] +
            self.leaderboard_data[user_id]["wishlist_adds"] +
            self.leaderboard_data[user_id]["commands_used"]) % 10 == 0:
            self.save_leaderboard()

        return True

    def get_user_stats(self, user_id):
        """Get stats for a specific user"""
        user_id = str(user_id)
        if user_id in self.leaderboard_data:
            return self.leaderboard_data[user_id]
        return None

    def get_top_users(self, limit=10):
        """Get top users on the leaderboard"""
        # Sort users by points
        sorted_users = sorted(
            self.leaderboard_data.items(),
            key=lambda x: x[1]["points"],
            reverse=True
        )

        # Return top N users
        return sorted_users[:limit]

    def get_user_rank(self, user_id):
        """Get a user's rank on the leaderboard"""
        user_id = str(user_id)

        if user_id not in self.leaderboard_data:
            return None

        # Get user's points
        user_points = self.leaderboard_data[user_id]["points"]

        # Count how many users have more points
        rank = 1
        for id, data in self.leaderboard_data.items():
            if data["points"] > user_points:
                rank += 1

        return rank

@app_commands.command(name="leaderboard", description="Lihat papan peringkat pemburu promo")
async def leaderboard(interaction: discord.Interaction):
    """Show the promo hunter leaderboard"""
    try:
        logger.info(f"🔍 Pengguna {interaction.user.id} menggunakan perintah /leaderboard di channel {interaction.channel.id}")
        await interaction.response.defer(thinking=True, ephemeral=False)

        # Get user's language preference
        user_id = str(interaction.user.id)
        language = language_manager.get_user_language(user_id)

        # Get top users
        top_users = leaderboard_manager.get_top_users(10)

        # Create embed
        if language == "id":
            embed = discord.Embed(
                title="🏆 Leaderboard Pemburu Promo",
                description="Pengguna dengan poin tertinggi dalam mencari promo game!",
                color=discord.Color.gold()
            )
        else:
            embed = discord.Embed(
                title="🏆 Promo Hunter Leaderboard",
                description="Users with the highest points in finding game deals!",
                color=discord.Color.gold()
            )

        # Add fields for top users
        position = 1
        for user_id, stats in top_users:
            try:
                # Try to fetch user info
                user = await interaction.client.fetch_user(int(user_id))
                username = user.name
            except Exception:
                # Fall back to user ID if can't fetch
                username = f"User {user_id}"

            # Format stats
            points = stats["points"]
            deals = stats["deals_viewed"]
            wishlist = stats["wishlist_adds"]
            commands = stats["commands_used"]

            # Add medal emoji for top 3
            if position == 1:
                prefix = "🥇"
            elif position == 2:
                prefix = "🥈"
            elif position == 3:
                prefix = "🥉"
            else:
                prefix = f"{position}."

            # Create field based on language
            if language == "id":
                embed.add_field(
                    name=f"{prefix} {username}",
                    value=f"🔢 **Poin**: {points}\n👁️ **Promo Dilihat**: {deals}\n❤️ **Wishlist**: {wishlist}\n🔍 **Perintah**: {commands}",
                    inline=False
                )
            else:
                embed.add_field(
                    name=f"{prefix} {username}",
                    value=f"🔢 **Points**: {points}\n👁️ **Deals Viewed**: {deals}\n❤️ **Wishlist**: {wishlist}\n🔍 **Commands**: {commands}",
                    inline=False
                )

            position += 1

        # Add the requesting user's stats and rank if not in top 10
        user_rank = leaderboard_manager.get_user_rank(user_id)
        if user_rank and user_rank > 10:
            user_stats = leaderboard_manager.get_user_stats(user_id)

            if language == "id":
                embed.add_field(
                    name="➖➖➖ Peringkat Kamu ➖➖➖",
                    value=f"**#{user_rank}** - **{interaction.user.name}**\n🔢 **Poin**: {user_stats['points']}\n👁️ **Promo Dilihat**: {user_stats['deals_viewed']}\n❤️ **Wishlist**: {user_stats['wishlist_adds']}\n🔍 **Perintah**: {user_stats['commands_used']}",
                    inline=False
                )
            else:
                embed.add_field(
                    name="➖➖➖ Your Rank ➖➖➖",
                    value=f"**#{user_rank}** - **{interaction.user.name}**\n🔢 **Points**: {user_stats['points']}\n👁️ **Deals Viewed**: {user_stats['deals_viewed']}\n❤️ **Wishlist**: {user_stats['wishlist_adds']}\n🔍 **Commands**: {user_stats['commands_used']}",
                    inline=False
                )

        # Set footer based on language
        if language == "id":
            embed.set_footer(text="Gunakan bot untuk mendapatkan poin! | Diperbarui")
        else:
            embed.set_footer(text="Use the bot to gain points! | Updated")

        embed.timestamp = datetime.datetime.now()

        # Record command usage
        leaderboard_manager.record_action(user_id, "commands_used")

        # Send embed
        await interaction.followup.send(embed=embed)

    except Exception as e:
        logger.error(f"❌ Error saat menampilkan leaderboard: {e}")
        await interaction.followup.send("❌ Error menampilkan leaderboard.")

@app_commands.command(name="mystats", description="Lihat statistik kamu sebagai pemburu promo")
async def mystats(interaction: discord.Interaction):
    """Check your promo hunter stats"""
    try:
        logger.info(f"🔍 Pengguna {interaction.user.id} menggunakan perintah /mystats di channel {interaction.channel.id}")
        await interaction.response.defer(thinking=True, ephemeral=True)

        user_id = str(interaction.user.id)
        language = language_manager.get_user_language(user_id)

        # Get user stats
        stats = leaderboard_manager.get_user_stats(user_id)
        rank = leaderboard_manager.get_user_rank(user_id)

        # Create embed based on language
        if language == "id":
            title = "📊 Statistik Pemburu Promo Kamu"
            no_stats = "Kamu belum memiliki statistik. Gunakan bot untuk mulai mengumpulkan poin!"
        else:
            title = "📊 Your Promo Hunter Stats"
            no_stats = "You don't have any stats yet. Use the bot to start collecting points!"

        embed = discord.Embed(
            title=title,
            color=discord.Color.blue()
        )

        if stats and rank:
            # Convert ISO timestamp to datetime
            try:
                last_action = datetime.datetime.fromisoformat(stats["last_action"])
                join_date = datetime.datetime.fromisoformat(stats.get("join_date", stats["last_action"]))
                days_active = (datetime.datetime.now() - join_date).days
            except Exception:
                last_action = datetime.datetime.now()
                join_date = datetime.datetime.now()
                days_active = 0

            # Create fields based on language
            if language == "id":
                embed.add_field(
                    name="🏆 Peringkat",
                    value=f"#{rank} dari {len(leaderboard_manager.leaderboard_data)} pengguna",
                    inline=True
                )
                embed.add_field(
                    name="🔢 Poin Total",
                    value=str(stats["points"]),
                    inline=True
                )
                embed.add_field(
                    name="📅 Hari Aktif",
                    value=str(days_active),
                    inline=True
                )
                embed.add_field(
                    name="👁️ Promo Dilihat",
                    value=str(stats["deals_viewed"]),
                    inline=True
                )
                embed.add_field(
                    name="❤️ Game di Wishlist",
                    value=str(stats["wishlist_adds"]),
                    inline=True
                )
                embed.add_field(
                    name="🔍 Perintah Digunakan",
                    value=str(stats["commands_used"]),
                    inline=True
                )

                # Add tips
                embed.add_field(
                    name="💡 Cara Mendapatkan Poin",
                    value="• **+1** poin untuk setiap promo dilihat\n• **+5** poin untuk setiap game ditambahkan ke wishlist\n• **+2** poin untuk setiap perintah digunakan",
                    inline=False
                )

                embed.set_footer(text=f"Terakhir aktif: {last_action.strftime('%d-%m-%Y %H:%M')}")
            else:
                embed.add_field(
                    name="🏆 Rank",
                    value=f"#{rank} of {len(leaderboard_manager.leaderboard_data)} users",
                    inline=True
                )
                embed.add_field(
                    name="🔢 Total Points",
                    value=str(stats["points"]),
                    inline=True
                )
                embed.add_field(
                    name="📅 Days Active",
                    value=str(days_active),
                    inline=True
                )
                embed.add_field(
                    name="👁️ Deals Viewed",
                    value=str(stats["deals_viewed"]),
                    inline=True
                )
                embed.add_field(
                    name="❤️ Games in Wishlist",
                    value=str(stats["wishlist_adds"]),
                    inline=True
                )
                embed.add_field(
                    name="🔍 Commands Used",
                    value=str(stats["commands_used"]),
                    inline=True
                )

                # Add tips
                embed.add_field(
                    name="💡 How to Earn Points",
                    value="• **+1** point for each deal viewed\n• **+5** points for each game added to wishlist\n• **+2** points for each command used",
                    inline=False
                )

                embed.set_footer(text=f"Last active: {last_action.strftime('%Y-%m-%d %H:%M')}")
        else:
            embed.description = no_stats

        # Record command usage
        leaderboard_manager.record_action(user_id, "commands_used")

        # Send embed
        await interaction.followup.send(embed=embed, ephemeral=True)

    except Exception as e:
        logger.error(f"❌ Error saat menampilkan statistik pengguna: {e}")
        await interaction.followup.send("❌ Error menampilkan statistik.", ephemeral=True)

# Global instance
leaderboard_manager = LeaderboardManager()

# Register commands to a bot
def setup(bot):
    bot.tree.add_command(leaderboard)
    bot.tree.add_command(mystats)
