import datetime

import discord
from discord import app_commands
from discord.ext import commands

from src.services.leaderboard import leaderboard_manager
from src.utils.language_manager import language_manager
from src.utils.logger import logger


class LeaderboardCog(commands.Cog):
    """Cog exposing promo hunter leaderboard commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="leaderboard", description="Lihat papan peringkat pemburu promo")
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        """Show the promo hunter leaderboard"""
        try:
            logger.info(
                f"🔍 Pengguna {interaction.user.id} menggunakan perintah /leaderboard di channel {interaction.channel_id}"
            )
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
                    color=discord.Color.gold(),
                )
            else:
                embed = discord.Embed(
                    title="🏆 Promo Hunter Leaderboard",
                    description="Users with the highest points in finding game deals!",
                    color=discord.Color.gold(),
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
                        inline=False,
                    )
                else:
                    embed.add_field(
                        name=f"{prefix} {username}",
                        value=f"🔢 **Points**: {points}\n👁️ **Deals Viewed**: {deals}\n❤️ **Wishlist**: {wishlist}\n🔍 **Commands**: {commands}",
                        inline=False,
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
                        inline=False,
                    )
                else:
                    embed.add_field(
                        name="➖➖➖ Your Rank ➖➖➖",
                        value=f"**#{user_rank}** - **{interaction.user.name}**\n🔢 **Points**: {user_stats['points']}\n👁️ **Deals Viewed**: {user_stats['deals_viewed']}\n❤️ **Wishlist**: {user_stats['wishlist_adds']}\n🔍 **Commands**: {user_stats['commands_used']}",
                        inline=False,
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
    async def mystats(self, interaction: discord.Interaction) -> None:
        """Check your promo hunter stats"""
        try:
            logger.info(
                f"🔍 Pengguna {interaction.user.id} menggunakan perintah /mystats di channel {interaction.channel_id}"
            )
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

            embed = discord.Embed(title=title, color=discord.Color.blue())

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
                        inline=True,
                    )
                    embed.add_field(name="🔢 Poin Total", value=str(stats["points"]), inline=True)
                    embed.add_field(name="📅 Hari Aktif", value=str(days_active), inline=True)
                    embed.add_field(name="👁️ Promo Dilihat", value=str(stats["deals_viewed"]), inline=True)
                    embed.add_field(name="❤️ Game di Wishlist", value=str(stats["wishlist_adds"]), inline=True)
                    embed.add_field(name="🔍 Perintah Digunakan", value=str(stats["commands_used"]), inline=True)

                    # Add tips
                    embed.add_field(
                        name="💡 Cara Mendapatkan Poin",
                        value="• **+1** poin untuk setiap promo dilihat\n• **+5** poin untuk setiap game ditambahkan ke wishlist\n• **+2** poin untuk setiap perintah digunakan",
                        inline=False,
                    )

                    embed.set_footer(text=f"Terakhir aktif: {last_action.strftime('%d-%m-%Y %H:%M')}")
                else:
                    embed.add_field(
                        name="🏆 Rank",
                        value=f"#{rank} of {len(leaderboard_manager.leaderboard_data)} users",
                        inline=True,
                    )
                    embed.add_field(name="🔢 Total Points", value=str(stats["points"]), inline=True)
                    embed.add_field(name="📅 Days Active", value=str(days_active), inline=True)
                    embed.add_field(name="👁️ Deals Viewed", value=str(stats["deals_viewed"]), inline=True)
                    embed.add_field(name="❤️ Games in Wishlist", value=str(stats["wishlist_adds"]), inline=True)
                    embed.add_field(name="🔍 Commands Used", value=str(stats["commands_used"]), inline=True)

                    # Add tips
                    embed.add_field(
                        name="💡 How to Earn Points",
                        value="• **+1** point for each deal viewed\n• **+5** points for each game added to wishlist\n• **+2** points for each command used",
                        inline=False,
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


async def setup(bot: commands.Bot) -> None:
    """Load the LeaderboardCog into the bot."""
    await bot.add_cog(LeaderboardCog(bot))
