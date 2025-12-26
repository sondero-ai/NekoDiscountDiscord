from src.utils.logger import logger

class Theme:
    """Theme class for managing UI appearance"""

    def __init__(self, name, colors, emojis, footer_text):
        self.name = name
        self.colors = colors
        self.emojis = emojis
        self.footer_text = footer_text

    def get_color(self, color_type):
        """Get color for specific UI element"""
        return self.colors.get(color_type, self.colors["default"])

    def get_emoji(self, emoji_type):
        """Get emoji for specific UI element"""
        return self.emojis.get(emoji_type, "🎮")

    def get_store_emoji(self, store):
        """Get emoji for specific store"""
        store_emojis = {
            "Steam": "🎯",
            "Epic Games": "🌟",
            "GOG": "🎲"
        }
        return store_emojis.get(store, "🎮")

    def get_footer_text(self):
        """Get footer text"""
        return self.footer_text

# Define themes
THEMES = {
    "colorful": Theme(
        name="colorful",
        colors={
            "primary": (114, 137, 218),  # Discord blue
            "success": (46, 204, 113),   # Green
            "warning": (241, 196, 15),   # Yellow
            "error": (231, 76, 60),      # Red
            "default": (114, 137, 218)   # Discord blue
        },
        emojis={
            "success": "✅",
            "error": "❌",
            "warning": "⚠️",
            "info": "ℹ️",
            "free": "🎁",
            "discount_high": "🔥",
            "discount_medium": "💰",
            "discount_low": "💸",
            "duration": "⏰",
            "price": "💲"
        },
        footer_text="NekoDiscount Bot • Excel cache system • Ver 2.0"
    ),

    "dark": Theme(
        name="dark",
        colors={
            "primary": (47, 49, 54),     # Dark gray
            "success": (87, 242, 135),   # Bright green
            "warning": (250, 166, 26),   # Orange
            "error": (237, 66, 69),      # Bright red
            "default": (47, 49, 54)      # Dark gray
        },
        emojis={
            "success": "✓",
            "error": "✗",
            "warning": "!",
            "info": "i",
            "free": "🎁",
            "discount_high": "🔥",
            "discount_medium": "💰",
            "discount_low": "💸",
            "duration": "⏰",
            "price": "💲"
        },
        footer_text="NekoDiscount Bot • Dark Theme • Ver 2.0"
    ),

    "minimal": Theme(
        name="minimal",
        colors={
            "primary": (255, 255, 255),  # White
            "success": (0, 0, 0),        # Black
            "warning": (128, 128, 128),  # Gray
            "error": (0, 0, 0),          # Black
            "default": (255, 255, 255)   # White
        },
        emojis={
            "success": "✓",
            "error": "✗",
            "warning": "!",
            "info": "i",
            "free": "FREE",
            "discount_high": "HIGH",
            "discount_medium": "MED",
            "discount_low": "LOW",
            "duration": "TIME",
            "price": "$"
        },
        footer_text="NekoDiscount Bot • Minimal Theme • Ver 2.0"
    )
}

# Global theme instance
theme = THEMES["colorful"]

def setup_theme(theme_name):
    """Set up the theme based on name"""
    global theme
    if theme_name in THEMES:
        theme = THEMES[theme_name]
        logger.info(f"Theme set to: {theme_name}")
    else:
        logger.warning(f"Unknown theme: {theme_name}, using default")
        theme = THEMES["colorful"]

def get_theme(theme_name):
    """Get theme configuration"""
    return THEMES.get(theme_name, THEMES["colorful"])
