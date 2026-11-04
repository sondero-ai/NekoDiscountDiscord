"""Shared error embed for settings-style responses."""

import discord

from src.locales import get_message


async def send_error(interaction: discord.Interaction, message: str, lang: str = "en") -> None:
    """Send ``message`` as an ephemeral error embed, whatever the interaction state is."""
    embed = discord.Embed(
        title=f"❌ {get_message('embed.error_title', lang)}", description=message, color=discord.Color.red()
    )
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)
