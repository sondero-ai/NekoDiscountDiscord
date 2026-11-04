"""Tests for the manual scheduler trigger (``src/cogs/scheduler_commands.py``)."""

import importlib
from datetime import datetime, timedelta

import pytest

from tests.support import FakeBot, FakeInteraction, call_command, make_deal

scheduler_test_module = importlib.import_module("src.cogs.scheduler_commands")
config_module = importlib.import_module("src.utils.config_manager")
wishlist_module = importlib.import_module("src.services.wishlist")


def free_game(title="Ayu", **extra):
    deal = make_deal(title=title, price="Free", discount_percent=0, **extra)
    deal["store"] = "Epic Games"
    return deal


def discount_deal(title="Hades", discount_percent=75, **extra):
    deal = make_deal(title=title, discount_percent=discount_percent, **extra)
    deal["store"] = "Steam"
    deal["price"] = "Rp50.000"
    return deal


def sent_text(interaction):
    """Collect every positional string sent through the followup channel."""
    texts = []
    for message in interaction.followup.messages:
        texts.extend(arg for arg in message["args"] if isinstance(arg, str))
    return " ".join(texts)


def patch_permissions(monkeypatch, allowed):
    async def fake_check(interaction, permission):
        return allowed

    monkeypatch.setattr(scheduler_test_module, "check_permissions", fake_check)


def patch_fetch(monkeypatch, deals):
    async def fake_fetch(**kwargs):
        return deals

    monkeypatch.setattr(scheduler_test_module, "fetch_deals", fake_fetch)


class TestTestSchedulerCommand:
    async def test_requires_permission(self, monkeypatch):
        patch_permissions(monkeypatch, False)
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        embed = interaction.response.messages[-1]["kwargs"]["embed"]
        assert embed.title == "❌ Izin Ditolak"

    async def test_without_deals_reports_nothing_found(self, monkeypatch):
        patch_permissions(monkeypatch, True)
        patch_fetch(monkeypatch, [])
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        assert "Tidak ada promo" in sent_text(interaction)

    async def test_reports_freebies_discounts_and_wishlist(self, monkeypatch):
        patch_permissions(monkeypatch, True)
        deals = [
            free_game(title="Ayu", end_date=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d")),
            free_game(title="Old", end_date="not-a-date"),
            free_game(title="Unknown", end_date="Unknown"),
            discount_deal(title="Hades"),
            discount_deal(title="Celeste", discount_percent=60),
            discount_deal(title="Low", discount_percent=10),
        ]
        patch_fetch(monkeypatch, deals)
        wishlist_module.wishlist_manager.wishlists["1"] = [
            {"title": "Hades"},
            {"title": "Missing Game", "thumbnail": "https://example.invalid/cover.png"},
        ]
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        contents = sent_text(interaction)
        assert "Contoh embed game gratis" in contents
        assert "pagination" in contents
        assert "Contoh notifikasi wishlist" in contents
        assert "berhasil" in contents

    async def test_without_wishlist_sends_empty_notice(self, monkeypatch):
        patch_permissions(monkeypatch, True)
        patch_fetch(monkeypatch, [discount_deal(title="Hades")])
        wishlist_module.wishlist_manager.wishlists["1"] = []
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        assert "tidak memiliki wishlist" in sent_text(interaction)

    async def test_many_discounts_are_paginated(self, monkeypatch):
        patch_permissions(monkeypatch, True)
        deals = [discount_deal(title=f"Game {index}", discount_percent=90 - index) for index in range(12)]
        patch_fetch(monkeypatch, deals)
        wishlist_module.wishlist_manager.wishlists["1"] = []
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        views = [
            message["kwargs"].get("view") for message in interaction.followup.messages if "view" in message["kwargs"]
        ]
        assert views and views[0].total_pages == 3

    async def test_fetch_errors_are_reported(self, monkeypatch):
        patch_permissions(monkeypatch, True)

        async def boom(**kwargs):
            raise RuntimeError("network down")

        monkeypatch.setattr(scheduler_test_module, "fetch_deals", boom)
        cog = scheduler_test_module.SchedulerCommandsCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(scheduler_test_module.SchedulerCommandsCog.test_scheduler, cog, interaction)

        assert "Test gagal" in sent_text(interaction)


def test_setup_registers_cog():
    import asyncio

    bot = FakeBot()
    asyncio.run(scheduler_test_module.setup(bot))

    assert isinstance(bot.added_cogs[0], scheduler_test_module.SchedulerCommandsCog)


@pytest.mark.parametrize("theme_name", ["colorful", "dark"])
def test_theme_names_are_available(theme_name):
    # Sanity check that the cog's theme lookup has data for both branches.
    config_module.config_manager.config["UI_THEME"] = theme_name
    try:
        theme = scheduler_test_module.get_theme(theme_name)
        assert "success" in theme.colors
    finally:
        config_module.config_manager.config["UI_THEME"] = "colorful"
