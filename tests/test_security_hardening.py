"""Regression tests for the audit hardening pass.

Covers the security and correctness fixes that came out of the full-codebase
review: bot-wide admin gating, token persistence, the /setdiscount wiring,
credential redaction in /reload_config, webhook URL validation, the daily-update
iteration bug and the duplicated wishlist singleton.
"""

import asyncio
import importlib
import json

import pytest

from tests.support import (
    FakeBot,
    FakeChannel,
    FakeGuild,
    FakeInteraction,
    FakeUser,
    call_command,
    make_deal,
)

security_module = importlib.import_module("src.utils.security")
config_module = importlib.import_module("src.utils.config_manager")
webhook_module = importlib.import_module("src.utils.discord_webhook")
scheduler_module = importlib.import_module("src.services.scheduler")
settings_module = importlib.import_module("src.cogs.settings_commands")
wishlist_module = importlib.import_module("src.services.wishlist")
wishlist_cog_module = importlib.import_module("src.cogs.wishlist_commands")

CANONICAL_WEBHOOK = "https://discord.com/api/webhooks/123456789012345678/aBcDeFgHiJkLmNoPqRsTuVwX"


def make_interaction(user_id=1, guild=None, **permissions):
    """Build an interaction for ``user_id`` with the given guild permissions."""
    user = FakeUser(user_id=user_id, **permissions)
    return FakeInteraction(user=user, guild=guild or FakeGuild(owner_id=999))


class TestGlobalAdminGate:
    """Global commands must be gated by the bot-wide ADMIN_IDS list."""

    async def test_admin_ids_member_allowed_without_guild_permissions(self):
        config_module.config_manager.config["ADMIN_IDS"] = ["7"]

        assert await security_module.check_global_permissions(make_interaction(user_id=7)) is True

    async def test_guild_administrator_denied_when_not_operator(self):
        config_module.config_manager.config["ADMIN_IDS"] = ["7"]

        assert await security_module.check_global_permissions(make_interaction(user_id=9, administrator=True)) is False

    async def test_empty_admin_ids_falls_back_to_guild_permissions(self):
        config_module.config_manager.config["ADMIN_IDS"] = []

        assert await security_module.check_global_permissions(make_interaction(user_id=9, administrator=True)) is True
        assert await security_module.check_global_permissions(make_interaction(user_id=9)) is False

    async def test_direct_message_is_denied(self):
        config_module.config_manager.config["ADMIN_IDS"] = ["7"]
        interaction = FakeInteraction(user=FakeUser(user_id=7), guild=None)

        assert await security_module.check_global_permissions(interaction) is False

    async def test_raw_user_id_is_checked_against_admin_ids(self):
        config_module.config_manager.config["ADMIN_IDS"] = ["7"]

        assert await security_module.check_global_permissions("7") is True
        assert await security_module.check_global_permissions(9) is False


class TestTokenNeverPersisted:
    """The Discord token must never end up in the git-tracked config.json."""

    def test_default_config_file_has_no_token(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "super-secret-token")

        manager = config_module.ConfigManager()

        assert "DISCORD_TOKEN" not in manager.config
        assert "DISCORD_TOKEN" not in json.loads((tmp_path / "config.json").read_text())

    def test_legacy_token_is_dropped_on_load(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "super-secret-token")
        (tmp_path / "config.json").write_text(json.dumps({"DISCORD_TOKEN": "legacy", "MIN_DISCOUNT": 40}))

        manager = config_module.ConfigManager()

        assert "DISCORD_TOKEN" not in manager.config
        assert manager.config["MIN_DISCOUNT"] == 40


class TestMinDiscountWiring:
    """/setdiscount has to drive the value used by the deal listing paths."""

    def test_config_value_used_when_env_is_absent(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "token")
        monkeypatch.delenv("MIN_DISCOUNT", raising=False)
        (tmp_path / "config.json").write_text(json.dumps({"MIN_DISCOUNT": 61}))

        manager = config_module.ConfigManager()

        assert manager.get_min_discount() == 61

    def test_environment_wins_over_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "token")
        monkeypatch.setenv("MIN_DISCOUNT", "42")
        (tmp_path / "config.json").write_text(json.dumps({"MIN_DISCOUNT": 61}))

        assert config_module.ConfigManager().get_min_discount() == 42

    @pytest.mark.parametrize(("value", "expected"), [(0, 1), (140, 100), ("bad", 50)])
    def test_values_are_clamped(self, value, expected):
        assert config_module.ConfigManager._coerce_min_discount(value) == expected

    async def test_setdiscount_updates_runtime_and_config(self, monkeypatch):
        monkeypatch.setattr(config_module.config_manager, "save_config", lambda: None)
        interaction = make_interaction(user_id=1)

        await call_command(
            settings_module.SettingsCog.setdiscount, settings_module.SettingsCog(FakeBot()), interaction, 65
        )

        assert config_module.config_manager.config["MIN_DISCOUNT"] == 65
        assert config_module.config_manager.get_min_discount() == 65


class TestReloadConfigHardening:
    async def test_reloaded_state_is_assigned_and_credentials_are_redacted(self, monkeypatch):
        monkeypatch.setattr(config_module.config_manager, "save_config", lambda: None)
        config_module.config_manager.config = {"ADMIN_IDS": ["1"], "WEBHOOKS": {"main": "https://secret"}}
        interaction = make_interaction(user_id=1)

        monkeypatch.setattr(
            config_module.config_manager,
            "_load_config",
            lambda: {"ADMIN_IDS": ["1"], "WEBHOOKS": {"main": "https://rotated-secret"}},
        )
        monkeypatch.setattr(config_module.config_manager, "_load_user_settings", lambda: {})

        await call_command(
            settings_module.SettingsCog.reload_config, settings_module.SettingsCog(FakeBot()), interaction
        )

        message = interaction.followup.messages[-1]["args"][0]
        assert "<redacted>" in message
        assert "rotated-secret" not in message
        assert "secret" not in message.replace("<redacted>", "")
        # Regression: the loaders' return value used to be discarded, so the
        # command never actually reloaded anything.
        assert config_module.config_manager.config == {
            "ADMIN_IDS": ["1"],
            "WEBHOOKS": {"main": "https://rotated-secret"},
        }


class TestWebhookUrlValidation:
    @pytest.mark.parametrize(
        "url",
        [
            "https://hook",
            "http://discord.com/api/webhooks/1/abc",
            "https://discord.com/api/webhooks/x/abc",
            "https://discord.com/api/webhooks/1/",
            "https://discord.com/api/webhooks/1/abc/../../evil",
            "https://discord.com/api/webhooks/1/a@evil.com",
            "https://evil.example/api/webhooks/1/abc",
            "",
            None,
        ],
    )
    def test_rejects_anything_that_is_not_a_discord_webhook(self, url):
        assert webhook_module.is_valid_webhook_url(url) is False

    @pytest.mark.parametrize(
        "url",
        [
            CANONICAL_WEBHOOK,
            "https://discord.com/api/webhooks/1/abc",
            "https://discord.com/api/webhooks/1/abc?wait=true",
        ],
    )
    def test_accepts_discord_webhook_urls(self, url):
        assert webhook_module.is_valid_webhook_url(url) is True

    def test_add_webhook_refuses_invalid_urls(self):
        manager = webhook_module.WebhookManager()

        assert manager.add_webhook("evil", "https://evil.example/api/webhooks/1/abc") is False
        assert "evil" not in manager.webhooks
        assert manager.add_webhook("main", CANONICAL_WEBHOOK) is True
        assert manager.webhooks["main"]["url"] == CANONICAL_WEBHOOK


class TestSchedulerStaleChannels:
    async def test_multiple_missing_channels_do_not_abort_the_push(self, monkeypatch):
        bot = FakeBot(channels=[])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {
            "111": {"region": "us", "language": "en"},
            "222": {"region": "id", "language": "id"},
        }

        async def fake_fetch(region=None, limit=None, **kwargs):
            return [make_deal(discount_percent=80)]

        async def fake_notify(deals, threshold):
            return None

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(scheduler_module.webhook_manager, "notify_multiple_deals", fake_notify)

        # Deleting while iterating used to raise RuntimeError here.
        await scheduler_module.send_daily_update(bot)
        await asyncio.sleep(0)

        assert config_module.config_manager.config["SUBSCRIBED_CHANNELS"] == {}

    async def test_live_channels_are_kept(self, monkeypatch):
        channel = FakeChannel(channel_id=111)
        bot = FakeBot(channels=[channel])
        config_module.config_manager.config["SUBSCRIBED_CHANNELS"] = {
            "111": {"region": "us", "language": "en"},
            "222": {"region": "us", "language": "en"},
        }

        async def fake_fetch(region=None, limit=None, **kwargs):
            return [make_deal(discount_percent=80)]

        async def fake_notify(deals, threshold):
            return None

        monkeypatch.setattr(scheduler_module, "fetch_deals", fake_fetch)
        monkeypatch.setattr(scheduler_module.webhook_manager, "notify_multiple_deals", fake_notify)

        await scheduler_module.send_daily_update(bot)
        await asyncio.sleep(0)

        assert set(config_module.config_manager.config["SUBSCRIBED_CHANNELS"]) == {"111"}
        assert channel.sent


class TestWishlistSingleton:
    def test_cog_and_services_share_one_manager(self):
        assert wishlist_cog_module.wishlist_manager is wishlist_module.wishlist_manager
