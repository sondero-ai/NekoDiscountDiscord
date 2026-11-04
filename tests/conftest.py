import asyncio
import copy
import importlib
import os
import sys

import pytest

# Add the project root directory to Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# src.utils.config_manager aborts at import time when the token is missing.
os.environ.setdefault("DISCORD_TOKEN", "test-token")

# Register pytest-asyncio plugin
pytest_plugins = ["pytest_asyncio"]


def _module(name):
    """Import a submodule even when the package re-exports a same-named object."""
    return importlib.import_module(name)


@pytest.fixture(autouse=True)
def isolated_runtime_state(tmp_path, monkeypatch):
    """Redirect every writable singleton into ``tmp_path``.

    The application keeps module level singletons that persist to the working
    directory. Tests must never touch the real ``config.json``, ``wishlists.json``,
    ``cache_data.xlsx`` or ``data/price_history.json``, so all of them are moved
    into the pytest temporary directory for the duration of a test.
    """
    config_manager_module = _module("src.utils.config_manager")
    wishlist_module = _module("src.services.wishlist")
    feedback_module = _module("src.services.feedback")
    leaderboard_module = _module("src.services.leaderboard")
    price_history_module = _module("src.services.price_history")
    fetch_deals_module = _module("src.services.fetch_deals")
    webhook_module = _module("src.utils.discord_webhook")

    config_manager = config_manager_module.config_manager
    for attribute in ("config", "user_settings", "global_settings"):
        monkeypatch.setattr(config_manager, attribute, copy.deepcopy(getattr(config_manager, attribute)))
    for method in ("save_config", "save_user_settings", "save_global_settings"):
        monkeypatch.setattr(config_manager, method, lambda: None)
    # Bot-wide admin commands are gated by ADMIN_IDS; the fake interactions used by
    # the tests act as user "1", so it has to be the operator of the temp config.
    config_manager.config["ADMIN_IDS"] = ["1"]

    wishlist_manager = wishlist_module.wishlist_manager
    monkeypatch.setattr(wishlist_manager, "wishlist_file", str(tmp_path / "wishlists.json"))
    monkeypatch.setattr(wishlist_manager, "wishlists", {})

    feedback_manager = feedback_module.feedback_manager
    monkeypatch.setattr(feedback_manager, "feedback_file", str(tmp_path / "feedback.json"))
    monkeypatch.setattr(feedback_manager, "feedback_list", [])

    monkeypatch.setattr(price_history_module, "PRICE_HISTORY_FILE", str(tmp_path / "price_history.json"))
    monkeypatch.setattr(price_history_module.price_history_manager, "price_history", {})

    monkeypatch.setattr(leaderboard_module.leaderboard_manager, "leaderboard_data", {})
    monkeypatch.setattr(leaderboard_module.leaderboard_manager, "save_leaderboard", lambda: None)

    webhook_manager = webhook_module.webhook_manager
    monkeypatch.setattr(webhook_manager, "webhooks", {})
    monkeypatch.setattr(webhook_manager, "save_webhooks", lambda: None)

    monkeypatch.setattr(fetch_deals_module.excel_cache, "cache_file", str(tmp_path / "deals_cache.xlsx"))

    # ``src.cogs.wishlist_commands`` and the feedback cog build their own
    # managers; redirect those too so no test writes into the working tree.
    wishlist_cog_manager = _module("src.cogs.wishlist_commands").wishlist_manager
    monkeypatch.setattr(wishlist_cog_manager, "wishlist_file", str(tmp_path / "cog_wishlists.json"))
    monkeypatch.setattr(wishlist_cog_manager, "wishlists", {})
    monkeypatch.setattr(
        _module("src.cogs.feedback_commands").excel_cache, "cache_file", str(tmp_path / "feedback_cache.xlsx")
    )
    monkeypatch.setattr(_module("src.cogs.info_commands").excel_cache, "cache_file", str(tmp_path / "info_cache.xlsx"))

    # Language and theme selections are process-global singletons.
    monkeypatch.setattr(_module("src.utils.language_manager").language_manager, "user_languages", {})
    monkeypatch.setattr(
        _module("src.utils.theme_manager"), "theme", _module("src.utils.theme_manager").THEMES["colorful"]
    )

    yield

    # Any task spawned by the code under test must not outlive the test.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    for task in asyncio.all_tasks(loop):
        if task is not asyncio.current_task(loop):
            task.cancel()
