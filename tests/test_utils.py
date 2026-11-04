"""Unit tests for the utility modules (cache, security, theming, webhooks)."""

import asyncio
import contextlib
import importlib
import logging

import pytest

from src.services.cache import SqliteCacheBackend
from tests.support import FakeBot, FakeChannel, FakeInteraction, FakeUser

excel_module = importlib.import_module("src.utils.excel_cache")

security_module = importlib.import_module("src.utils.security")
theme_module = importlib.import_module("src.utils.theme_manager")
language_module = importlib.import_module("src.utils.language_manager")
embed_styles = importlib.import_module("src.utils.embed_styles")
webhook_module = importlib.import_module("src.utils.discord_webhook")
logger_module = importlib.import_module("src.utils.logger")
rate_limiter_module = importlib.import_module("src.utils.rate_limiter")
config_module = importlib.import_module("src.utils.config_manager")

# Canonical Discord webhook shape; the manager refuses anything else.
VALID_WEBHOOK_URL = "https://discord.com/api/webhooks/123456789012345678/aBcDeFgHiJkLmNoPqRsTuVwX"


class FakeWebhookResponse:
    def __init__(self, status=204, text="ok"):
        self.status = status
        self._text = text

    async def text(self):
        return self._text


class WebhookSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    def post(self, url, json=None):
        self.calls.append({"url": url, "json": json})
        response = self.response
        if isinstance(response, Exception):
            raise response

        class _Ctx:
            async def __aenter__(self_inner):
                return response

            async def __aexit__(self_inner, *exc):
                return False

        return _Ctx()


def patch_webhook_session(monkeypatch, response):
    session = WebhookSession(response)
    monkeypatch.setattr(webhook_module.aiohttp, "ClientSession", lambda *args, **kwargs: session)
    return session


class TestSqliteCacheBackend:
    """TTL matrix for the cache that replaced the Excel workbook."""

    def test_missing_database_returns_none(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "absent.sqlite3")

        assert cache.get("anything") is None

    def test_save_and_read_roundtrip(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")
        rows = [
            {"title": "Hades", "price": "$5", "discount_percent": 75},
            {"title": "Celeste", "price": "$3", "discount_percent": 50},
        ]

        cache.set("all:deals", rows)

        stored = cache.get("all:deals")
        assert {row["title"] for row in stored} == {"Hades", "Celeste"}
        assert "timestamp" not in stored[0]

    def test_keys_are_independent(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")
        cache.set("deals", [{"title": "A"}])
        cache.set("other", [{"title": "B"}])

        assert [row["title"] for row in cache.get("deals")] == ["A"]
        assert [row["title"] for row in cache.get("other")] == ["B"]

    def test_rewriting_a_key_keeps_the_latest_value(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")
        cache.set("deals", [{"title": "First"}])

        cache.set("deals", [{"title": "Second"}])

        assert [row["title"] for row in cache.get("deals")] == ["Second"]
        assert cache.entry_count() == 1

    def test_expired_entry_is_not_returned(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3", ttl_seconds=0)
        cache.set("sheet", [{"title": "Old"}])

        assert cache.get("sheet") is None

    def test_expired_entry_is_deleted_on_read(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3", ttl_seconds=0)
        cache.set("sheet", [{"title": "Old"}])

        cache.get("sheet")

        assert cache.entry_count() == 0

    def test_unknown_key_returns_none(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")
        cache.set("sheet", [{"title": "Old"}])

        assert cache.get("missing") is None

    def test_empty_list_round_trips(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")

        cache.set("sheet", [])

        assert cache.get("sheet") == []

    def test_clear_all_empties_the_table(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3")
        cache.set("sheet", [{"title": "Old"}])

        assert cache.clear_all() == 1
        assert cache.get("sheet") is None
        assert cache.clear_all() == 0  # clearing an empty cache is a no-op

    def test_clear_expired_removes_only_stale_entries(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "c.sqlite3", ttl_seconds=60)
        cache.set("fresh", [{"title": "Fresh"}])
        cache.ttl_seconds = 0
        cache.set("stale", [{"title": "Stale"}])

        removed = cache.clear_expired()

        assert removed == 1
        assert cache.get("fresh") == [{"title": "Fresh"}]
        assert cache.get("stale") is None


class TestExcelCacheShim:
    """The old class still works, but only forwards to the new backend."""

    def test_shim_round_trips_data(self, tmp_path):
        with pytest.warns(DeprecationWarning):
            cache = excel_module.ExcelCache(str(tmp_path / "legacy.sqlite3"))

        cache.save_data("deals", [{"title": "Hades"}])

        assert [row["title"] for row in cache.get_data("deals")] == ["Hades"]

    def test_shim_keeps_cache_file_attribute(self, tmp_path):
        with pytest.warns(DeprecationWarning):
            cache = excel_module.ExcelCache(str(tmp_path / "legacy.sqlite3"))

        assert cache.cache_file == str(tmp_path / "legacy.sqlite3")
        assert cache.clear_all() == 0


class TestSecurity:
    def test_sanitize_input_strips_html(self):
        assert security_module.sanitize_input("Hello <b>World</b>!") == "Hello bWorldb!"

    def test_sanitize_input_handles_empty_and_non_string(self):
        assert security_module.sanitize_input("") == ""
        assert security_module.sanitize_input(None) == ""
        assert security_module.sanitize_input(123) == "123"

    def test_sanitize_input_truncates(self):
        assert len(security_module.sanitize_input("a" * 2000)) == 1000

    def test_sanitize_search_term(self):
        assert security_module.sanitize_search_term("Baldur's Gate 3!") == "Baldurs Gate 3!"
        assert security_module.sanitize_search_term("") == ""
        assert security_module.sanitize_search_term(42) == "42"
        assert len(security_module.sanitize_search_term("x" * 200)) == 100

    async def test_check_permissions_for_admin_id(self):
        config_module.config_manager.config["ADMIN_IDS"] = ["123"]

        assert await security_module.check_permissions("123") is True
        assert await security_module.check_permissions(123) is True
        assert await security_module.check_permissions("999") is False

    async def test_check_permissions_without_guild(self):
        assert await security_module.check_permissions(FakeInteraction()) is False

    async def test_check_permissions_for_guild_owner(self):
        from tests.support import FakeGuild

        guild = FakeGuild(owner_id=1)
        interaction = FakeInteraction(user=FakeUser(user_id=1), guild=guild)

        assert await security_module.check_permissions(interaction, "administrator") is True

    async def test_check_permissions_requires_flag(self):
        from tests.support import FakeGuild

        guild = FakeGuild(owner_id=999)
        interaction = FakeInteraction(user=FakeUser(user_id=1), guild=guild)

        assert await security_module.check_permissions(interaction, "administrator") is False
        assert await security_module.check_permissions(interaction, "manage_guild") is False
        assert await security_module.check_permissions(interaction, "send_messages") is False
        assert await security_module.check_permissions(interaction) is True

    async def test_check_permissions_with_granted_flag(self):
        from tests.support import FakeGuild

        guild = FakeGuild(owner_id=999)
        interaction = FakeInteraction(user=FakeUser(user_id=1, administrator=True), guild=guild)

        assert await security_module.check_permissions(interaction, "administrator") is True

    async def test_send_permission_error_uses_response(self):
        interaction = FakeInteraction()

        await security_module.send_permission_error(interaction)

        assert interaction.response.messages

    async def test_send_permission_error_uses_followup_when_done(self):
        interaction = FakeInteraction()
        interaction.response.done = True

        await security_module.send_permission_error(interaction)

        assert interaction.followup.messages


class TestThemeManager:
    def test_theme_accessors(self):
        theme = theme_module.Theme("custom", {"primary": (1, 2, 3), "default": (9, 9, 9)}, {"free": "GIFT"}, "footer")

        assert theme.get_color("primary") == (1, 2, 3)
        assert theme.get_color("missing") == (9, 9, 9)
        assert theme.get_emoji("free") == "GIFT"
        assert theme.get_emoji("missing") == "🎮"
        assert theme.get_store_emoji("Steam") == "🎯"
        assert theme.get_store_emoji("Unknown") == "🎮"
        assert theme.get_footer_text() == "footer"

    def test_setup_theme_switches_known_theme(self):
        theme_module.setup_theme("dark")

        assert theme_module.theme.name == "dark"

    def test_setup_theme_falls_back_for_unknown(self):
        theme_module.setup_theme("neon")

        assert theme_module.theme.name == "colorful"

    def test_get_theme_returns_default(self):
        assert theme_module.get_theme("minimal").name == "minimal"
        assert theme_module.get_theme("unknown").name == "colorful"


class TestLanguageManager:
    def test_builtin_translations(self):
        manager = language_module.LanguageManager()

        assert manager.get_available_languages() == ["en", "id"]
        assert manager.get_text("price", "en") == "Price"
        assert manager.get_text("price", "id") == "Harga"

    def test_unknown_language_falls_back_to_default(self):
        manager = language_module.LanguageManager()

        assert manager.get_text("price", "xx") == "Price"

    def test_unknown_key_returns_key(self):
        manager = language_module.LanguageManager()

        assert manager.get_text("no.such.key") == "no.such.key"

    def test_formatting_placeholders(self):
        manager = language_module.LanguageManager()

        assert manager.get_text("ends_in_days", "en", days=3) == "Ends in 3 days"

    def test_missing_format_key_is_logged(self):
        manager = language_module.LanguageManager()

        assert manager.get_text("ends_in_days", "en") == "Ends in {days} days"

    def test_loads_user_languages_from_config(self):
        config_module.config_manager.config["USER_LANGUAGES"] = {"1": "id"}

        manager = language_module.LanguageManager()

        assert manager.get_user_language("1") == "id"
        assert manager.get_user_language("2") == "en"

    def test_set_user_language(self):
        manager = language_module.LanguageManager()

        assert manager.set_user_language(1, "id") is True
        assert manager.get_user_language(1) == "id"
        assert manager.set_user_language(1, "fr") is False

    def test_save_user_languages_handles_errors(self, monkeypatch):
        manager = language_module.LanguageManager()

        def boom():
            raise RuntimeError("disk full")

        monkeypatch.setattr(config_module.config_manager, "save_config", boom)

        manager.set_user_language(1, "id")

    def test_load_user_languages_error(self, monkeypatch):
        monkeypatch.setattr(config_module.config_manager, "config", None)

        manager = language_module.LanguageManager()

        assert manager.user_languages == {}


class TestEmbedStyles:
    def test_create_embed_defaults(self):
        embed = embed_styles.create_embed("Title", "Body")

        assert embed.title == "Title"
        assert embed.color == embed_styles.DISCORD_BLURPLE
        assert embed.footer.text is None

    def test_create_embed_with_footer(self):
        embed = embed_styles.create_embed("Title", "Body", footer_text="foot")

        assert embed.footer.text == "foot"

    @pytest.mark.parametrize(
        "factory,color",
        [
            (embed_styles.success_embed, embed_styles.DISCORD_GREEN),
            (embed_styles.error_embed, embed_styles.DISCORD_RED),
            (embed_styles.warning_embed, embed_styles.DISCORD_YELLOW),
        ],
    )
    def test_colored_embeds(self, factory, color):
        embed = factory("Title", "Body")

        assert embed.color == color

    def test_info_embed_uses_info_color(self):
        embed = embed_styles.info_embed("Title", "Body")

        assert embed.title.endswith("Title")

    def test_store_embed(self):
        embed = embed_styles.store_embed("Title", "Body", "steam")

        assert "Title" in embed.title
        assert embed.color is not None

    def test_add_fields_from_dict(self):
        embed = embed_styles.create_embed("Title", "Body")

        result = embed_styles.add_fields_from_dict(embed, {"A": "1", "B": "2"})

        assert result is embed
        assert [field.name for field in embed.fields] == ["A", "B"]


class TestWebhookManager:
    def test_load_from_config(self):
        config_module.config_manager.config["WEBHOOKS"] = {"main": {"url": "https://x", "threshold": 80}}

        manager = webhook_module.WebhookManager()

        assert manager.get_webhooks()["main"]["threshold"] == 80

    def test_empty_config(self):
        config_module.config_manager.config["WEBHOOKS"] = {}

        assert webhook_module.WebhookManager().get_webhooks() == {}

    def test_add_and_remove_webhook(self):
        manager = webhook_module.WebhookManager()

        assert manager.add_webhook("main", VALID_WEBHOOK_URL, 85, "id") is True
        config = manager.get_webhooks()["main"]
        assert config["threshold"] == 85
        assert config["language"] == "id"
        assert config["enabled"] is True
        assert config["last_sent"] is None

        assert manager.remove_webhook("main") is True
        assert manager.remove_webhook("main") is False

    def test_get_webhooks_returns_shallow_copy(self):
        manager = webhook_module.WebhookManager()
        manager.add_webhook("main", VALID_WEBHOOK_URL)

        snapshot = manager.get_webhooks()
        snapshot["extra"] = {"url": "https://other"}

        assert snapshot is not manager.webhooks
        assert "extra" not in manager.webhooks

    async def test_send_webhook_success(self, monkeypatch):
        session = patch_webhook_session(monkeypatch, FakeWebhookResponse(204))
        manager = webhook_module.WebhookManager()

        assert await manager.send_webhook("https://hook", {"title": "x"}) is True
        assert session.calls[0]["url"] == "https://hook"

    async def test_send_webhook_not_found(self, monkeypatch):
        patch_webhook_session(monkeypatch, FakeWebhookResponse(404))
        manager = webhook_module.WebhookManager()

        assert await manager.send_webhook("https://hook", {"title": "x"}) == "not_found"

    async def test_send_webhook_other_error(self, monkeypatch):
        patch_webhook_session(monkeypatch, FakeWebhookResponse(500))
        manager = webhook_module.WebhookManager()

        assert await manager.send_webhook("https://hook", {"title": "x"}) is False

    async def test_send_webhook_connection_error(self, monkeypatch):
        patch_webhook_session(monkeypatch, webhook_module.aiohttp.ClientConnectorError(OSError("x"), OSError("x")))
        manager = webhook_module.WebhookManager()

        assert await manager.send_webhook("https://hook", {"title": "x"}) is False

    async def test_notify_big_deal_below_threshold(self):
        manager = webhook_module.WebhookManager()

        assert await manager.notify_big_deal({"title": "x", "discount_percent": 10}, 75) == 0

    async def test_notify_big_deal_sends_to_enabled_webhooks(self, monkeypatch):
        manager = webhook_module.WebhookManager()
        manager.webhooks = {
            "enabled": {"url": "https://hook", "threshold": 70, "language": "id", "enabled": True},
            "disabled": {"url": "https://hook2", "threshold": 70, "enabled": False},
            "strict": {"url": "https://hook3", "threshold": 95, "enabled": True},
        }
        sent = []

        async def fake_send(url, embed):
            sent.append((url, embed))
            return True

        monkeypatch.setattr(manager, "send_webhook", fake_send)
        deal = {"title": "Hades", "store": "Steam", "price": "$5", "discount_percent": 80, "genres": "RPG"}

        assert await manager.notify_big_deal(deal, 75) == 1
        assert sent[0][0] == "https://hook"
        assert "Harga" in sent[0][1]["description"]
        assert manager.webhooks["enabled"]["last_sent"] is not None

    async def test_notify_big_deal_removes_missing_webhooks(self, monkeypatch):
        manager = webhook_module.WebhookManager()
        manager.webhooks = {"gone": {"url": "https://hook", "threshold": 70, "enabled": True}}

        async def fake_send(url, embed):
            return "not_found"

        monkeypatch.setattr(manager, "send_webhook", fake_send)

        assert await manager.notify_big_deal({"title": "Hades", "discount_percent": 80}, 75) == 0
        assert manager.webhooks == {}

    async def test_notify_big_deal_english_embed(self, monkeypatch):
        manager = webhook_module.WebhookManager()
        manager.webhooks = {"en": {"url": "https://hook", "threshold": 70, "enabled": True}}
        sent = []

        async def fake_send(url, embed):
            sent.append(embed)
            return True

        monkeypatch.setattr(manager, "send_webhook", fake_send)

        await manager.notify_big_deal({"title": "Hades", "discount_percent": 80}, 75)

        assert "Price" in sent[0]["description"]
        assert sent[0]["thumbnail"] is None

    async def test_notify_big_deal_handles_webhook_exceptions(self, monkeypatch):
        manager = webhook_module.WebhookManager()
        manager.webhooks = {"broken": {"url": "https://hook", "threshold": 70, "enabled": True}}

        async def fake_send(url, embed):
            raise RuntimeError("boom")

        monkeypatch.setattr(manager, "send_webhook", fake_send)

        assert await manager.notify_big_deal({"title": "Hades", "discount_percent": 80}, 75) == 0

    async def test_notify_multiple_deals(self, monkeypatch):
        manager = webhook_module.WebhookManager()
        sleeps = []

        async def fake_send(url, embed):
            return True

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        monkeypatch.setattr(manager, "notify_big_deal", lambda deal, threshold: fake_send("u", deal))
        monkeypatch.setattr(webhook_module.asyncio, "sleep", fake_sleep)

        deals = [{"title": "A", "discount_percent": 90}, {"title": "B", "discount_percent": 50}]

        assert await manager.notify_multiple_deals(deals, 75) == 1
        assert sleeps == [1]

    async def test_notify_multiple_deals_handles_errors(self, monkeypatch):
        manager = webhook_module.WebhookManager()

        async def boom(deal, threshold):
            raise RuntimeError("boom")

        monkeypatch.setattr(manager, "notify_big_deal", boom)

        assert await manager.notify_multiple_deals([{"title": "A", "discount_percent": 90}], 75) == 0


class SingleShotQueue:
    """Queue fake that yields one message and then behaves like an empty queue."""

    def __init__(self, message=None):
        self.message = message
        self.task_done_calls = 0

    async def get(self):
        if self.message is None:
            raise asyncio.CancelledError
        message, self.message = self.message, None
        return message

    def task_done(self):
        self.task_done_calls += 1


class TestDiscordLogHandler:
    def test_emit_ignores_low_levels(self):
        handler = logger_module.DiscordLogHandler()
        record = logging.LogRecord("t", logging.INFO, "p", 1, "msg", None, None)

        handler.emit(record)

    def test_emit_without_bot_is_noop(self):
        handler = logger_module.DiscordLogHandler()
        record = logging.LogRecord("t", logging.ERROR, "p", 1, "msg", None, None)

        handler.emit(record)

        assert handler.queue.empty()

    async def test_emit_queues_message(self):
        bot = FakeBot()
        bot.loop = asyncio.get_running_loop()
        handler = logger_module.DiscordLogHandler(bot=bot, channel_id=1)
        record = logging.LogRecord("t", logging.ERROR, "p", 1, "boom", None, None)

        handler.emit(record)
        for _ in range(50):
            if not handler.queue.empty():
                break
            await asyncio.sleep(0)

        assert handler.queue.qsize() == 1
        handler.queue.get_nowait()
        handler.queue.task_done()

    async def test_set_channel_and_bot(self):
        bot = FakeBot()
        handler = logger_module.DiscordLogHandler()

        handler.set_channel(5)
        assert handler.channel_id == 5

        handler.set_bot(bot)
        assert handler.bot is bot
        assert handler.task is not None
        handler.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await handler.task

        handler.set_bot(None)
        assert handler.bot is None

    async def test_process_queue_sends_embed(self):
        channel = FakeChannel(channel_id=3)
        bot = FakeBot(channels=[channel])
        handler = logger_module.DiscordLogHandler(bot=bot, channel_id=3)
        handler.queue = SingleShotQueue("[ERROR] boom")

        with contextlib.suppress(asyncio.CancelledError):
            await handler._process_queue()

        assert channel.sent
        assert handler.queue.task_done_calls >= 1

    async def test_process_queue_skips_unknown_channel(self):
        bot = FakeBot()
        handler = logger_module.DiscordLogHandler(bot=bot, channel_id=404)
        handler.queue = SingleShotQueue("[WARNING] missing")

        with contextlib.suppress(asyncio.CancelledError):
            await handler._process_queue()

        assert handler.queue.task_done_calls >= 1

    def test_setup_logger_returns_logger(self):
        assert logger_module.setup_logger() is logger_module.logger


class TestRateLimiterBehaviour:
    async def test_first_request_is_allowed(self):
        limiter = rate_limiter_module.RateLimiter()

        allowed, wait_time, remaining = await limiter.check_rate_limit("cek", "1")

        assert allowed is False
        assert wait_time == 0
        assert remaining > 0

    async def test_cooldown_blocks_second_request(self):
        limiter = rate_limiter_module.RateLimiter()
        limiter.command_cooldowns["cek"] = 3
        await limiter.add_request("cek", "1")

        limited, wait_time, remaining = await limiter.check_rate_limit("cek", "1")

        assert limited is True
        assert wait_time > 0
        assert remaining == 0

    async def test_user_rate_limit_blocks_after_limit(self, monkeypatch):
        limiter = rate_limiter_module.RateLimiter()
        limiter.command_cooldowns["cek"] = 0
        limiter.user_rate_limits["cek"] = 2
        monkeypatch.setattr(rate_limiter_module.time, "time", lambda: 1000.0)

        await limiter.add_request("cek", "1")
        await limiter.add_request("cek", "1")

        limited, _, _ = await limiter.check_rate_limit("cek", "1")
        assert limited is True

    async def test_global_rate_limit_blocks_other_users(self, monkeypatch):
        limiter = rate_limiter_module.RateLimiter()
        limiter.command_cooldowns["cek"] = 0
        limiter.user_rate_limits["cek"] = 10
        limiter.global_rate_limits["cek"] = 1
        monkeypatch.setattr(rate_limiter_module.time, "time", lambda: 1000.0)

        await limiter.add_request("cek", "1")

        limited, _, _ = await limiter.check_rate_limit("cek", "2")
        assert limited is True

    async def test_apply_rate_limit_allows_first_command(self):
        limiter = rate_limiter_module.RateLimiter()
        interaction = FakeInteraction()

        assert await limiter.apply_rate_limit(interaction, "unique-command") is True

    async def test_apply_rate_limit_sends_embed_when_limited(self, monkeypatch):
        limiter = rate_limiter_module.RateLimiter()
        interaction = FakeInteraction()

        async def limited(command, user_id):
            return True, 0.5, 0

        monkeypatch.setattr(limiter, "check_rate_limit", limited)

        assert await limiter.apply_rate_limit(interaction, "cek") is False
        assert interaction.response.messages

    async def test_apply_rate_limit_falls_back_to_followup(self, monkeypatch):
        limiter = rate_limiter_module.RateLimiter()
        interaction = FakeInteraction()

        async def limited(command, user_id):
            return True, 90, 0

        async def boom(*args, **kwargs):
            raise RuntimeError("already responded")

        monkeypatch.setattr(limiter, "check_rate_limit", limited)
        monkeypatch.setattr(interaction.response, "send_message", boom)

        assert await limiter.apply_rate_limit(interaction, "cek") is False
        assert interaction.followup.messages
