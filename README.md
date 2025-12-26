# Neko Discount Discord Bot

<div align="center">
  <img src="https://i.imgur.com/5zGiLJV.png" width="150" alt="Neko Discount Bot Logo"/>
  <br>
  <img src="https://i.imgur.com/YaQVxp7.png" width="500" alt="Neko Discount Banner"/>
  <br>
  <a href="https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&scope=bot&permissions=274878220352"><img src="https://img.shields.io/badge/Invite%20Bot-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="https://github.com/sondero-ai/NekoDiscountDiscord"><img src="https://img.shields.io/badge/GitHub-Repository-181717?style=for-the-badge&logo=github&logoColor=white"/></a>
  <br>
  <em>The #1 Game Discount Assistant for Discord</em>
</div>

---

## 🐱 About Neko Discount Bot

Neko Discount is your friendly Discord bot that helps gamers find the best deals across multiple gaming platforms. Named after "Neko" (cat in Japanese), this bot is quick, smart, and always on the hunt for the best game discounts. Whether you're looking for free games, tracking specific titles on your wishlist, or want to stay updated on the biggest discounts, Neko Discount has got you covered!

---

## ✨ Features

- **Real-time Game Promo Scanning**: Find the best deals from Steam, Epic Games, GOG, and more
- **Free Game Alerts**: Never miss a free game giveaway
- **Wishlist Notifications**: Get notified when your wishlist games are on sale
- **Feedback System**: Send feedback directly to the bot developers
- **Leaderboard & Stats**: Compete with friends for the best promo hunter
- **Multi-language Support**: English & Indonesian, per-user preference
- **Daily Promo Updates**: Scheduled updates to your Discord channel
- **Advanced Filtering**: Filter by store, genre, region, and more
- **Webhook Integration**: Send big deal alerts to external Discord servers
- **Modern UI**: Beautiful, paginated embeds and responsive design
- **Privacy First**: Full privacy controls and data deletion
- **Excel Caching**: Efficient data caching for quick responses
- **User Preferences**: Customizable settings for each user

---

## 🛠️ Setup & Configuration

### 1. Clone the repository
```bash
git clone https://github.com/sondero-ai/NekoDiscountDiscord.git
cd NekoDiscountDiscord
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Mendapatkan Discord Bot Token

1. Buka [Discord Developer Portal](https://discord.com/developers/applications)
2. Login dengan akun Discord kamu
3. Klik **"New Application"** di pojok kanan atas
4. Beri nama aplikasi (contoh: "Neko Discount Bot"), lalu klik **Create**
5. Di sidebar kiri, klik **"Bot"**
6. Klik **"Reset Token"** atau **"Add Bot"** (jika belum ada)
7. Klik **"Copy"** untuk menyalin token

**⚠️ PENTING:**
- Token ini seperti password bot kamu - **JANGAN PERNAH** share ke siapapun!
- Jika token bocor, segera reset di Developer Portal

#### Bot Permissions yang Dibutuhkan
Di halaman **Bot**, aktifkan:
- ✅ **Presence Intent**
- ✅ **Server Members Intent**
- ✅ **Message Content Intent**

#### Invite Bot ke Server
1. Di sidebar, klik **"OAuth2"** → **"URL Generator"**
2. Di **Scopes** (bagian atas), centang:
   - ✅ `bot` (kolom kanan, baris ke-3)
   - ✅ `applications.commands` (kolom tengah, baris ke-8)

3. Setelah centang `bot`, akan muncul **Bot Permissions** di bawah. Centang:

   **General Permissions (kolom kiri):**
   - ✅ `View Channels`

   **Text Permissions (kolom tengah):**
   - ✅ `Send Messages`
   - ✅ `Send Messages in Threads`
   - ✅ `Embed Links`
   - ✅ `Attach Files`
   - ✅ `Read Message History`
   - ✅ `Add Reactions`
   - ✅ `Use Slash Commands`

   **Voice Permissions:** Tidak perlu centang apapun

4. Scroll ke bawah, copy **Generated URL** dan buka di browser untuk invite bot ke server

### 4. Configure your environment variables
Create a `.env` file in the root directory and add your Discord bot token:
```env
DISCORD_TOKEN=your-bot-token-here
```
**Never commit your bot token to public repositories!**

### 4. Configure the bot settings
- Copy `config.example.json` to `config.json`:
  ```bash
  cp config.example.json config.json
  ```
- Edit `config.json` to match your needs. Example:
  ```json
  {
    "CHANNEL_ID": [],
    "MIN_DISCOUNT": 50,
    "SCAN_LIMIT": 100,
    "CACHE_TTL": 3600,
    "CACHE_CLEANUP_DAYS": 7,
    "UI_THEME": "colorful",
    "DEBUG_MODE": false,
    "DEBUG_INTERVAL": 300,
    "AUTO_PROMO_TIME": "09:00",
    "DEFAULT_REGION": "id",
    "ADMIN_CHANNEL_ID": null,
    "VERSION": "1.2.0",
    "LOG_LEVEL": "INFO",
    "RATE_LIMIT": {
      "GLOBAL_REQUESTS_PER_MINUTE": 30,
      "USER_REQUESTS_PER_MINUTE": 10,
      "COMMAND_COOLDOWN_SECONDS": 3
    },
    "USER_LANGUAGES": {}
  }
  ```

#### Config Field Explanations
- **CHANNEL_ID**: List of channel IDs for notifications (can be empty).
- **MIN_DISCOUNT**: Minimum discount percentage to show in deals.
- **SCAN_LIMIT**: Maximum number of results per store.
- **CACHE_TTL**: Time-to-live for cache in seconds (default: 3600 = 1 hour).
- **CACHE_CLEANUP_DAYS**: Days before old cache is cleaned up.
- **UI_THEME**: Embed theme, e.g. `"colorful"`, `"dark"`, `"minimal"`.
- **DEBUG_MODE**: Set to `true` for debug logging.
- **DEBUG_INTERVAL**: Interval for debug tasks (in seconds).
- **AUTO_PROMO_TIME**: Time for daily promo updates (format `"HH:MM"`).
- **DEFAULT_REGION**: Default region for new users, e.g. `"id"`, `"us"`.
- **ADMIN_CHANNEL_ID**: Channel ID for admin logs/feedback (can be `null`).
- **VERSION**: Bot version (for internal tracking).
- **LOG_LEVEL**: Logging level, e.g. `"INFO"`, `"DEBUG"`.
- **RATE_LIMIT**: Rate limit settings for commands and requests.
- **USER_LANGUAGES**: (Optional) User language preferences, managed automatically.

### 5. Run the bot
```bash
python main.py
```

---

## 🚀 Deployment (VPS)

### Prerequisites
- VPS dengan Ubuntu/Debian (minimal 1GB RAM)
- Python 3.11+
- PuTTY (SSH client)
- WinSCP (file transfer)

### Step 1: Persiapan VPS

SSH ke VPS menggunakan PuTTY, lalu install dependencies:

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python dan pip
sudo apt install python3 python3-pip python3-venv -y

# Install screen (untuk menjalankan bot di background)
sudo apt install screen -y

# Buat folder untuk bot
mkdir -p ~/neko-discount
cd ~/neko-discount
```

### Step 2: Upload Files via WinSCP

1. Buka WinSCP dan connect ke VPS
2. Navigate ke folder `~/neko-discount`
3. Upload semua file project **kecuali**:
   - `venv/` (virtual environment)
   - `__pycache__/` folders
   - `.env` (buat manual di server)
   - `logs/` (akan dibuat otomatis)
   - `.hypothesis/` dan `.pytest_cache/`

### Step 3: Setup Environment

Kembali ke PuTTY:

```bash
cd ~/neko-discount

# Buat virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Buat file .env
nano .env
```

Isi file `.env`:
```env
DISCORD_TOKEN=your-bot-token-here
```

Tekan `Ctrl+X`, lalu `Y`, lalu `Enter` untuk save.

### Step 4: Konfigurasi Bot

```bash
# Copy config example
cp config.example.json config.json

# Edit config sesuai kebutuhan
nano config.json
```

### Step 5: Jalankan Bot

```bash
# Buat screen session baru
screen -S neko-bot

# Aktifkan virtual environment
source venv/bin/activate

# Jalankan bot
python main.py
```

Untuk detach dari screen (bot tetap jalan di background):
- Tekan `Ctrl+A`, lalu `D`

### Step 6: Manage Bot

```bash
# Lihat daftar screen sessions
screen -ls

# Attach kembali ke session
screen -r neko-bot

# Stop bot (dalam screen session)
Ctrl+C

# Kill screen session
screen -X -S neko-bot quit
```

### Auto-restart dengan Systemd (Opsional)

Buat service file:
```bash
sudo nano /etc/systemd/system/neko-bot.service
```

Isi dengan:
```ini
[Unit]
Description=Neko Discount Discord Bot
After=network.target

[Service]
Type=simple
User=YOUR_USERNAME
WorkingDirectory=/home/YOUR_USERNAME/neko-discount
ExecStart=/home/YOUR_USERNAME/neko-discount/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Ganti `YOUR_USERNAME` dengan username VPS kamu.

```bash
# Reload systemd
sudo systemctl daemon-reload

# Enable auto-start on boot
sudo systemctl enable neko-bot

# Start service
sudo systemctl start neko-bot

# Cek status
sudo systemctl status neko-bot

# Lihat logs
sudo journalctl -u neko-bot -f
```

### Update Bot

1. Upload file baru via WinSCP
2. Restart bot:
```bash
# Jika pakai screen
screen -r neko-bot
# Ctrl+C untuk stop, lalu python main.py

# Jika pakai systemd
sudo systemctl restart neko-bot
```

---

## 🤖 Command List

| **Category**     | **Command**                    | **Description**                              |
|------------------|--------------------------------|----------------------------------------------|
| **Deals**        | `/cek [limit]`                 | Check latest deals across all platforms      |
|                  | `/diskon [percentage] [limit]` | Find games with big discounts                |
|                  | `/gratis [limit]`              | Find games that are currently free           |
| **Stores**       | `/steam [limit]`               | Show Steam deals                             |
|                  | `/epic [limit]`                | Show Epic Games Store deals                  |
|                  | `/gog [limit]`                 | Show GOG deals                               |
| **Filtering**    | `/filtergenre [genre] [limit]` | Filter deals by game genre                   |
| **Wishlist**     | `/wishlist`                    | View your game wishlist                      |
|                  | `/addgame [game_name]`         | Add game to wishlist                         |
|                  | `/removegame [game_name]`      | Remove game from wishlist                    |
|                  | `/clearwishlist`               | Clear entire wishlist                        |
| **Settings**     | `/setregion [region]`          | Set your price region (us/id/etc)            |
|                  | `/language [lang]`             | Set language (en/id)                         |
|                  | `/settheme [theme]`            | Set UI theme (colorful/minimal/dark)         |
|                  | `/setscan [limit]`             | Set scan limit for deals                     |
|                  | `/setdiscount [percentage]`    | Set minimum discount percentage              |
| **Notifications**| `/subscribe [type]`            | Subscribe to personal notifications           |
|                  | `/unsubscribe [type]`          | Unsubscribe from personal notifications      |
|                  | `/notification_status`         | Check your notification settings             |
|                  | `/channel_subscribe`           | Subscribe a channel to daily updates         |
|                  | `/channel_unsubscribe`         | Unsubscribe a channel from daily updates     |
| **Admin**        | `/status`                      | View bot status (admin)                      |
|                  | `/stats`                       | View usage statistics (admin)                |
|                  | `/scan [region]`               | Manually trigger a deals scan (admin)        |
| **Webhook**      | `/webhook_add`                 | Add a Discord webhook (admin)                |
|                  | `/webhook_remove`              | Remove a webhook (admin)                     |
|                  | `/webhook_list`                | List registered webhooks (admin)             |
|                  | `/webhook_test`                | Test a webhook (admin)                       |
| **Info**         | `/help`                        | Show help and command list                   |
|                  | `/about`                       | About the bot                                |
|                  | `/ping`                        | Check bot latency                            |
| **Privacy**      | `/privacy`                     | View privacy policy                          |
|                  | `/remove_my_data`              | Delete your personal data                    |
| **Feedback**     | `/feedback [message]`          | Send feedback or bug report                  |

---

## 🌍 Supported Platforms
- **Steam**
- **Epic Games**
- **GOG**
- **Origin**
- **Uplay**

---

## 💡 Tips
- Use `/cek` daily to catch the latest deals
- Add games to your wishlist for instant discount alerts
- Set your preferred language with `/language [en/id]`
- Use `/subscribe` for personal notifications about free games, wishlist discounts, and all-time low prices
- Use `/channel_subscribe` to get daily updates in your channel for all users
- Admins: Use webhooks for big deal notifications
- Use `/feedback` to send suggestions or report bugs to the developers

---

## 📂 Project Structure

```
NekoDiscountDiscord/
├── main.py                    # Main bot entry point
├── config.json                # Bot configuration
├── requirements.txt           # Python dependencies
├── CHANGELOG.md               # Version history and changes
│
├── src/
│   ├── api/                   # External API client wrappers
│   │   ├── __init__.py
│   │   ├── base_client.py     # Base client with retry logic
│   │   ├── steam_client.py    # Steam Store & SteamSpy API
│   │   ├── epic_client.py     # Epic Games Store API
│   │   └── gog_client.py      # GOG Store API
│   │
│   ├── commands/              # Discord slash commands
│   │   ├── __init__.py
│   │   ├── deal_commands.py   # /cek, /diskon commands
│   │   ├── free_games.py      # /gratis command
│   │   ├── store_commands.py  # /steam, /epic, /gog commands
│   │   ├── genre_commands.py  # /filtergenre command
│   │   ├── wishlist_commands.py # Wishlist management
│   │   ├── settings_commands.py # User settings
│   │   ├── notification_commands.py # Notification subscriptions
│   │   ├── help_command.py    # /help command
│   │   ├── about.py           # /about command
│   │   └── ...
│   │
│   ├── constants/             # Centralized constant values
│   │   ├── __init__.py
│   │   ├── api_endpoints.py   # All API URLs and configs
│   │   ├── colors.py          # Discord embed colors
│   │   ├── emojis.py          # Emoji definitions
│   │   └── defaults.py        # Default configuration values
│   │
│   ├── locales/               # Multi-language support
│   │   ├── __init__.py        # get_message() function
│   │   ├── en.py              # English messages
│   │   └── id.py              # Indonesian messages
│   │
│   ├── models/                # Data models with type hints
│   │   ├── __init__.py
│   │   ├── deal.py            # Deal dataclass
│   │   └── wishlist_item.py   # WishlistItem dataclass
│   │
│   ├── services/              # Core business logic
│   │   ├── __init__.py
│   │   ├── fetch_deals.py     # Deal fetching orchestration
│   │   ├── fetch_free_games.py # Free games fetching
│   │   ├── wishlist.py        # Wishlist management
│   │   ├── notification_service.py # Notification handling
│   │   ├── scheduler.py       # Scheduled tasks
│   │   └── ...
│   │
│   ├── ui/                    # UI components
│   │   ├── __init__.py
│   │   └── pagination.py      # Paginated embeds
│   │
│   └── utils/                 # Utility modules
│       ├── __init__.py
│       ├── config_manager.py  # Configuration management
│       ├── embed_styles.py    # Discord embed styling
│       ├── excel_cache.py     # Excel-based caching
│       ├── language_manager.py # Language preferences
│       ├── logger.py          # Logging setup
│       ├── rate_limiter.py    # Rate limiting
│       └── ...
│
├── tests/                     # Test suite
│   ├── conftest.py            # Pytest fixtures
│   ├── test_locales.py        # Locale tests
│   ├── test_models.py         # Model tests
│   ├── test_rate_limiter.py   # Rate limiter tests
│   └── ...
│
├── data/                      # Data storage
│   └── user_settings.json     # User preferences
│
└── logs/                      # Log files
    └── bot.log
```

### Module Documentation

#### `src/constants/` - Centralized Constants
All hardcoded values are centralized here for easy maintenance:
- **api_endpoints.py**: API URLs for Steam, Epic, GOG with helper methods
- **colors.py**: `EmbedColors` class with `get_store_color()` method
- **emojis.py**: `Emojis` class with `get_store_emoji()` method
- **defaults.py**: `DefaultConfig` dataclass with all default values

#### `src/locales/` - Localization
Multi-language support with string interpolation:
```python
from src.locales import get_message

# Get message in user's language
msg = get_message("success.game_added", lang="id", game_name="Cyberpunk 2077")
# Output: "Game **Cyberpunk 2077** berhasil ditambahkan ke wishlist!"
```

#### `src/models/` - Data Models
Type-safe data models with serialization:
```python
from src.models import Deal, WishlistItem

# Create a deal
deal = Deal(title="Game", store="Steam", price="$9.99", discount_percent=50)

# Serialize/deserialize
data = deal.to_dict()
deal_copy = Deal.from_dict(data)
```

#### `src/api/` - API Clients
Dedicated API clients with retry logic:
```python
from src.api import SteamClient, EpicClient, GogClient

steam = SteamClient()
deals = await steam.fetch_deals(region="us", limit=20)
```

---

## 📞 Contact & Support

If you need help with Neko Discount bot or have suggestions:

- Use the `/feedback` command in Discord
- Open an issue on GitHub
- Join our support server: [Discord Invite Link]

---

## 🛡️ License
MIT License

© 2025 Neko Discount Bot Team
