"""
English language messages for Neko Discount Discord Bot.

All user-facing messages are centralized here for easy maintenance
and consistency. Messages support string interpolation using {placeholder} syntax.
"""

MESSAGES = {
    # ============================================
    # SUCCESS MESSAGES
    # ============================================
    "success.game_added": "Game **{game_name}** has been added to your wishlist!",
    "success.game_removed": "Game **{game_name}** has been removed from your wishlist!",
    "success.wishlist_cleared": "Your wishlist has been cleared.",
    "success.region_set": "Your region has been set to **{region}** ({currency})",
    "success.language_set": "Your language has been set to **English** 🇺🇸",
    "success.theme_changed": "UI theme has been changed to **{theme}**",
    "success.discount_set": "Minimum discount has been set to **{percent}%**",
    "success.scan_limit_set": "Scan limit has been set to **{limit}** results per store",
    "success.subscribed": "You will receive notifications for {notification_type} in this channel.",
    "success.unsubscribed": "You have unsubscribed from {notification_type}.",
    "success.config_reloaded": "Configuration has been reloaded successfully",
    "success.feedback_sent": "Your feedback has been sent to the developers. Thank you!",
    # ============================================
    # ERROR MESSAGES
    # ============================================
    "error.generic": "An error occurred while processing your request.",
    "error.game_not_found": "Game **{game_name}** was not found in your wishlist.",
    "error.wishlist_full": "Your wishlist is full (max {max_size} games).",
    "error.game_exists": "Game **{game_name}** is already in your wishlist.",
    "error.invalid_region": "Invalid region code. Available regions: {regions}",
    "error.invalid_language": "Invalid language code. Available languages: {languages}",
    "error.invalid_theme": "Invalid theme. Available themes: {themes}",
    "error.invalid_discount": "Percentage must be between 1 and 100.",
    "error.invalid_scan_limit": "Limit must be between 1 and 100.",
    "error.no_permission": "You don't have permission to use this command.",
    "error.rate_limited": "Please wait **{wait_time}** before using this command again.",
    "error.timeout": "Request timed out. The server is busy, please try again later.",
    "error.fetch_failed": "An error occurred while fetching deal data. Please try again later.",
    "error.service_unavailable": "Notification service is not ready. Please try again later.",
    "error.game_name_too_short": "Game name must be at least 2 characters.",
    "error.game_name_too_long": "Game name is too long. Maximum 100 characters.",
    "error.config_not_found": "Configuration file not found!",
    "error.config_invalid": "Configuration file format is invalid! Please check the JSON.",
    "error.command_not_found": "Command `/{command}` not found. Type `/help` to see available commands.",
    # ============================================
    # INFO MESSAGES
    # ============================================
    "info.wishlist_empty": "Your wishlist is empty. Add games with `/addgame <game_name>`",
    "info.no_deals_found": "No deals found. Try again later or check your region.",
    "info.fetching_deals": "**Fetching latest game deals...**\n> Please wait...",
    "info.no_free_games": "No free games found at the moment.",
    "info.not_subscribed": "You are not subscribed to any notifications.",
    "info.cache_cleared": "Cache has been cleared. Your next search will fetch fresh data.",
    "info.no_feedback": "No feedback has been submitted yet.",
    # ============================================
    # WARNING MESSAGES
    # ============================================
    "warning.wishlist_empty": "Your wishlist is already empty.",
    "warning.confirm_clear": "Are you sure you want to delete all {count} games from your wishlist?",
    "warning.action_irreversible": "This action cannot be undone!",
    "warning.cancelled": "Action has been cancelled.",
    # ============================================
    # EMBED TITLES
    # ============================================
    "embed.deals_title": "Latest Game Deals",
    "embed.wishlist_title": "Your Wishlist",
    "embed.help_title": "NekoDiscount Bot - Command Guide",
    "embed.error_title": "Error",
    "embed.success_title": "Success",
    "embed.warning_title": "Warning",
    "embed.info_title": "Information",
    "embed.settings_title": "Settings",
    "embed.notification_title": "Notification Status",
    "embed.feedback_title": "Feedback",
    "embed.about_title": "About NekoDiscount Bot",
    "embed.free_games_title": "New Free Games Available!",
    "embed.wishlist_discount_title": "Discount on Your Wishlist Game!",
    "embed.all_time_low_title": "All-Time Low Price!",
    "embed.confirm_clear_title": "Confirm Deletion",
    "embed.stats_title": "Statistics",
    # ============================================
    # EMBED DESCRIPTIONS
    # ============================================
    "embed.deals_found": "Found **{count}** game deals!",
    "embed.deals_found_one": "Found **1** game deal!",
    "embed.free_section": "Free Games",
    "embed.discount_section": "Discounted Deals",
    "embed.daily_title": "Daily Game Deals Update",
    "embed.daily_desc": "Today's best deals, ranked by tier and discount.",
    "embed.wishlist_count": "Here are the {count} games in your wishlist:",
    "embed.free_games_desc": "There are **{count}** new free games you can claim now:",
    "embed.wishlist_discount_desc": "Hey! A game in your wishlist is on sale!",
    "embed.all_time_low_desc": "This game has reached its all-time lowest price:",
    "embed.help_welcome": "Welcome to NekoDiscount Bot! Here are the available commands, grouped by category for easy use.",
    "embed.notification_desc": "Your current notification subscription status:",
    # ============================================
    # EMBED FIELD LABELS
    # ============================================
    "field.price": "Price",
    "field.store": "Store",
    "field.genre": "Genre",
    "field.duration": "Duration",
    "field.free_until": "Free until {date}",
    "field.promo_until": "Deal ends {date}",
    "field.status": "Status",
    "field.added_at": "Added",
    "field.last_checked": "Last Checked",
    "field.region": "Region",
    "field.original_price": "Original Price",
    "field.current_price": "Current Price",
    "field.previous_lowest": "Previous Lowest",
    "field.notification_channel": "Notification Channel",
    "field.notification_types": "Notification Types",
    "field.manage_notifications": "Manage Notifications",
    "field.statistics": "Statistics",
    "field.free_games_count": "{count} free games",
    "field.free_games_count_one": "1 free game",
    "field.discounted_games_count": "{count} discounted games",
    "field.discounted_games_count_one": "1 discounted game",
    "field.free": "Free",
    "field.tiers": "Tier spread",
    "field.example": "Example",
    "field.usage": "Usage",
    "field.parameters": "Parameters",
    "field.notes": "Notes",
    "field.info": "Info",
    "field.tier": "Tier",
    "field.reviews": "reviews",
    # ============================================
    # EMBED FOOTERS
    # ============================================
    "footer.deals": "Page {page}/{total} • Region: {region}",
    "footer.wishlist": "You will receive Discord notifications when games in your wishlist are on sale!",
    "footer.help": "Type /help [command] to see detailed information about a specific command.",
    "footer.notification_free": "Free Games Notification • Use /unsubscribe to stop",
    "footer.notification_wishlist": "Wishlist Notification • Use /unsubscribe to stop",
    "footer.notification_all_time_low": "All-Time Low Notification • Use /unsubscribe to stop",
    "footer.settings_saved": "Server settings saved",
    "footer.language_set": "All bot messages will now be displayed in English",
    "footer.currency_format": "Game prices will be displayed in this format",
    "footer.last_updated": "Last updated • Page {page}/{total}",
    "footer.deals_summary": "Last updated • {count} deals • Region: {region}",
    "footer.daily_more": "...and {count} more deals",
    "footer.daily_region": "Region: {region}",
    "footer.daily_hint": "Run /cek for the full list",
    "footer.bot_tagline": "NekoDiscount Bot • Saving is a Lifestyle",
    # ============================================
    # BUTTON LABELS
    # ============================================
    "button.confirm": "Confirm",
    "button.cancel": "Cancel",
    "button.next": "Next",
    "button.previous": "Previous",
    "button.first": "First",
    "button.last": "Last",
    # ============================================
    # NOTIFICATION TYPES
    # ============================================
    "notification.type.free": "new free games",
    "notification.type.wishlist": "discounts on wishlist games",
    "notification.type.all_time_low": "all-time low prices",
    "notification.type.all": "all notification types",
    # ============================================
    # COMMAND CATEGORIES
    # ============================================
    "category.deals": "Game Deals",
    "category.store_filter": "Store Filter",
    "category.wishlist": "Wishlist",
    "category.settings": "Settings",
    "category.notifications": "Notifications",
    "category.info": "Information & Help",
    # ============================================
    # COMMAND DESCRIPTIONS
    # ============================================
    "cmd.cek": "Display latest game deals from all platforms",
    "cmd.diskon": "Display games with big discounts",
    "cmd.gratis": "Display currently free games",
    "cmd.steam": "Display deals on Steam platform",
    "cmd.epic": "Display deals on Epic Games Store",
    "cmd.gog": "Display deals on GOG platform",
    "cmd.filtergenre": "Search deals by game genre",
    "cmd.wishlist": "View your wishlist",
    "cmd.addgame": "Add a game to your wishlist",
    "cmd.removegame": "Remove a game from your wishlist",
    "cmd.clearwishlist": "Clear all games from your wishlist",
    "cmd.setregion": "Change price region (us/id/jp/etc)",
    "cmd.language": "Change bot language (en/id)",
    "cmd.setscan": "Change scan result limit",
    "cmd.setdiscount": "Change minimum discount percentage",
    "cmd.settheme": "Change UI theme (colorful/minimal/dark)",
    "cmd.subscribe": "Subscribe to personal notifications",
    "cmd.unsubscribe": "Unsubscribe from personal notifications",
    "cmd.notification_status": "Check your notification subscription status",
    "cmd.channel_subscribe": "Subscribe channel to daily deal updates",
    "cmd.channel_unsubscribe": "Unsubscribe channel from daily updates",
    "cmd.help": "Display command guide",
    "cmd.about": "Display bot information",
    "cmd.ping": "Check bot response and latency",
    "cmd.stats": "Display usage statistics",
    "cmd.feedback": "Send feedback or bug report to developers",
    "cmd.privacy": "Privacy policy information",
    "cmd.remove_my_data": "Delete all your personal data from the bot",
    # ============================================
    # MISC MESSAGES
    # ============================================
    "misc.never_checked": "Never checked",
    "misc.unknown": "Unknown",
    "misc.no_info": "No info available",
    "misc.limited_time": "Limited time",
    "misc.all_time_low_badge": "**[All-Time Low!]**",
    "misc.how_to_use": "How to Use",
    "misc.how_to_use_help": "Type `/help [command]` to see detailed information about a specific command.\nExample: `/help cek`",
}
