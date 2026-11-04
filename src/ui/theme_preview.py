"""Preview embed shown after /settheme."""

import datetime

import discord

from src.locales import get_message


def theme_preview_embed(tema_obj, lang: str) -> discord.Embed:
    """Embed demonstrating the emoji, colours and footer of a theme."""
    embed = discord.Embed(
        title=f"{tema_obj.get_emoji('success')} {get_message('embed.success_title', lang)}",
        description=get_message("success.theme_changed", lang, theme=tema_obj.name.capitalize()),
        color=tema_obj.get_color("primary"),
        timestamp=datetime.datetime.now(),
    )

    embed.add_field(
        name=f"🎮 {get_message('field.example', lang)}",
        value=(
            f"> {tema_obj.get_store_emoji('Steam')} **{get_message('field.store', lang)}**: Steam\n"
            f"> {tema_obj.get_emoji('price')} **{get_message('field.price', lang)}**: 75% off\n"
            f"> {tema_obj.get_emoji('duration')} **{get_message('field.duration', lang)}**: 3 days"
        ),
        inline=False,
    )

    embed.add_field(
        name=f"🎨 {get_message('embed.settings_title', lang)}",
        value=(
            f"Emoji: {tema_obj.get_emoji('free')} {tema_obj.get_emoji('discount_high')} "
            f"{tema_obj.get_emoji('discount_medium')}\nFooter: {tema_obj.get_footer_text()}"
        ),
        inline=False,
    )

    embed.set_footer(text=tema_obj.get_footer_text())
    return embed
