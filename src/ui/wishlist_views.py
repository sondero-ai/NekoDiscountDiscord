"""Discord views used by the wishlist commands."""

import discord

from src.locales import get_message
from src.services.wishlist import wishlist_manager
from src.utils.logger import logger


class ClearWishlistConfirmView(discord.ui.View):
    """Confirmation view for /clearwishlist with confirm and cancel buttons."""

    def __init__(self, invoker_id: int, lang: str, game_count: int) -> None:
        super().__init__(timeout=60)  # 60 second timeout
        self.invoker_id = invoker_id
        self.lang = lang
        self.game_count = game_count
        # Localized labels are applied here because the decorator runs at class creation time.
        self.confirm_button.label = get_message("button.confirm", lang)
        self.cancel_button.label = get_message("button.cancel", lang)

    async def _reject_foreign_click(self, interaction: discord.Interaction) -> bool:
        """Reply with a permission error when someone else clicks a button."""
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                f"❌ {get_message('error.no_permission', self.lang)}", ephemeral=True
            )
            return True
        return False

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm_button(
        self, interaction: discord.Interaction, button: discord.ui.Button["ClearWishlistConfirmView"]
    ) -> None:
        if await self._reject_foreign_click(interaction):
            return

        # Clear the wishlist
        wishlist_manager.clear_wishlist(str(self.invoker_id))

        # Update message
        success_embed = discord.Embed(
            title=f"✅ {get_message('embed.success_title', self.lang)}",
            description=get_message("success.wishlist_cleared", self.lang),
            color=discord.Color.green(),
        )

        await interaction.response.edit_message(embed=success_embed, view=None)
        logger.info(f"✅ User {self.invoker_id} cleared their wishlist ({self.game_count} games)")

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_button(
        self, interaction: discord.Interaction, button: discord.ui.Button["ClearWishlistConfirmView"]
    ) -> None:
        if await self._reject_foreign_click(interaction):
            return

        # Update message
        cancel_embed = discord.Embed(
            title=f"❌ {get_message('embed.error_title', self.lang)}",
            description=get_message("warning.cancelled", self.lang),
            color=discord.Color.red(),
        )

        await interaction.response.edit_message(embed=cancel_embed, view=None)
