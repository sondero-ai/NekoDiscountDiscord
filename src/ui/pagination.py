import discord
from discord.ui import Button, View


class PaginationView(View):
    """Pagination view for navigating through multiple embeds"""

    def __init__(self, embeds):
        super().__init__(timeout=120)  # 2 minute timeout
        self.embeds = embeds
        self.current_page = 0
        self.total_pages = len(embeds)
        self.message: discord.Message | None = None

        # Update the buttons status (first page has no prev)
        self.update_buttons()

    def update_buttons(self):
        """Enable/disable buttons based on current page"""
        for item in self.children:
            if not isinstance(item, Button):
                continue
            if item.custom_id == "prev":
                item.disabled = self.current_page == 0
            elif item.custom_id == "next":
                item.disabled = self.current_page == self.total_pages - 1

    @discord.ui.button(label="◀️ Previous", style=discord.ButtonStyle.secondary, custom_id="prev")
    async def previous_button(self, interaction: discord.Interaction, button: Button):
        """Handle previous page button click"""
        if self.current_page > 0:
            self.current_page -= 1
            self.update_buttons()
            await interaction.response.edit_message(embed=self.embeds[self.current_page], view=self)
        else:
            await interaction.response.defer()

    @discord.ui.button(label="▶️ Next", style=discord.ButtonStyle.primary, custom_id="next")
    async def next_button(self, interaction: discord.Interaction, button: Button):
        """Handle next page button click"""
        if self.current_page < self.total_pages - 1:
            self.current_page += 1
            self.update_buttons()
            await interaction.response.edit_message(embed=self.embeds[self.current_page], view=self)
        else:
            await interaction.response.defer()

    async def on_timeout(self):
        """Disable buttons when the view times out"""
        # Remove buttons when the view times out
        for item in self.children:
            if isinstance(item, Button):
                item.disabled = True

        # Try to update the message with disabled buttons
        try:
            if self.message:
                await self.message.edit(view=self)
        except Exception:
            pass
