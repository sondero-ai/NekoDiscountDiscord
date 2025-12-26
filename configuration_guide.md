# NekoDiscount Bot Configuration Guide

This guide explains how to properly configure your NekoDiscount bot using both the config.json and .env files.

## Understanding the Configuration Files

The bot uses two main configuration files:

1. **config.json** - For general settings that can be modified without restarting the bot
2. **.env** - For sensitive data like tokens and critical settings

## Setting Up the .env File

Create or edit your `.env` file with the following settings:

```
DISCORD_TOKEN=your-bot-token-here
EXCEL_CACHE_FILE=cache_data.xlsx
SCAN_LIMIT=100
MIN_DISCOUNT=50
DEFAULT_REGION=id
DEBUG_MODE=false
```

### Important .env Settings

- `DISCORD_TOKEN`: Your Discord bot token (keep this secret!)
- `EXCEL_CACHE_FILE`: Path to Excel cache file (default: cache_data.xlsx)
- `SCAN_LIMIT`: Maximum number of games to scan per store
- `MIN_DISCOUNT`: Minimum discount percentage to consider (default: 50)
- `DEFAULT_REGION`: Default region code for game prices (e.g., id, us, etc.)
- `DEBUG_MODE`: Enable or disable debug mode

## Setting Up config.json

The `config.json` file contains additional settings:

```json
{
  "CHANNEL_ID": ["channel-id-for-notifications"],
  "MIN_DISCOUNT": 50,
  "SCAN_LIMIT": 100,
  "CACHE_TTL": 3600,
  "CACHE_CLEANUP_DAYS": 7,
  "UI_THEME": "colorful",
  "DEBUG_MODE": false,
  "DEBUG_INTERVAL": 300,
  "AUTO_PROMO_TIME": "09:00",
  "DEFAULT_REGION": "id"
}
```

### Important config.json Settings

- `CHANNEL_ID`: Array of Discord channel IDs where automatic notifications will be sent
- `CACHE_TTL`: How long to keep cache entries (in seconds, default: 3600 = 1 hour)
- `CACHE_CLEANUP_DAYS`: Number of days after which old cache entries are deleted (default: 7)
- `UI_THEME`: UI theme to use (options: "colorful", "minimal", "dark")
- `AUTO_PROMO_TIME`: Time for daily automatic promo notifications (24-hour format)
- `DEBUG_INTERVAL`: Interval for debug checks in seconds (if DEBUG_MODE is true)

## Troubleshooting

If you're having issues with your configuration:

1. Make sure both files exist and have the correct format
2. Check that your Discord token is valid
3. Ensure CHANNEL_ID contains valid Discord channel IDs
4. Restart the bot after making changes to the .env file
5. The config.json can be updated without restarting the bot

## Updating Your Configuration

To update your configuration:

1. Edit the `.env` file for sensitive settings
2. Edit the `config.json` file for general settings
3. Run the `/reload_config` command to apply changes from config.json without restarting
4. Restart the bot if you changed the .env file

## Important Note

Never share your DISCORD_TOKEN with anyone or commit it to public repositories! 