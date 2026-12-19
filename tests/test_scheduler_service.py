"""Unit tests for the pagination view and the daily update scheduler."""

import asyncio
import importlib

import discord
import pytest

from tests.support import FakeBot, FakeChannel, FakeGuild, FakeInteraction, FakeMessage, async_setter, make_deal

scheduler_module = importlib.import_module("src.services.scheduler")
pagination_module = importlib.import_module("src.ui.pagination")
config_module = importlib.import_module("src.utils.config_manager")
deal_filters_module = importlib.import_module("src.services.deal_filters")
cache_module = importlib.import_module("src.services.cache")


class TestPaginationView:
    def _embeds(self):
        return [discord.Embed(title=f"Page {index}") for index in range(3)]

    def test_first_page_disables_previous(self):
        view = pagination_module.PaginationView(self._embeds())
        buttons = {button.custom_id: button for button in view.children}

        assert buttons["prev"].disabled is True
        assert buttons["next"].disabled is False

    async def test_next_button_advances(self):
        view = pagination_module.PaginationView(self._embeds())
        interaction = FakeInteraction()

        await pagination_module.PaginationView.next_button(view, interaction, None)

        assert view.current_page == 1
        assert interaction.response.edits

    async def test_previous_button_goes_back(self):
        view = pagination_module.PaginationView(self._embeds())
        view.current_page = 2
        view.update_buttons()
        interaction = FakeInteraction()

        await pagination_module.PaginationView.previous_button(view, interaction, None)

        assert view.current_page == 1

    async def test_previous_on_first_page_defers(self):
        view = pagination_module.PaginationView(self._embeds())
        interaction = FakeInteraction()

        await pagination_module.PaginationView.previous_button(view, interaction, None)

        assert view.current_page == 0
        assert interaction.response.deferred is True

    async def test_next_on_last_page_defers(self):
        view = pagination_module.PaginationView(self._embeds())
        view.current_page = 2
        view.update_buttons()
        interaction = FakeInteraction()

        await pagination_module.PaginationView.next_button(view, interaction, None)

        assert view.current_page == 2
        assert interaction.response.deferred is True

    async def test_timeout_disables_buttons(self):
        view = pagination_module.PaginationView(self._embeds())
        message = FakeMessage()
        view.message = message

        await view.on_timeout()

        assert all(button.disabled for button in view.children)
        assert message.edits

    async def test_timeout_without_message(self):
        view = pagination_module.PaginationView(self._embeds())
        view.message = None

        await view.on_timeout()

        assert all(button.disabled for button in view.children)

    async def test_timeout_swallows_edit_errors(self):
        view = pagination_module.PaginationView(self._embeds())

        class BrokenMessage:
            async def edit(self, **kwargs):
                raise RuntimeError("gone")

        view.message = BrokenMessage()

        await view.on_timeout()


class TestSendDailyUpdateToChannel:
    async def test_english_message(self):
        channel = FakeChannel()

        await scheduler_module.send_daily_update_to_channel(channel, [make_deal() for _ in range(6)], "us", "en")

        embed = channel.sent[0]["kwargs"]["embed"]
        assert embed.title == "🎮 Daily Game Deals Update"
        assert "and 1 more deals" in embed.footer.text

    async def test_indonesian_message(self):
        channel = FakeChannel()

        await scheduler_module.send_daily_update_to_channel(channel, [make_deal()], "id", "id")

        embed = channel.sent[0]["kwargs"]["embed"]
        assert embed.title == "🎮 Update Promo Game Harian"
        assert embed.footer.text == "Region: ID • Ketik /cek untuk daftar lengkap"

    async def test_store_emoji_mapping(self):
        channel = FakeChannel()
        deals = [make_deal(store="Epic Games"), make_deal(store="GOG"), make_deal(store="Origin")]

        await scheduler_module.send_daily_update_to_channel(channel, deals, "us", "en")

        embed = channel.sent[0]["kwargs"]["embed"]
        assert [field.name[0] for field in embed.fields] == ["🌟", "🎲", "🏪"]

    async def test_tier_suffix_and_order_for_mixed_batch(self):
        channel = FakeChannel()
        deals = deal_filters_module.sort_by_tier_then_discount(
            [
                make_deal(title="Unknown 94%", discount_percent=94, tier="C", review_count=600),
                make_deal(title="Borderlands 2", discount_percent=90, tier="S", review_count=123_456),
                make_deal(title="Dying Light", discount_percent=85, tier="A", review_count=12_500),
            ]
        )

        await scheduler_module.send_daily_update_to_channel(channel, deals, "id", "id")

        embed = channel.sent[0]["kwargs"]["embed"]
        assert [field.name.split(" ", 1)[1] for field in embed.fields] == [
            "**Borderlands 2**",
            "**Dying Light**",
            "**Unknown 94%**",
        ]
        assert "> ⭐ **S** · 123k ulasan" in embed.fields[0].value
        assert "> ⭐ **A** · 12.5k ulasan" in embed.fields[1].value
        assert "> ⭐ **C** · 600 ulasan" in embed.fields[2].value

    async def test_rows_without_review_data_stay_one_line(self):
        """A push row is one quoted line plus the quality line when the store reports one."""
        channel = FakeChannel()
        deals = [make_deal(title="GOG Game", store="GOG"), make_deal(title="Epic Game", store="Epic Games")]

        await scheduler_module.send_daily_update_to_channel(channel, deals, "us", "en")

        embed = channel.sent[0]["kwargs"]["embed"]
        assert [field.value for field in embed.fields] == [
            "> 💰 **$9.99** · 🔥 **-50%** · 🎲 GOG",
            "> 💰 **$9.99** · 🔥 **-50%** · 🌟 Epic Games",
        ]

    async def test_push_row_and_cek_row_share_the_layout(self):
        """The push hides genres, the listing shows them; the price/store line is identical."""
        from src.services.notification_formatter import deal_row

        channel = FakeChannel()
        deal = make_deal(title="Borderlands 2", store="Steam", price="$1.99", discount_percent=90)
        deal.update({"tier": "S", "review_count": 123_456, "store_link": "https://store.steampowered.com/app/49520"})

        await scheduler_module.send_daily_update_to_channel(channel, [deal], "us", "en")

        embed = channel.sent[0]["kwargs"]["embed"]
        _, listing_value = deal_row(deal, "en")
        push_value = embed.fields[0].value
        assert push_value == listing_value.split("\n")[0] + "\n> ⭐ **S** · 123k reviews"
        assert embed.fields[0].name.startswith("🎮 [**Borderlands 2**](https://store.steampowered.com/app/49520)")

    async def test_empty_deals_send_nothing(self):
        channel = FakeChannel()

        await scheduler_module.send_daily_update_to_channel(channel, [], "us")

        assert channel.sent == []

    async def test_send_failure_is_raised(self):
        channel = FakeChannel()

        async def boom(*args, **kwargs):
            raise RuntimeError("no permission")

        channel.send = boom

        with pytest.raises(RuntimeError):
            await scheduler_module.send_daily_update_to_channel(channel, [make_deal()], "us")


class TestSendDailyUpdate:
    async def test_no_subscribed_channels_exits_early(self):
        await scheduler_module.send_daily_update(FakeBot())

    async def test_sends_to_subscribed_channels(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"111": {"region": "us", "language": "en"}}
        notified = []

        async def fake_fetch(region=None, limit=None, **kwargs):
            return [make_deal(discount_percent=80)] if region == "us" else []

        async def fake_webhook(deals, threshold):
            notified.append((len(deals), threshold))

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(scheduler_module.webhook_manager, "notify_multiple_deals", fake_webhook)

        await scheduler_module.send_daily_update(bot)
        await asyncio.sleep(0)

        assert len(channel.sent) == 1
        assert notified == [(1, 75)]

    async def test_unknown_channel_is_dropped_from_config(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {
            "111": {"region": "us", "language": "en"},
            "222": {"region": "us", "language": "en"},
        }
        subscribed = config_module.config_manager.config["SUBSCRIBED_CHANNELS"]

        async def fake_fetch(**kwargs):
            return [make_deal()]

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)

        await scheduler_module.send_daily_update(bot)

        # Removing an entry while iterating aborts the loop, but the removal is kept.
        assert "222" not in subscribed

    async def test_no_deals_found_returns(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"111": {"region": "us"}}

        async def fake_fetch(**kwargs):
            return []

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)

        await scheduler_module.send_daily_update(bot)

        assert channel.sent == []

    async def test_fetch_errors_are_handled(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"111": {"region": "us"}}

        async def fake_fetch(**kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)

        await scheduler_module.send_daily_update(bot)

        assert channel.sent == []

    async def test_daily_update_warms_the_cek_cache(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"111": {"region": "us", "language": "en"}}
        stored = {}

        async def fake_fetch(region=None, **kwargs):
            if region != "us":
                return []
            return [make_deal(discount_percent=80), make_deal(discount_percent=20)]

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(cache_module.deal_cache, "aset", async_setter(stored))

        await scheduler_module.send_daily_update(bot)
        await asyncio.sleep(0)

        key = scheduler_module.deal_cache_key("us", config_module.config_manager.get_min_discount())
        # Only rows at or above the discount floor: the unfiltered daily list is not a /cek listing.
        assert [deal["discount_percent"] for deal in stored[key]] == [80]

    async def test_missing_region_is_skipped(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {"111": {"region": "jp"}}

        async def fake_fetch(region=None, **kwargs):
            return [make_deal()] if region == "us" else []

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)

        await scheduler_module.send_daily_update(bot)

        assert channel.sent == []


class TestDailyUpdateLoop:
    async def test_loop_cancels_cleanly(self, monkeypatch):
        async def fake_sleep(seconds):
            raise asyncio.CancelledError

        monkeypatch.setattr(scheduler_module.asyncio, "sleep", fake_sleep)

        # Cancellation is logged and swallowed by the loop.
        await scheduler_module.daily_update_loop(FakeBot())

    async def test_loop_runs_update_then_cancels(self, monkeypatch):
        calls = []

        async def fake_sleep(seconds):
            if calls:
                raise asyncio.CancelledError
            calls.append(seconds)

        async def fake_update(bot):
            calls.append("update")

        monkeypatch.setattr(scheduler_module.asyncio, "sleep", fake_sleep)
        monkeypatch.setattr(scheduler_module, "send_daily_update", fake_update)

        await scheduler_module.daily_update_loop(FakeBot())

        assert "update" in calls

    async def test_loop_restarts_after_error(self, monkeypatch):
        calls = []

        async def fake_sleep(seconds):
            calls.append(seconds)
            if len(calls) == 1:
                return None
            raise asyncio.CancelledError

        async def fake_update(bot):
            raise RuntimeError("boom")

        monkeypatch.setattr(scheduler_module.asyncio, "sleep", fake_sleep)
        monkeypatch.setattr(scheduler_module, "send_daily_update", fake_update)

        # A cancellation raised inside the error handler cannot be caught by the
        # sibling handler of the same try, so it propagates to the caller.
        with pytest.raises(asyncio.CancelledError):
            await scheduler_module.daily_update_loop(FakeBot())

        assert calls[1] == 300


class TestTaskHandles:
    async def test_start_and_stop_daily_update(self, monkeypatch):
        started = []

        async def fake_loop(bot):
            started.append(bot)
            await asyncio.sleep(0)

        monkeypatch.setattr(scheduler_module, "daily_update_loop", fake_loop)

        task = scheduler_module.start_daily_update(FakeBot())
        await asyncio.sleep(0)

        assert started
        assert scheduler_module.scheduled_tasks["daily_update"] is task

        scheduler_module.stop_daily_update()
        assert "daily_update" not in scheduler_module.scheduled_tasks

    def test_stop_without_task_is_noop(self):
        scheduler_module.scheduled_tasks.pop("daily_update", None)

        scheduler_module.stop_daily_update()

        assert "daily_update" not in scheduler_module.scheduled_tasks


def test_fake_guild_smoke():
    guild = FakeGuild(channels=[FakeChannel()])

    assert guild.member_count == 7
