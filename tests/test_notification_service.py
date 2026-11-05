"""Unit tests for :mod:`src.services.notification_service`."""

import asyncio
import importlib
from datetime import datetime, timedelta
from pathlib import Path

import discord
import pytest

from tests.support import FakeBot, FakeChannel, FakeUser, make_deal

notification_module = importlib.import_module("src.services.notification_service")
notification_scheduler_module = importlib.import_module("src.services.notification_scheduler")
wishlist_module = importlib.import_module("src.services.wishlist")
config_module = importlib.import_module("src.utils.config_manager")
deal_module = importlib.import_module("src.models.deal")


@pytest.fixture
def service(tmp_path):
    bot = FakeBot(channels=[FakeChannel(channel_id=1000)])
    instance = notification_module.NotificationService(bot)
    # The real config may carry subscriptions; tests start from a clean slate.
    instance.subscribed_users = {}
    # Each test gets its own dedupe state: the real one is a file on disk.
    instance.state = notification_module.NotificationState(Path(tmp_path) / "notification_state.json")
    return instance


class TestSubscriptions:
    def test_loads_subscriptions_from_config(self, monkeypatch):
        monkeypatch.setattr(
            config_module.config_manager,
            "get_global",
            lambda key, default=None: {"1": {"channel_id": 1, "region": "us", "types": ["free"]}},
        )

        service = notification_module.NotificationService(FakeBot())

        assert service.subscribed_users == {"1": {"channel_id": 1, "region": "us", "types": ["free"]}}

    def test_load_failure_resets_subscriptions(self, monkeypatch):
        def boom(key, default=None):
            raise RuntimeError("bad config")

        monkeypatch.setattr(config_module.config_manager, "get_global", boom)

        service = notification_module.NotificationService(FakeBot())

        assert service.subscribed_users == {}

    async def test_subscribe_creates_user_with_all_types(self, service, monkeypatch):
        monkeypatch.setattr(config_module.config_manager, "get_user_preference", lambda uid, key, default=None: "id")

        assert await service.subscribe_user("1", 1000, "all") is True
        assert service.subscribed_users["1"] == {
            "channel_id": 1000,
            "region": "id",
            "types": ["free", "wishlist", "all_time_low"],
        }

    async def test_subscribe_specific_type_is_deduplicated(self, service):
        await service.subscribe_user("1", 1000, "free")
        await service.subscribe_user("1", 2000, "free")

        assert service.subscribed_users["1"]["types"] == ["free"]
        assert service.subscribed_users["1"]["channel_id"] == 2000

    async def test_subscribe_failure_returns_false(self, service):
        def boom():
            raise RuntimeError("disk full")

        service.save_subscriptions = boom

        assert await service.subscribe_user("1", 1000) is False

    async def test_unsubscribe_removes_single_type(self, service):
        await service.subscribe_user("1", 1000, "all")

        assert await service.unsubscribe_user("1", "free") is True
        assert service.subscribed_users["1"]["types"] == ["wishlist", "all_time_low"]

    async def test_unsubscribe_removes_user_when_last_type_gone(self, service):
        await service.subscribe_user("1", 1000, "free")

        assert await service.unsubscribe_user("1", "free") is True
        assert "1" not in service.subscribed_users

    async def test_unsubscribe_all(self, service):
        await service.subscribe_user("1", 1000, "all")

        assert await service.unsubscribe_user("1") is True
        assert service.subscribed_users == {}

    async def test_unsubscribe_unknown_user(self, service):
        assert await service.unsubscribe_user("missing") is False

    async def test_unsubscribe_failure_returns_false(self, service):
        await service.subscribe_user("1", 1000, "all")

        def boom():
            raise RuntimeError("disk full")

        service.save_subscriptions = boom

        assert await service.unsubscribe_user("1") is False


class TestCheckFreeGames:
    async def test_notifies_only_new_games(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        service.state.remember_free_games("us", {"Old Game"})
        sent = []

        async def fake_fetch(region):
            return [{"title": "Old Game"}, {"title": "New Game"}]

        async def fake_send(user_id, games):
            sent.append((user_id, [game["title"] for game in games]))

        monkeypatch.setattr(notification_module, "fetch_free_games", fake_fetch)
        monkeypatch.setattr(service, "send_free_games_notification", fake_send)

        await service.check_free_games()

        assert sent == [("1", ["New Game"])]
        assert service.state.known_free_games("us") == {"Old Game", "New Game"}

    async def test_skips_region_without_free_games(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}

        async def fake_fetch(region):
            return []

        monkeypatch.setattr(notification_module, "fetch_free_games", fake_fetch)

        await service.check_free_games()

        assert service.state.known_free_games("us") == set()

    async def test_ignores_users_not_subscribed_to_free(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        calls = []

        async def fake_fetch(region):
            return [{"title": "New Game"}]

        async def fake_send(user_id, games):
            calls.append(user_id)

        monkeypatch.setattr(notification_module, "fetch_free_games", fake_fetch)
        monkeypatch.setattr(service, "send_free_games_notification", fake_send)

        await service.check_free_games()

        assert calls == []

    async def test_previous_set_is_trimmed(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": []}}
        service.state.remember_free_games("us", {f"old-{index}" for index in range(120)})

        async def fake_fetch(region):
            return [{"title": f"game-{index}"} for index in range(110)]

        monkeypatch.setattr(notification_module, "fetch_free_games", fake_fetch)

        await service.check_free_games()

        assert len(service.state.known_free_games("us")) == 100

    async def test_fetch_error_is_logged(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}

        async def fake_fetch(region):
            raise RuntimeError("boom")

        monkeypatch.setattr(notification_module, "fetch_free_games", fake_fetch)

        await service.check_free_games()


class TestCheckWishlistDiscounts:
    async def test_skips_unsubscribed_users(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        calls = []

        async def fake_fetch(*args, **kwargs):
            calls.append(kwargs)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

        assert calls == []

    async def test_skips_empty_wishlists(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": []}
        calls = []

        async def fake_fetch(*args, **kwargs):
            calls.append(kwargs)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

        assert calls == []

    async def test_notifies_matching_discounted_deal(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades", "store": "steam"}]}
        notified = []

        async def fake_fetch(*args, **kwargs):
            return [make_deal(title="Hades", price="Diskon 50% - $10")]

        async def fake_send(user_id, deal):
            notified.append((user_id, deal["title"]))
            return True

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(service, "send_wishlist_discount_notification", fake_send)

        await service.check_wishlist_discounts()

        assert notified == [("1", "Hades")]
        assert service.state.wishlist_notified_at("1", "Hades") > 0

    async def test_skips_recently_notified_games(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades", "store": "steam"}]}
        service.state.mark_wishlist_notified("1", "Hades", when=datetime.now().timestamp())
        calls = []

        async def fake_fetch(*args, **kwargs):
            calls.append(kwargs)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

        assert calls == []

    async def test_old_notification_timestamp_allows_new_check(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades", "store": "steam"}]}
        stale = (datetime.now() - timedelta(days=30)).timestamp()
        service.state.mark_wishlist_notified("1", "Hades", when=stale)
        calls = []

        async def fake_fetch(*args, **kwargs):
            calls.append(kwargs)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

        assert len(calls) == 1

    async def test_ignores_deals_without_discount(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades", "store": "steam"}]}
        notified = []

        async def fake_fetch(*args, **kwargs):
            return [make_deal(title="Hades", price="$10")]

        async def fake_send(user_id, deal):
            notified.append(user_id)
            return True

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(service, "send_wishlist_discount_notification", fake_send)

        await service.check_wishlist_discounts()

        assert notified == []

    async def test_fetch_error_continues(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades", "store": "steam"}]}

        async def fake_fetch(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

    async def test_items_without_title_are_skipped(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        wishlist_module.wishlist_manager.wishlists = {"1": [{"store": "steam"}]}
        calls = []

        async def fake_fetch(*args, **kwargs):
            calls.append(kwargs)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_wishlist_discounts()

        assert calls == []


class TestCheckAllTimeLow:
    async def test_notifies_all_time_low(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}
        sent = []

        async def fake_fetch(*args, **kwargs):
            deal = make_deal(title="Hades", price="$5", discount_percent=85)
            deal["is_all_time_low"] = True  # the pipeline sets this while recording the scan
            return [deal]

        async def fake_history(title, store, region):
            return [{"price": 10.0}]

        async def fake_send(user_id, deal, history):
            sent.append((user_id, deal["title"]))

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(notification_module, "get_price_history", fake_history)
        monkeypatch.setattr(service, "send_all_time_low_notification", fake_send)

        await service.check_all_time_low_prices()

        assert sent == [("1", "Hades")]
        assert service.state.is_all_time_low_notified("Hades-Steam") is True

    async def test_already_notified_games_are_skipped(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}
        service.state.mark_all_time_low_notified("Hades-Steam")
        history_calls = []

        async def fake_fetch(*args, **kwargs):
            deal = make_deal(title="Hades", price="$5", discount_percent=85)
            deal["is_all_time_low"] = True
            return [deal]

        async def fake_history(*args):
            history_calls.append(args)
            return []

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(notification_module, "get_price_history", fake_history)

        await service.check_all_time_low_prices()

        assert history_calls == []

    async def test_deals_without_the_pipeline_flag_are_skipped(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}
        history_calls = []

        async def fake_fetch(*args, **kwargs):
            return [make_deal(title="Hades", price="$5", discount_percent=85)]

        async def fake_history(*args):
            history_calls.append(args)
            return [{"price": 10.0}]

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(notification_module, "get_price_history", fake_history)

        await service.check_all_time_low_prices()

        assert history_calls == []

    async def test_games_without_history_are_not_notified(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}
        sent = []

        async def fake_fetch(*args, **kwargs):
            deal = make_deal(title="Hades", price="$5", discount_percent=85)
            deal["is_all_time_low"] = True
            return [deal]

        async def fake_history(*args):
            return []

        async def fake_send(*args):
            sent.append(args)

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(notification_module, "get_price_history", fake_history)
        monkeypatch.setattr(service, "send_all_time_low_notification", fake_send)

        await service.check_all_time_low_prices()

        assert sent == []

    async def test_error_is_logged(self, service, monkeypatch):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}

        async def fake_fetch(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(notification_module, "fetch_deals", fake_fetch)

        await service.check_all_time_low_prices()


class TestSendNotifications:
    async def test_send_free_games_with_dicts(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        games = [
            {
                "title": "Freebie",
                "store": "Epic Games",
                "duration": None,
                "original_price": "$20",
                "thumbnail": "https://x",
            }
        ]

        await service.send_free_games_notification("1", games)

        channel = service.bot.get_channel(1000)
        assert len(channel.sent) == 1
        embed = channel.sent[0]["kwargs"]["embed"]
        assert "Freebie" in embed.fields[0].name

    async def test_send_free_games_with_deal_objects(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        deal = deal_module.Deal(title="Deal Freebie", store="GOG", price="Free", is_free=True)

        await service.send_free_games_notification("1", [deal])

        embed = service.bot.get_channel(1000).sent[0]["kwargs"]["embed"]
        assert "Deal Freebie" in embed.fields[0].name

    async def test_send_free_games_without_channel_is_noop(self, service):
        await service.send_free_games_notification("missing", [{"title": "x"}])

        assert service.bot.get_channel(1000).sent == []

    async def test_send_free_games_handles_unknown_channel(self, service):
        service.subscribed_users = {"1": {"channel_id": 9999, "region": "us", "types": ["free"]}}

        await service.send_free_games_notification("1", [{"title": "x"}])

    async def test_send_free_games_send_failure_is_swallowed(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        channel = service.bot.get_channel(1000)

        async def boom(*args, **kwargs):
            raise RuntimeError("network")

        channel.send = boom

        await service.send_free_games_notification("1", [{"title": "x"}])

    async def test_wishlist_notification_success(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}

        assert await service.send_wishlist_discount_notification("1", make_deal()) is True
        assert len(service.bot.get_channel(1000).sent) == 1

    async def test_wishlist_notification_with_deal_object(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}
        deal = deal_module.Deal(title="Deal", store="Steam", price="$5", thumbnail="https://x", genres="RPG")

        assert await service.send_wishlist_discount_notification("1", deal) is True

    async def test_wishlist_notification_missing_user(self, service):
        assert await service.send_wishlist_discount_notification("missing", make_deal()) is False

    async def test_wishlist_notification_missing_channel_id(self, service):
        service.subscribed_users = {"1": {"region": "us", "types": ["wishlist"]}}

        assert await service.send_wishlist_discount_notification("1", make_deal()) is False

    async def test_wishlist_notification_unknown_channel(self, service):
        service.subscribed_users = {"1": {"channel_id": 4242, "region": "us", "types": ["wishlist"]}}

        assert await service.send_wishlist_discount_notification("1", make_deal()) is False

    async def test_wishlist_notification_forbidden(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}

        async def boom(*args, **kwargs):
            raise discord.Forbidden(_response(), "missing permissions")

        service.bot.get_channel(1000).send = boom

        assert await service.send_wishlist_discount_notification("1", make_deal()) is False

    async def test_wishlist_notification_http_error(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}

        async def boom(*args, **kwargs):
            raise discord.HTTPException(_response(), "bad request")

        service.bot.get_channel(1000).send = boom

        assert await service.send_wishlist_discount_notification("1", make_deal()) is False

    async def test_wishlist_notification_generic_error(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["wishlist"]}}

        async def boom(*args, **kwargs):
            raise RuntimeError("boom")

        service.bot.get_channel(1000).send = boom

        assert await service.send_wishlist_discount_notification("1", make_deal()) is False

    async def test_all_time_low_notification_with_dict(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}

        await service.send_all_time_low_notification("1", make_deal(price="$5", duration="2 days"), [{"price": 10.0}])

        embed = service.bot.get_channel(1000).sent[0]["kwargs"]["embed"]
        assert "$10.0" in embed.fields[0].value

    async def test_all_time_low_notification_with_deal_object(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}
        deal = deal_module.Deal(title="Deal", store="Steam", price="$5", duration="", genres="", thumbnail="https://x")

        await service.send_all_time_low_notification("1", deal, [])

        assert len(service.bot.get_channel(1000).sent) == 1

    async def test_all_time_low_notification_without_channel(self, service):
        await service.send_all_time_low_notification("missing", make_deal(), [])

        assert service.bot.get_channel(1000).sent == []

    async def test_all_time_low_notification_send_failure(self, service):
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["all_time_low"]}}

        async def boom(*args, **kwargs):
            raise RuntimeError("boom")

        service.bot.get_channel(1000).send = boom

        await service.send_all_time_low_notification("1", make_deal(), [])


class TestHelpers:
    def test_get_user_wishlist(self, service):
        wishlist_module.wishlist_manager.wishlists = {"1": [{"title": "Hades"}]}

        assert service._get_user_wishlist("1") == [{"title": "Hades"}]
        assert service._get_user_wishlist("missing") == []

    def test_get_user_wishlist_error(self, service, monkeypatch):
        def boom(user_id):
            raise RuntimeError("broken")

        monkeypatch.setattr(wishlist_module.wishlist_manager, "get_wishlist", boom)

        assert service._get_user_wishlist("1") == []

    @pytest.mark.parametrize(
        "price,expected",
        [
            ("Diskon 50%", True),
            ("discount 20%", True),
            ("50% off", True),
            ("$9.99", False),
        ],
    )
    def test_has_discount(self, service, price, expected):
        assert service._has_discount({"price": price}) is expected


class TestServiceLifecycle:
    async def test_start_and_stop_service(self, monkeypatch):
        calls = []

        async def fake_loop():
            calls.append("loop")

        monkeypatch.setattr(notification_scheduler_module, "_notification_check_loop", fake_loop)

        task = await notification_scheduler_module.start_notification_service(FakeBot())
        await asyncio.sleep(0)

        assert notification_scheduler_module.notification_service is not None
        assert calls == ["loop"]
        assert task.done()

        notification_scheduler_module.stop_notification_service(task)
        assert task.cancelled() or task.done()

    def test_stop_service_accepts_none(self):
        notification_scheduler_module.stop_notification_service(None)

    async def test_check_loop_runs_checks_then_exits_on_cancel(self, service, monkeypatch):
        notification_scheduler_module.notification_service = service
        checks = []

        async def record(name):
            checks.append(name)

        monkeypatch.setattr(service, "check_free_games", lambda: record("free"))
        monkeypatch.setattr(service, "check_wishlist_discounts", lambda: record("wishlist"))
        monkeypatch.setattr(service, "check_all_time_low_prices", lambda: record("atl"))

        async def fake_sleep(seconds):
            raise asyncio.CancelledError

        monkeypatch.setattr(notification_scheduler_module.asyncio, "sleep", fake_sleep)

        with pytest.raises(asyncio.CancelledError):
            await notification_scheduler_module._notification_check_loop()

        assert checks == ["free", "wishlist", "atl"]

    async def test_check_loop_swallows_errors_then_cancels(self, service, monkeypatch):
        notification_scheduler_module.notification_service = service

        async def boom():
            raise RuntimeError("check failed")

        monkeypatch.setattr(service, "check_free_games", boom)

        async def fake_sleep(seconds):
            raise asyncio.CancelledError

        monkeypatch.setattr(notification_scheduler_module.asyncio, "sleep", fake_sleep)

        with pytest.raises(asyncio.CancelledError):
            await notification_scheduler_module._notification_check_loop()

    async def test_check_loop_without_service(self, monkeypatch):
        notification_scheduler_module.notification_service = None

        async def fake_sleep(seconds):
            raise asyncio.CancelledError

        monkeypatch.setattr(notification_scheduler_module.asyncio, "sleep", fake_sleep)

        with pytest.raises(asyncio.CancelledError):
            await notification_scheduler_module._notification_check_loop()


def _response():
    """Build a minimal aiohttp-like response for discord exception constructors."""
    import types

    return types.SimpleNamespace(status=403, reason="Forbidden", headers={})


def test_fake_user_str():
    assert str(FakeUser(user_id=7, name="seven")) == "seven"
