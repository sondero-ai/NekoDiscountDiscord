"""Unit tests for the bot client, command tree and entry point."""

import asyncio
import importlib
from types import SimpleNamespace

import discord
import pytest
from discord.ext import commands

from tests.support import FakeChannel, FakeGuild, FakeInteraction, FakeMessage, FakeUser

bot_module = importlib.import_module("src.bot")
config_module = importlib.import_module("src.utils.config_manager")
rate_limiter_module = importlib.import_module("src.utils.rate_limiter")


@pytest.fixture
async def neko_bot():
    bot = bot_module.NekoBot(command_prefix="!", intents=discord.Intents.none())
    yield bot
    await bot.close()


class TestGlobalExceptionHandler:
    def test_webhook_error_is_highlighted(self, capsys):
        response = SimpleNamespace(status=404, reason="Not Found", headers={})
        error = discord.HTTPException(response, {"code": 10015, "message": "Unknown Webhook"})

        bot_module.global_exception_handler(None, {"exception": error})

        assert "WEBHOOK ERROR CAUGHT" in capsys.readouterr().out

    def test_other_errors_are_printed(self, capsys):
        bot_module.global_exception_handler(None, {"exception": RuntimeError("boom")})

        assert "Unhandled exception" in capsys.readouterr().out

    def test_missing_exception_is_printed(self, capsys):
        bot_module.global_exception_handler(None, {})

        assert "Unhandled exception" in capsys.readouterr().out


class TestCommandTree:
    async def test_interaction_check_delegates_to_bot(self, neko_bot, monkeypatch):
        calls = []

        async def fake_check(interaction):
            calls.append(interaction)
            return True

        monkeypatch.setattr(neko_bot, "rate_limit_check", fake_check)
        tree = bot_module.NekoCommandTree.__new__(bot_module.NekoCommandTree)
        tree.client = neko_bot
        interaction = FakeInteraction()

        assert await tree.interaction_check(interaction) is True
        assert calls == [interaction]

    async def test_interaction_check_allows_foreign_client(self):
        tree = bot_module.NekoCommandTree.__new__(bot_module.NekoCommandTree)
        tree.client = object()

        assert await tree.interaction_check(FakeInteraction()) is True

    async def test_on_error_delegates_to_bot(self, neko_bot, monkeypatch):
        calls = []

        async def fake_handler(interaction, error):
            calls.append(error)

        monkeypatch.setattr(neko_bot, "on_app_command_error", fake_handler)
        tree = bot_module.NekoCommandTree.__new__(bot_module.NekoCommandTree)
        tree.client = neko_bot
        error = RuntimeError("boom")

        await tree.on_error(FakeInteraction(), error)

        assert calls == [error]

    async def test_on_error_reraises_for_foreign_client(self):
        tree = bot_module.NekoCommandTree.__new__(bot_module.NekoCommandTree)
        tree.client = object()

        with pytest.raises(RuntimeError):
            await tree.on_error(FakeInteraction(), RuntimeError("boom"))


class TestSetupHook:
    async def test_setup_hook_loads_cogs_and_syncs(self, neko_bot, monkeypatch):
        loaded = []
        synced = []

        async def fake_load_cogs():
            loaded.append(True)

        async def fake_sync():
            synced.append(True)
            return []

        monkeypatch.setattr(neko_bot, "load_cogs", fake_load_cogs)
        monkeypatch.setattr(neko_bot.tree, "sync", fake_sync)

        await neko_bot.setup_hook()

        assert loaded == [True]
        assert synced == [True]

    async def test_setup_hook_enables_discord_logging(self, neko_bot, monkeypatch):
        calls = []

        async def fake_load_cogs():
            return None

        async def fake_sync():
            return []

        monkeypatch.setattr(neko_bot, "load_cogs", fake_load_cogs)
        monkeypatch.setattr(neko_bot.tree, "sync", fake_sync)
        monkeypatch.setattr(bot_module, "setup_discord_logging", lambda bot, channel: calls.append(channel))
        config_module.config_manager.config["ADMIN_CHANNEL_ID"] = 1234

        await neko_bot.setup_hook()

        assert calls == [1234]

    async def test_setup_hook_swallows_errors(self, neko_bot, monkeypatch):
        async def failing_load_cogs():
            raise RuntimeError("boom")

        monkeypatch.setattr(neko_bot, "load_cogs", failing_load_cogs)

        await neko_bot.setup_hook()


class TestLoadCogs:
    async def test_loads_every_module(self, neko_bot, monkeypatch):
        loaded = []

        async def fake_load(extension):
            loaded.append(extension)

        monkeypatch.setattr(
            bot_module.pkgutil,
            "iter_modules",
            lambda paths: [SimpleNamespace(name="alpha"), SimpleNamespace(name="beta")],
        )
        monkeypatch.setattr(neko_bot, "load_extension", fake_load)

        await neko_bot.load_cogs()

        assert loaded == ["src.cogs.alpha", "src.cogs.beta"]

    async def test_failing_cog_is_skipped(self, neko_bot, monkeypatch):
        calls = []

        async def flaky_load(extension):
            calls.append(extension)
            if extension.endswith("bad"):
                raise RuntimeError("cannot load")

        monkeypatch.setattr(
            bot_module.pkgutil,
            "iter_modules",
            lambda paths: [SimpleNamespace(name="bad"), SimpleNamespace(name="good")],
        )
        monkeypatch.setattr(neko_bot, "load_extension", flaky_load)

        await neko_bot.load_cogs()

        assert calls == ["src.cogs.bad", "src.cogs.good"]


class TestEvents:
    async def test_on_ready_sets_presence(self, neko_bot, monkeypatch):
        presence = {}

        async def fake_change_presence(**kwargs):
            presence.update(kwargs)

        monkeypatch.setattr(type(neko_bot), "guilds", property(lambda self: [FakeGuild()]))
        neko_bot.change_presence = fake_change_presence

        await neko_bot.on_ready()

        assert presence["status"] is discord.Status.online

    async def test_on_guild_join_sends_welcome(self, neko_bot, monkeypatch):
        channel = FakeChannel(channel_id=10, name="welcome")
        guild = FakeGuild(channels=[channel])
        monkeypatch.setattr(type(neko_bot), "guilds", property(lambda self: [guild]))

        await neko_bot.on_guild_join(guild)

        assert channel.sent
        embed = channel.sent[0]["kwargs"]["embed"]
        assert guild.name in embed.description

    async def test_on_guild_join_without_writable_channel(self, neko_bot, monkeypatch):
        guild = FakeGuild()
        guild.text_channels = []
        monkeypatch.setattr(type(neko_bot), "guilds", property(lambda self: [guild]))

        await neko_bot.on_guild_join(guild)

    async def test_on_guild_join_swallows_send_errors(self, neko_bot, monkeypatch):
        channel = FakeChannel(channel_id=10, name="welcome")
        guild = FakeGuild(channels=[channel])
        monkeypatch.setattr(type(neko_bot), "guilds", property(lambda self: [guild]))

        async def boom(*args, **kwargs):
            raise RuntimeError("no permission")

        channel.send = boom

        await neko_bot.on_guild_join(guild)

    async def test_rate_limit_check_allows(self, neko_bot, monkeypatch):
        monkeypatch.setattr(rate_limiter_module.rate_limiter, "apply_rate_limit", _async_true)

        assert await neko_bot.rate_limit_check(FakeInteraction()) is True

    async def test_rate_limit_check_blocks(self, neko_bot, monkeypatch):
        monkeypatch.setattr(rate_limiter_module.rate_limiter, "apply_rate_limit", _async_false)

        assert await neko_bot.rate_limit_check(FakeInteraction()) is False

    async def test_rate_limit_check_without_command(self, neko_bot, monkeypatch):
        recorded = []

        async def fake_limit(interaction, command_name):
            recorded.append(command_name)
            return True

        monkeypatch.setattr(rate_limiter_module.rate_limiter, "apply_rate_limit", fake_limit)
        interaction = FakeInteraction()
        interaction.command = None

        await neko_bot.rate_limit_check(interaction)

        assert recorded == ["unknown"]


class TestErrorHandler:
    async def test_cooldown_error_sends_embed(self, neko_bot):
        interaction = FakeInteraction()
        error = discord.app_commands.CommandOnCooldown(discord.app_commands.Cooldown(1, 5.0), 2.5)
        error.retry_after = 2.5
        error.cooldown = discord.app_commands.Cooldown(1, 5.0)

        await neko_bot.on_app_command_error(interaction, error)

        embed = interaction.response.messages[-1]["kwargs"]["embed"]
        assert embed.title.endswith("Cooldown")

    async def test_generic_error_sends_embed(self, neko_bot):
        interaction = FakeInteraction()

        await neko_bot.on_app_command_error(interaction, RuntimeError("boom"))

        assert interaction.response.messages

    async def test_responded_interaction_uses_followup(self, neko_bot):
        interaction = FakeInteraction()

        async def already_responded(*args, **kwargs):
            raise discord.errors.InteractionResponded(SimpleNamespace(status=400, reason="Bad Request", headers={}))

        interaction.response.send_message = already_responded

        await neko_bot.on_app_command_error(interaction, RuntimeError("boom"))

        assert interaction.followup.messages

    async def test_followup_failure_is_swallowed(self, neko_bot):
        interaction = FakeInteraction()

        async def already_responded(*args, **kwargs):
            raise discord.errors.InteractionResponded(SimpleNamespace(status=400, reason="Bad Request", headers={}))

        async def boom(*args, **kwargs):
            raise RuntimeError("still broken")

        interaction.response.send_message = already_responded
        interaction.followup.send = boom

        await neko_bot.on_app_command_error(interaction, RuntimeError("boom"))

    async def test_error_without_command(self, neko_bot):
        interaction = FakeInteraction()
        interaction.command = None

        await neko_bot.on_app_command_error(interaction, RuntimeError("boom"))

        assert interaction.response.messages


class TestRunBot:
    def _prepare(self, monkeypatch, stub):
        loop = asyncio.new_event_loop()
        monkeypatch.setattr(bot_module, "NekoBot", stub)
        monkeypatch.setattr(bot_module.asyncio, "new_event_loop", lambda: loop)
        monkeypatch.setattr(bot_module.asyncio, "set_event_loop", lambda new_loop: None)
        return loop

    def test_run_bot_starts_with_token(self, monkeypatch):
        calls = {}

        class StubBot:
            def __init__(self, **kwargs):
                calls["kwargs"] = kwargs

            def run(self, token, log_handler=None):
                calls["token"] = token

        loop = self._prepare(monkeypatch, StubBot)
        monkeypatch.setattr(config_module.config_manager, "token", "secret-token")
        try:
            bot_module.run_bot()
        finally:
            loop.close()

        assert calls["token"] == "secret-token"
        assert calls["kwargs"]["command_prefix"] == "!"

    def test_run_bot_without_token_returns(self, monkeypatch):
        calls = {}

        class StubBot:
            def __init__(self, **kwargs):
                calls["init"] = True

            def run(self, token, log_handler=None):
                calls["run"] = token

        loop = self._prepare(monkeypatch, StubBot)
        monkeypatch.setattr(config_module.config_manager, "token", None)
        try:
            bot_module.run_bot()
        finally:
            loop.close()

        assert "run" not in calls

    def test_run_bot_logs_failures(self, monkeypatch):
        def broken_bot(**kwargs):
            raise RuntimeError("cannot construct")

        loop = self._prepare(monkeypatch, broken_bot)
        try:
            bot_module.run_bot()
        finally:
            loop.close()


async def _async_true(*args, **kwargs):
    return True


async def _async_false(*args, **kwargs):
    return False


def test_fake_types_used_by_bot():
    assert str(FakeUser()) == "tester"
    assert isinstance(FakeMessage(), FakeMessage)
    assert isinstance(FakeGuild(), FakeGuild)
    assert issubclass(bot_module.NekoBot, commands.Bot)
