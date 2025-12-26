"""
Fetch game deals from multiple stores.

This module provides functions to fetch deals from Steam, Epic Games, and GOG stores.
"""
import aiohttp
import re
from src.utils.logger import logger
from src.utils.excel_cache import ExcelCache

# Import constants
from src.constants.api_endpoints import (
    SteamAPI, SteamSpyAPI, EpicAPI, GogAPI,
    API_TIMEOUT_SECONDS, DEFAULT_THUMBNAIL_URL
)
from src.constants.emojis import Emojis
from src.constants.colors import EmbedColors
from src.constants.defaults import DEFAULTS

# Import Deal model

# Initialize Excel cache
excel_cache = ExcelCache()


def sanitize_cache_key(key):
    """Sanitize cache key to be safe for Excel sheet names"""
    # Replace invalid characters with underscores
    key = re.sub(r'[:\\/*?\[\]]', '_', key)
    # Ensure key is not too long for Excel sheet name (max 31 chars)
    if len(key) > 30:
        key = key[:30]
    return key


async def fetch_deals(region="us", store_filter=None, genre_filter=None, steam_endpoint=None, limit=20, channel=None, cache_key=None, search_term=None, discount_filter=None):
    """
    Fetch game deals from multiple stores with caching support

    Args:
        region: Region code for pricing (default: "us")
        store_filter: Filter by store name (steam, epic, gog)
        genre_filter: Filter by genre
        steam_endpoint: Specific Steam endpoint to use
        limit: Maximum number of deals to return
        channel: Discord channel for progress updates
        cache_key: Key for caching results
        search_term: Search term to filter deals
        discount_filter: Minimum discount percentage

    Returns:
        List of deal dictionaries
    """
    try:
        # Sanitize cache key if provided
        if cache_key:
            original_key = cache_key
            cache_key = sanitize_cache_key(cache_key)
            if original_key != cache_key:
                logger.info(f"Cache key sanitized from '{original_key}' to '{cache_key}'")

            # Check cache first
            cached_data = excel_cache.get_data(cache_key)
            if cached_data:
                logger.info(f"✅ Retrieved {len(cached_data)} deals from cache with key '{cache_key}'")
                return cached_data

        # Initialize deals list
        all_deals = []

        # Fetch from each store based on filters
        logger.info(f"🔍 Fetching deals for region: {region}, store_filter: {store_filter}, genre_filter: {genre_filter}, limit: {limit}")

        if not store_filter or store_filter.lower() == "steam":
            logger.info("🔍 Fetching deals from Steam...")
            steam_deals = await fetch_steam_deals(region, steam_endpoint, limit)
            logger.info(f"✅ Fetched {len(steam_deals)} deals from Steam")
            all_deals.extend(steam_deals)

        if not store_filter or store_filter.lower() == "epic":
            logger.info("🔍 Fetching deals from Epic Games...")
            epic_deals = await fetch_epic_deals(region, limit)
            logger.info(f"✅ Fetched {len(epic_deals)} deals from Epic Games")
            all_deals.extend(epic_deals)

        if not store_filter or store_filter.lower() == "gog":
            logger.info("🔍 Fetching deals from GOG...")
            gog_deals = await fetch_gog_deals(region, limit)
            logger.info(f"✅ Fetched {len(gog_deals)} deals from GOG")
            all_deals.extend(gog_deals)

        logger.info(f"✅ Total deals fetched from all stores: {len(all_deals)}")

        # Apply genre filter if specified
        if genre_filter:
            all_deals = _apply_genre_filter(all_deals, genre_filter)

        # Apply search term filter if specified
        if search_term:
            search_term_lower = search_term.lower()
            filtered_deals = [
                deal for deal in all_deals
                if search_term_lower in deal.get("title", "").lower()
            ]
            logger.info(f"🔍 Applied search term filter '{search_term}': {len(filtered_deals)}/{len(all_deals)} deals match")
            all_deals = filtered_deals

        # Apply discount filter if specified
        if discount_filter:
            filtered_deals = [
                deal for deal in all_deals
                if deal.get("discount_percent", 0) >= discount_filter
            ]
            logger.info(f"🔍 Applied discount filter {discount_filter}%: {len(filtered_deals)}/{len(all_deals)} deals match")
            all_deals = filtered_deals

        # Ensure all deals have required fields
        for deal in all_deals:
            # Ensure thumbnail exists
            if not deal.get("thumbnail"):
                deal["thumbnail"] = DEFAULT_THUMBNAIL_URL

            # Add store icon using constants
            deal["store_icon"] = Emojis.get_store_emoji(deal.get("store", ""))

            # Add color based on store using constants
            deal["store_color"] = EmbedColors.get_store_color_list(deal.get("store", ""))

            # Add discount percentage
            deal["discount_percent"] = get_discount_percentage(deal.get("price", ""))

            # Add duration if available
            if not deal.get("duration"):
                deal["duration"] = "Tidak ada info"

        # Sort deals by discount percentage
        all_deals.sort(key=lambda x: x.get("discount_percent", 0), reverse=True)

        # Count deals by store for logging
        store_counts = {}
        for deal in all_deals:
            store = deal.get("store", "Unknown")
            store_counts[store] = store_counts.get(store, 0) + 1

        logger.info(f"📊 Deals by store: {store_counts}")

        # Limit results
        if limit and len(all_deals) > limit:
            logger.info(f"⚙️ Limiting results from {len(all_deals)} to {limit}")
            all_deals = all_deals[:limit]

        # Cache the results
        if cache_key and all_deals:
            excel_cache.save_data(cache_key, all_deals)
            logger.info(f"💾 Cached {len(all_deals)} deals with key '{cache_key}'")

        return all_deals

    except Exception as e:
        logger.error(f"❌ Error fetching deals: {e}")
        return []


def _apply_genre_filter(all_deals, genre_filter):
    """Apply genre filter to deals list."""
    # Case-insensitive search
    genre_filter_lower = genre_filter.lower()

    # Pre-process all deals to ensure they have genre info
    for deal in all_deals:
        # If genres field is empty or Unknown, try to extract from title
        if not deal.get("genres") or deal.get("genres") == "Unknown":
            # Common genres to look for in titles
            common_genres = [
                "Action", "Adventure", "RPG", "Strategy", "Simulation",
                "Sports", "Racing", "Puzzle", "Platformer", "Shooter",
                "Horror", "Survival", "Open World", "Indie", "MMO",
                "Fighting", "Casual", "Stealth", "Battle Royale", "MOBA",
                "Roguelike", "Roguelite", "FPS", "TPS", "Retro", "2D", "3D",
                "VR", "Card", "Board", "Tactical", "Builder", "Management",
                "City Builder", "Tower Defense", "Turn-Based"
            ]

            # Check if title contains any common genre
            title = deal.get("title", "").lower()
            found_genres = []
            for genre in common_genres:
                if genre.lower() in title:
                    found_genres.append(genre)

            if found_genres:
                deal["genres"] = ", ".join(found_genres)
                logger.info(f"Genre extracted from title '{deal['title']}': {deal['genres']}")

    # First check exact matches in genre field
    filtered_deals = [
        deal for deal in all_deals
        if deal.get("genres") and genre_filter_lower in deal.get("genres", "").lower()
    ]

    # If not enough results, also check for partial matches in genre field
    if len(filtered_deals) < 5:
        # Split genre filter into words for more flexible matching
        genre_keywords = genre_filter_lower.split()

        # Check each keyword separately
        for keyword in genre_keywords:
            if len(keyword) >= 3:  # Only use keywords of sufficient length
                partial_matches = [
                    deal for deal in all_deals
                    if deal.get("genres") and keyword in deal.get("genres", "").lower()
                    and deal not in filtered_deals
                ]
                filtered_deals.extend(partial_matches)

                # If we have enough results, stop adding more
                if len(filtered_deals) >= 10:
                    break

    # If still not enough results, also check the title as a fallback
    if len(filtered_deals) < 5:
        title_matches = [
            deal for deal in all_deals
            if genre_filter_lower in deal.get("title", "").lower()
            and deal not in filtered_deals
        ]
        filtered_deals.extend(title_matches)

    # If no results at all, use a more relaxed approach with partial matching on title
    if not filtered_deals:
        # Split genre filter into words for more flexible matching
        genre_keywords = genre_filter_lower.split()

        # Check each keyword separately in title
        for keyword in genre_keywords:
            if len(keyword) >= 3:  # Only use keywords of sufficient length
                partial_matches = [
                    deal for deal in all_deals
                    if keyword in deal.get("title", "").lower()
                    and deal not in filtered_deals
                ]
                filtered_deals.extend(partial_matches)

    logger.info(f"🔍 Applied genre filter '{genre_filter}': {len(filtered_deals)}/{len(all_deals)} deals match")
    return filtered_deals


def get_discount_percentage(price_text):
    """Extract discount percentage from price text"""
    try:
        if not price_text or price_text == "":
            return 0

        if "free" in str(price_text).lower() or "gratis" in str(price_text).lower():
            return 100

        if "diskon" in str(price_text).lower():
            # Extract percentage from "Diskon XX% - $YY"
            match = re.search(r'diskon\s+(\d+)%', str(price_text).lower())
            if match:
                return int(match.group(1))

        # Try to extract any percentage in the string
        match = re.search(r'(\d+)%', str(price_text))
        if match:
            return int(match.group(1))

        return 0
    except Exception as e:
        logger.warning(f"⚠️ Error parsing discount percentage from '{price_text}': {e}")
        return 0


def format_price_by_region(price, region, discount_percent=0):
    """
    Format price according to region currency

    Args:
        price: The price value (float or int)
        region: The region code (e.g., 'us', 'id', etc.)
        discount_percent: Optional discount percentage

    Returns:
        Formatted price string with appropriate currency symbol
    """
    try:
        # Convert to float if string with decimal
        if isinstance(price, str):
            price = float(price.replace(',', '.'))

        # Format based on region using constants
        if region.lower() == 'id':
            # Indonesian Rupiah
            idr_price = int(price * DEFAULTS.USD_TO_IDR_RATE)
            if discount_percent > 0:
                return f"Diskon {discount_percent}% - Rp{idr_price:,}".replace(',', '.')
            else:
                return f"Rp{idr_price:,}".replace(',', '.')
        elif region.lower() in ['jp', 'jpy']:
            # Japanese Yen
            jpy_price = int(price * DEFAULTS.USD_TO_JPY_RATE)
            if discount_percent > 0:
                return f"Diskon {discount_percent}% - ¥{jpy_price:,}"
            else:
                return f"¥{jpy_price:,}"
        else:
            # Default to USD
            if discount_percent > 0:
                return f"Diskon {discount_percent}% - ${price:,.2f}"
            else:
                return f"${price:,.2f}"
    except (ValueError, TypeError) as e:
        logger.warning(f"⚠️ Error formatting price: {e}")
        return f"${price}" if isinstance(price, (int, float)) else str(price)


async def fetch_steam_deals(region, endpoint=None, limit=20):
    """Fetch deals from Steam"""
    try:
        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Use SteamSpy API for popular games or Steam API
            if endpoint:
                url = SteamSpyAPI.get_request_url(endpoint)
            else:
                url = SteamAPI.get_featured_url(region)

            logger.info(f"🔍 Fetching Steam deals from URL: {url}")
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    deals = []

                    # Process Steam data
                    if endpoint:
                        # Process SteamSpy data
                        for app_id, game_data in data.items():
                            if len(deals) >= limit:
                                break

                            # Only include games with a discount
                            discount = game_data.get('discount', 0)
                            if discount > 0:
                                # Price is already in USD format from SteamSpy
                                price = game_data.get('price', 0)
                                price_display = format_price_by_region(price, region, discount)

                                # Extract genres if available
                                genres = game_data.get("genre", "Unknown")
                                # Sometimes genres are provided as list
                                if isinstance(genres, list):
                                    genres = ", ".join(genres)

                                deals.append({
                                    "title": game_data.get("name", "Unknown"),
                                    "store": "Steam",
                                    "price": price_display,
                                    "thumbnail": f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg",
                                    "genres": genres,
                                    "discount_percent": discount,
                                    "app_id": app_id
                                })

                    else:
                        # Process featuredcategories data
                        deals = _process_steam_featured_categories(data, region, limit)

                    return deals
                else:
                    logger.error(f"❌ Steam API returned status code {response.status}")
                    return []

    except Exception as e:
        logger.error(f"❌ Error fetching Steam deals: {e}")
        return []


def _process_steam_featured_categories(data, region, limit):
    """Process Steam featured categories data."""
    deals = []
    categories = ["specials", "top_sellers", "new_releases"]

    for category in categories:
        category_data = data.get(category, {})
        if not category_data:
            continue

        items = category_data.get("items", [])
        logger.info(f"📊 Found {len(items)} items in category '{category}'")

        for game in items:
            # Only add if there's a discount
            discount_percent = game.get('discount_percent', 0)

            # For specials category, we want all items
            # For other categories, only include if discounted
            if (category == "specials" or discount_percent > 0):
                if len(deals) >= limit:
                    break

                # Get price and format according to region
                final_price = game.get('final_price', 0)

                # For Indonesian region, the Steam API returns prices in IDR directly
                # Format price as seen in logs (divide by 100)
                if region.lower() == 'id':
                    # Format directly as IDR with division by 100
                    if discount_percent > 0:
                        price_info = f"Diskon {discount_percent}% - Rp{int(final_price/100):,}".replace(',', '.')
                    else:
                        price_info = f"Rp{int(final_price/100):,}".replace(',', '.')
                else:
                    # For non-ID regions, use the standard conversion
                    # Divide by 100 for USD and other currencies (cents to dollars)
                    price_info = format_price_by_region(final_price/100, region, discount_percent)

                # Get app_id for potential additional data fetching
                app_id = None
                if "id" in game:
                    app_id = game.get("id")

                # Get genres - improved handling
                genres = "Unknown"
                if game.get("genres"):
                    if isinstance(game.get("genres"), list):
                        # Extract genre descriptions from the list
                        genre_descriptions = []
                        for genre_obj in game.get("genres"):
                            if isinstance(genre_obj, dict) and "description" in genre_obj:
                                genre_descriptions.append(genre_obj["description"])

                        if genre_descriptions:
                            genres = ", ".join(genre_descriptions)

                # Add to deals
                deals.append({
                    "title": game.get("name", "Unknown"),
                    "store": "Steam",
                    "price": price_info,
                    "thumbnail": game.get("large_capsule_image", ""),
                    "genres": genres,
                    "discount_percent": discount_percent,
                    "app_id": app_id
                })

    return deals


async def fetch_epic_deals(region, limit=20):
    """Fetch deals from Epic Games Store"""
    try:
        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Epic Games Store Web API
            url = EpicAPI.get_free_games_url("US")

            logger.info(f"🔍 Fetching Epic Games deals from URL: {url}")
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    deals = []

                    # Parse the Epic Games Store response
                    elements = data.get("data", {}).get("Catalog", {}).get("searchStore", {}).get("elements", [])

                    for game in elements:
                        if len(deals) >= limit:
                            break

                        # Get game title
                        title = game.get("title")
                        if not title:
                            continue

                        # Check if game is free or has discount
                        promotions = game.get("promotions", {})
                        price_info = "Tidak ada info"
                        discount_percent = 0
                        is_discounted = False

                        if promotions:
                            # Check for free games
                            if promotions.get("promotionalOffers"):
                                price_info = "Gratis!"
                                discount_percent = 100
                                is_discounted = True
                            elif promotions.get("upcomingPromotionalOffers"):
                                price_info = "Segera Gratis!"
                                is_discounted = True

                        # Get regular price info if not free
                        if price_info == "Tidak ada info":
                            price_data = game.get("price", {})
                            if price_data:
                                total_price = price_data.get("totalPrice", {})

                                if total_price:
                                    original_price = total_price.get("originalPrice", 0)
                                    discount_price = total_price.get("discountPrice", original_price)

                                    # Calculate discount
                                    if original_price > 0 and discount_price < original_price:
                                        discount_percent = int(100 - (discount_price / original_price * 100))

                                        # Format price according to region
                                        if region.lower() == 'id':
                                            # Convert to IDR (prices are in cents, so divide by 100 first)
                                            price_info = f"Diskon {discount_percent}% - Rp{int(discount_price/100 * DEFAULTS.USD_TO_IDR_RATE):,}".replace(',', '.')
                                        else:
                                            # For non-ID regions, use the standard conversion (divide by 100 for USD)
                                            price_info = format_price_by_region(discount_price/100, region, discount_percent)

                                        is_discounted = True
                                    else:
                                        # Not discounted, show regular price
                                        if region.lower() == 'id':
                                            price_info = f"Rp{int(original_price/100 * DEFAULTS.USD_TO_IDR_RATE):,}".replace(',', '.')
                                        else:
                                            price_info = format_price_by_region(original_price/100, region)

                        # Skip if not discounted
                        if not is_discounted:
                            continue

                        # Get thumbnail
                        key_images = game.get("keyImages", [])
                        thumbnail = ""
                        if key_images and len(key_images) > 0:
                            thumbnail = key_images[0].get("url", "")

                        # Get genres
                        tags = game.get("tags", [])
                        genres = ", ".join([tag.get("name", "") for tag in tags if tag.get("name")])
                        if not genres:
                            genres = "Unknown"

                        deals.append({
                            "title": title,
                            "store": "Epic Games",
                            "price": price_info,
                            "thumbnail": thumbnail,
                            "genres": genres,
                            "discount_percent": discount_percent
                        })

                    logger.info(f"✅ Retrieved {len(deals)} deals from Epic Games")
                    return deals
                else:
                    logger.error(f"❌ Epic Games API returned status code {response.status}")
                    return []

    except Exception as e:
        logger.error(f"❌ Error fetching Epic Games deals: {e}")
        return []


async def fetch_gog_deals(region, limit=20):
    """Fetch deals from GOG"""
    try:
        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Only fetch discounted games using constants
            discount_url = GogAPI.get_discounted_games_url()

            logger.info(f"🔍 Fetching GOG discounted games from URL: {discount_url}")

            deals = []

            # Get discounted games
            async with session.get(discount_url) as response:
                if response.status == 200:
                    data = await response.json()
                    products = data.get("products", [])
                    logger.info(f"🔍 GOG returned {len(products)} discounted games")

                    for product in products:
                        if len(deals) >= limit:
                            break

                        price_info = product.get("price", {})
                        discount_percent = 0

                        if price_info:
                            # Ensure values are numeric
                            try:
                                # Extract values directly from the price object
                                # GOG API returns these as strings
                                base_amount_str = price_info.get("baseAmount", "0")
                                final_amount_str = price_info.get("finalAmount", price_info.get("amount", "0"))

                                # Convert to float for calculations
                                base_amount = float(base_amount_str)
                                final_amount = float(final_amount_str)

                                # Use the discount directly from the API if available
                                discount_percent = int(price_info.get("discount", 0))

                                # Double-check discount calculation if not provided
                                if discount_percent == 0 and base_amount > 0 and final_amount < base_amount:
                                    discount_percent = int((base_amount - final_amount) / base_amount * 100)

                                # Only include if there's a discount
                                if discount_percent > 0:
                                    # For Indonesian region, format directly in IDR
                                    if region.lower() == 'id':
                                        # Convert USD to IDR with proper rate
                                        price_display = f"Diskon {discount_percent}% - Rp{int(final_amount * DEFAULTS.USD_TO_IDR_RATE):,}".replace(',', '.')
                                    else:
                                        # For non-ID regions, use standard format
                                        price_display = format_price_by_region(final_amount, region, discount_percent)

                                    logger.info(f"✅ Added GOG game: {product.get('title', 'Unknown')} with discount {discount_percent}%")
                                    deals.append({
                                        "title": product.get("title", "Unknown"),
                                        "store": "GOG",
                                        "price": price_display,
                                        "thumbnail": product.get("image", ""),
                                        "genres": ", ".join(product.get("genres", ["Unknown"])),
                                        "discount_percent": discount_percent
                                    })
                            except (ValueError, TypeError) as e:
                                logger.warning(f"⚠️ Error processing GOG game price: {e} for game {product.get('title', 'Unknown')}")
                                continue

            logger.info(f"✅ Retrieved {len(deals)} discounted deals from GOG")
            return deals

    except Exception as e:
        logger.error(f"❌ Error fetching GOG deals: {e}")
        return []
