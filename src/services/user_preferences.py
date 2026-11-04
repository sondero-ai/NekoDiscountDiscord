"""User and bot-wide preference updates.

The cogs own the Discord interaction; this module owns validation and persistence so the
same rules can be reused (and unit-tested) without an interaction object.
"""

from __future__ import annotations

from src.services.cache import deal_cache
from src.utils.config_manager import config_manager
from src.utils.language_manager import language_manager
from src.utils.logger import log_event, logger

VALID_REGIONS: tuple[str, ...] = ("us", "id", "jp")
CURRENCY_LABELS: dict[str, str] = {"us": "USD ($)", "id": "IDR (Rp)", "jp": "JPY (¥)"}
VALID_THEMES: tuple[str, ...] = ("colorful", "dark", "minimal")


def set_language(user_id: str, bahasa: str) -> bool:
    """Persist ``bahasa`` for ``user_id``; False when the language is not supported."""
    if bahasa not in language_manager.get_available_languages():
        return False
    return language_manager.set_user_language(user_id, bahasa)


async def set_region(user_id: str, region: str) -> str | None:
    """Persist the currency region and drop cached deals styled for the old one.

    Returns the normalised region, or None when the region is invalid.
    """
    normalised = region.lower()
    if normalised not in VALID_REGIONS:
        return None

    config_manager.set_user_preference(user_id, "region", normalised)

    # Prices are cached with the region baked in; stale entries would show the old currency.
    await deal_cache.aclear_all()
    log_event(logger, "cache_cleared", reason="region_change", user=user_id, region=normalised)
    return normalised


def set_min_discount(persen: int) -> bool:
    """Persist the minimum discount percentage and apply it without a restart."""
    if persen < 1 or persen > 100:
        return False

    config_manager.config["MIN_DISCOUNT"] = persen
    config_manager.min_discount = persen
    config_manager.save_config()
    return True


def set_scan_limit(limit: int) -> bool:
    """Persist how many results to request from each store."""
    if limit < 1 or limit > 100:
        return False

    config_manager.config["SCAN_LIMIT"] = limit
    config_manager.save_config()
    return True


def set_theme(name: str) -> str | None:
    """Apply a UI theme and persist it; None when the name is not a known theme."""
    normalised = name.lower()
    if normalised not in VALID_THEMES:
        return None

    config_manager.config["UI_THEME"] = normalised
    config_manager.save_config()
    return normalised
