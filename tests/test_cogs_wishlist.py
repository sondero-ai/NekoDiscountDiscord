"""Tests for the wishlist, notification and scheduler cogs."""

import importlib
from datetime import datetime
from types import SimpleNamespace

import pytest

from tests.support import FakeBot, FakeChannel, FakeGuild, FakeInteraction, FakeUser, call_command, make_deal

wishlist_cog_module = importlib.import_module("src.cogs.wishlist_commands")
autocomplete_module = importlib.import_module("src.ui.autocomplete")
wishlist_views_module = importlib.import_module("src.ui.wishlist_views")
notification_cog_module = importlib.import_module("src.cogs.notification_commands")
scheduler_cog_module = importlib.import_module("src.cogs.scheduler")
config_module = importlib.import_module("src.utils.config_manager")

wishlist_manager = wishlist_cog_module.wishlist_manager


def add_wishlist_entry(user_id="1", title="Hades", **extra):
    entry = {"title": title, "added_at": datetime.now().isoformat(), "notify": True}
    entry.update(extra)
    wishlist_manager.wishlists.setdefault(user_id, []).append(entry)
    return entry


class TestWishlistView:
    async def test_empty_wishlist_message(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.wishlist, cog, interaction)

        assert interaction.followup.messages

    async def test_wishlist_lists_games_with_dates(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        wishlist_manager.wishlists["1"] = [
            {"title": "Hades", "added_at": datetime.now().isoformat(), "last_checked": "not-a-date"},
            {"title": "Celeste"},
        ]

        await call_command(wishlist_cog_module.WishlistCog.wishlist, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert [field.name for field in embed.fields] == ["1. Hades", "2. Celeste"]


class TestWishlistAdd:
    async def test_addgame_success(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.addgame, cog, interaction, "Hades")

        assert [game["title"] for game in wishlist_manager.get_wishlist("1")] == ["Hades"]

    async def test_addgame_rejects_short_name(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.addgame, cog, interaction, "X")

        assert wishlist_manager.get_wishlist("1") == []

    async def test_addgame_rejects_duplicates(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.addgame, cog, interaction, "hades")

        assert len(wishlist_manager.get_wishlist("1")) == 1

    async def test_addgame_rejects_full_wishlist(self, monkeypatch):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        monkeypatch.setattr(wishlist_cog_module, "DEFAULTS", SimpleNamespace(MAX_WISHLIST_SIZE=1))
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.addgame, cog, interaction, "Celeste")

        assert len(wishlist_manager.get_wishlist("1")) == 1


class TestWishlistRemove:
    async def test_removegame_success(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.removegame, cog, interaction, "Hades")

        assert wishlist_manager.get_wishlist("1") == []

    async def test_removegame_from_empty_wishlist(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.removegame, cog, interaction, "Hades")

        assert interaction.followup.messages

    async def test_removegame_rejects_unknown_game(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.removegame, cog, interaction, "Celeste")

        assert len(wishlist_manager.get_wishlist("1")) == 1

    async def test_removegame_rejects_short_name(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.removegame, cog, interaction, "X")

        assert interaction.followup.messages


class TestWishlistClear:
    async def test_clearwishlist_when_empty(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())

        await call_command(wishlist_cog_module.WishlistCog.clearwishlist, cog, interaction)

        assert interaction.response.messages

    async def test_clearwishlist_confirm_flow(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.clearwishlist, cog, interaction)

        view = interaction.response.messages[-1]["kwargs"]["view"]
        assert isinstance(view, wishlist_views_module.ClearWishlistConfirmView)

        button_interaction = FakeInteraction()
        await wishlist_views_module.ClearWishlistConfirmView.confirm_button(view, button_interaction, None)

        assert wishlist_manager.get_wishlist("1") == []
        assert button_interaction.response.edits

    async def test_clearwishlist_cancel_flow(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.clearwishlist, cog, interaction)
        view = interaction.response.messages[-1]["kwargs"]["view"]

        button_interaction = FakeInteraction()
        await wishlist_views_module.ClearWishlistConfirmView.cancel_button(view, button_interaction, None)

        assert len(wishlist_manager.get_wishlist("1")) == 1
        assert button_interaction.response.edits

    async def test_foreign_click_is_rejected(self):
        interaction = FakeInteraction()
        cog = wishlist_cog_module.WishlistCog(FakeBot())
        add_wishlist_entry(title="Hades")

        await call_command(wishlist_cog_module.WishlistCog.clearwishlist, cog, interaction)
        view = interaction.response.messages[-1]["kwargs"]["view"]

        intruder = FakeInteraction(user=FakeUser(user_id=42))
        await wishlist_views_module.ClearWishlistConfirmView.confirm_button(view, intruder, None)

        assert len(wishlist_manager.get_wishlist("1")) == 1
        assert intruder.response.messages


class TestWishlistAutocomplete:
    async def test_autocomplete_uses_defaults_and_wishlist(self, monkeypatch):
        calls = []

        async def fake_populate(bot):
            calls.append(bot)

        monkeypatch.setattr(autocomplete_module, "populate_game_cache", fake_populate)
        monkeypatch.setattr(autocomplete_module, "_GAME_CACHE", set())
        wishlist_manager.wishlists["1"] = [{"title": "Hades II"}]

        choices = await autocomplete_module.get_game_autocomplete(FakeInteraction(), "hades")

        assert [choice.value for choice in choices] == ["Hades II"]

    async def test_autocomplete_without_query(self, monkeypatch):
        monkeypatch.setattr(autocomplete_module, "_GAME_CACHE", {f"Game {index}" for index in range(30)})

        choices = await autocomplete_module.get_game_autocomplete(FakeInteraction(), "")

        assert len(choices) == 25

    async def test_populate_game_cache_collects_titles(self, monkeypatch):
        async def fake_fetch(**kwargs):
            return [make_deal(title="A"), make_deal(title="B"), {}]

        monkeypatch.setattr(autocomplete_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(autocomplete_module, "_GAME_CACHE", set())

        await autocomplete_module.populate_game_cache(FakeBot())

        assert {"A", "B"}.issubset(autocomplete_module._GAME_CACHE)

    async def test_populate_game_cache_handles_errors(self, monkeypatch):
        async def fake_fetch(**kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(autocomplete_module, "fetch_deals", fake_fetch)

        await autocomplete_module.populate_game_cache(FakeBot())


class FakeNotificationService:
    def __init__(self):
        self.subscribed_users = {}
        self.subscribe_result = True
        self.unsubscribe_result = True
        self.calls = []

    async def subscribe_user(self, user_id, channel_id, notification_type):
        self.calls.append(("subscribe", user_id, channel_id, notification_type))
        return self.subscribe_result

    async def unsubscribe_user(self, user_id, notification_type):
        self.calls.append(("unsubscribe", user_id, notification_type))
        return self.unsubscribe_result


class TestNotificationCog:
    def _cog(self, service):
        return notification_cog_module.NotificationCog(FakeBot()), service

    async def test_subscribe_without_service(self, monkeypatch):
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: None)
        cog = notification_cog_module.NotificationCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(notification_cog_module.NotificationCog.subscribe, cog, interaction)

        assert interaction.followup.messages

    @pytest.mark.parametrize("notification_type", ["all", "free"])
    async def test_subscribe_success(self, monkeypatch, notification_type):
        service = FakeNotificationService()
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())
        interaction = FakeInteraction(channel_id=555)

        await call_command(notification_cog_module.NotificationCog.subscribe, cog, interaction, notification_type)

        assert service.calls == [("subscribe", "1", 555, notification_type)]

    async def test_subscribe_failure(self, monkeypatch):
        service = FakeNotificationService()
        service.subscribe_result = False
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())

        await call_command(notification_cog_module.NotificationCog.subscribe, cog, FakeInteraction())

        assert service.calls

    async def test_unsubscribe(self, monkeypatch):
        service = FakeNotificationService()
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())

        await call_command(notification_cog_module.NotificationCog.unsubscribe, cog, FakeInteraction(), "free")

        assert service.calls == [("unsubscribe", "1", "free")]

    async def test_unsubscribe_unknown_user(self, monkeypatch):
        service = FakeNotificationService()
        service.unsubscribe_result = False
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())

        await call_command(notification_cog_module.NotificationCog.unsubscribe, cog, FakeInteraction())

        assert service.calls

    async def test_status_without_service(self, monkeypatch):
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: None)
        cog = notification_cog_module.NotificationCog(FakeBot())

        await call_command(notification_cog_module.NotificationCog.notification_status, cog, FakeInteraction())

        assert True

    async def test_status_not_subscribed(self, monkeypatch):
        service = FakeNotificationService()
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())
        interaction = FakeInteraction()

        await call_command(notification_cog_module.NotificationCog.notification_status, cog, interaction)

        assert interaction.followup.messages

    async def test_status_lists_types_and_channel(self, monkeypatch):
        channel = FakeChannel(channel_id=555, name="deals")
        service = FakeNotificationService()
        service.subscribed_users["1"] = {"channel_id": 555, "types": ["free", "wishlist"]}
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())
        interaction = FakeInteraction(guild=FakeGuild(channels=[channel]))

        await call_command(notification_cog_module.NotificationCog.notification_status, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert "deals" in embed.fields[0].value

    async def test_status_unknown_channel(self, monkeypatch):
        service = FakeNotificationService()
        service.subscribed_users["1"] = {"channel_id": 555, "types": []}
        monkeypatch.setattr(notification_cog_module, "get_notification_service", lambda: service)
        cog = notification_cog_module.NotificationCog(FakeBot())
        interaction = FakeInteraction(guild=FakeGuild())

        await call_command(notification_cog_module.NotificationCog.notification_status, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert "Unknown Channel" in embed.fields[0].value


class TestSchedulerCog:
    def _interaction(self):
        return FakeInteraction(
            user=FakeUser(user_id=1, manage_channels=True),
            guild=FakeGuild(owner_id=999),
            channel_id=321,
        )

    async def test_channel_subscribe(self):
        interaction = self._interaction()
        cog = scheduler_cog_module.SchedulerCog(FakeBot())
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {}

        await call_command(scheduler_cog_module.SchedulerCog.channel_subscribe, cog, interaction, "id", "id")

        subscription = config_module.config_manager.config["SUBSCRIBED_CHANNELS"]["321"]
        assert subscription["region"] == "id"
        assert subscription["language"] == "id"

    async def test_channel_subscribe_rejects_bad_region(self):
        interaction = self._interaction()
        cog = scheduler_cog_module.SchedulerCog(FakeBot())

        await call_command(scheduler_cog_module.SchedulerCog.channel_subscribe, cog, interaction, "mars")

        assert interaction.followup.messages

    async def test_channel_subscribe_rejects_bad_language(self):
        interaction = self._interaction()
        cog = scheduler_cog_module.SchedulerCog(FakeBot())

        await call_command(scheduler_cog_module.SchedulerCog.channel_subscribe, cog, interaction, "us", "fr")

        assert interaction.followup.messages

    async def test_channel_subscribe_requires_permission(self):
        interaction = FakeInteraction(guild=FakeGuild(owner_id=999), channel_id=321)
        cog = scheduler_cog_module.SchedulerCog(FakeBot())
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {}

        await call_command(scheduler_cog_module.SchedulerCog.channel_subscribe, cog, interaction)

        assert config_module.config_manager.config["SUBSCRIBED_CHANNELS"] == {}

    async def test_channel_unsubscribe(self):
        interaction = self._interaction()
        cog = scheduler_cog_module.SchedulerCog(FakeBot())
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"321": {"region": "us"}}

        await call_command(scheduler_cog_module.SchedulerCog.channel_unsubscribe, cog, interaction)

        assert "321" not in config_module.config_manager.config["SUBSCRIBED_CHANNELS"]

    async def test_channel_unsubscribe_without_subscription(self):
        interaction = self._interaction()
        cog = scheduler_cog_module.SchedulerCog(FakeBot())
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {}

        await call_command(scheduler_cog_module.SchedulerCog.channel_unsubscribe, cog, interaction)

        assert interaction.followup.messages


def test_wishlist_cog_setup_registers_cog():
    import asyncio

    bot = FakeBot()
    asyncio.run(wishlist_cog_module.setup(bot))

    assert isinstance(bot.added_cogs[0], wishlist_cog_module.WishlistCog)


def test_notification_cog_lifecycle_handles_tasks(monkeypatch):
    import asyncio

    async def fake_start(bot):
        async def noop():
            await asyncio.sleep(0)

        return asyncio.create_task(noop())

    monkeypatch.setattr(notification_cog_module, "start_notification_service", fake_start)
    cog = notification_cog_module.NotificationCog(FakeBot())

    async def run():
        await cog.on_ready()
        assert cog._task is not None
        await cog.cog_unload()
        assert cog._task is None

    asyncio.run(run())


def test_wishlist_entries_are_isolated_from_repo_file():
    # The autouse fixture must have redirected the cog's manager to a temp file.
    assert "pytest" in wishlist_manager.wishlist_file
