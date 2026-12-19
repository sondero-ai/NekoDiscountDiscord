"""Tests for the settings, help, status, leaderboard, admin and info cogs."""

import importlib

import pytest

from tests.support import (
    FakeBot,
    FakeChannel,
    FakeGuild,
    FakeInteraction,
    FakeUser,
    async_getter,
    async_setter,
    call_command,
)

cache_module = importlib.import_module("src.services.cache")
settings_module = importlib.import_module("src.cogs.settings_commands")
help_module = importlib.import_module("src.cogs.help_command")
about_module = importlib.import_module("src.cogs.about")
generic_module = importlib.import_module("src.cogs.generic_commands")
status_module = importlib.import_module("src.cogs.status_command")
leaderboard_cog_module = importlib.import_module("src.cogs.leaderboard")
admin_module = importlib.import_module("src.cogs.admin_commands")
feedback_cog_module = importlib.import_module("src.cogs.feedback_commands")
info_module = importlib.import_module("src.cogs.info_commands")

config_module = importlib.import_module("src.utils.config_manager")
language_module = importlib.import_module("src.utils.language_manager")
leaderboard_module = importlib.import_module("src.services.leaderboard")
webhook_module = importlib.import_module("src.utils.discord_webhook")
wishlist_module = importlib.import_module("src.services.wishlist")


def admin_interaction(**kwargs):
    return FakeInteraction(
        user=FakeUser(user_id=1, administrator=True),
        guild=FakeGuild(owner_id=999),
        **kwargs,
    )


class TestSettingsCog:
    async def test_language_sets_preference(self):
        interaction = FakeInteraction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.language, cog, interaction, "id")

        assert language_module.language_manager.get_user_language("1") == "id"
        assert interaction.followup.messages

    async def test_language_rejects_unknown_code(self):
        interaction = FakeInteraction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.language, cog, interaction, "xx")

        assert interaction.followup.messages

    async def test_language_autocomplete(self):
        choices = await settings_module.language_autocomplete(FakeInteraction(), "")

        assert {choice.value for choice in choices} == {"en", "id"}

    @pytest.mark.parametrize("region", ["us", "id", "jp"])
    async def test_setregion_accepts_valid_regions(self, region):
        interaction = FakeInteraction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setregion, cog, interaction, region)

        assert config_module.config_manager.get_user_preference("1", "region") == region

    async def test_setregion_rejects_unknown_region(self):
        interaction = FakeInteraction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setregion, cog, interaction, "mars")

        assert interaction.followup.messages

    async def test_setdiscount_updates_config(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setdiscount, cog, interaction, 65)

        assert config_module.config_manager.config["MIN_DISCOUNT"] == 65

    async def test_setdiscount_rejects_out_of_range(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setdiscount, cog, interaction, 0)

        assert interaction.followup.messages

    async def test_setscan_updates_config(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setscan, cog, interaction, 20)

        assert config_module.config_manager.config["SCAN_LIMIT"] == 20

    async def test_setscan_rejects_out_of_range(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.setscan, cog, interaction, 500)

        assert interaction.followup.messages

    async def test_settheme_requires_admin(self):
        interaction = FakeInteraction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.settheme, cog, interaction, "dark")

        assert config_module.config_manager.config.get("UI_THEME") != "dark"

    async def test_settheme_applies_theme(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.settheme, cog, interaction, "minimal")

        assert config_module.config_manager.config["UI_THEME"] == "minimal"

    async def test_settheme_rejects_unknown_theme(self):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        await call_command(settings_module.SettingsCog.settheme, cog, interaction, "neon")

        assert config_module.config_manager.config.get("UI_THEME") != "neon"

    async def test_reload_config_reports_no_changes(self, monkeypatch):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())
        config_module.config_manager.config = {"A": 1}
        monkeypatch.setattr(config_module.config_manager, "_load_config", lambda: {"A": 1})
        monkeypatch.setattr(config_module.config_manager, "_load_user_settings", lambda: {})

        await call_command(settings_module.SettingsCog.reload_config, cog, interaction)

        assert interaction.followup.messages

    async def test_reload_config_reports_changes(self, monkeypatch):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())
        config_module.config_manager.config = {"A": 1, "GONE": True}

        def reload():
            config_module.config_manager.config = {"A": 2, "NEW": "x"}
            return {"A": 2, "NEW": "x"}

        monkeypatch.setattr(config_module.config_manager, "_load_config", reload)
        monkeypatch.setattr(config_module.config_manager, "_load_user_settings", lambda: {})

        await call_command(settings_module.SettingsCog.reload_config, cog, interaction)

        message = interaction.followup.messages[-1]["args"][0]
        assert "Added" in message
        assert "Changed" in message

    async def test_reload_config_handles_missing_file(self, monkeypatch):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        def missing():
            raise FileNotFoundError("config.json")

        monkeypatch.setattr(config_module.config_manager, "_load_config", missing)

        await call_command(settings_module.SettingsCog.reload_config, cog, interaction)

        assert interaction.followup.messages

    async def test_reload_config_handles_invalid_json(self, monkeypatch):
        interaction = admin_interaction()
        cog = settings_module.SettingsCog(FakeBot())

        def invalid():
            raise settings_module.json.JSONDecodeError("bad", "doc", 0)

        monkeypatch.setattr(config_module.config_manager, "_load_config", invalid)

        await call_command(settings_module.SettingsCog.reload_config, cog, interaction)

        assert interaction.followup.messages

    async def test_send_error_uses_followup_when_the_interaction_is_done(self):
        interaction = FakeInteraction()
        interaction.response.done = True

        await settings_module.send_error(interaction, "boom")

        assert interaction.followup.messages


class TestHelpCog:
    def test_command_descriptions_are_localised(self):
        english = help_module.get_command_descriptions("en")
        indonesian = help_module.get_command_descriptions("id")

        assert english["cek"] != indonesian["cek"]

    async def test_help_menu(self):
        interaction = FakeInteraction()
        cog = help_module.HelpCog(FakeBot())

        await call_command(help_module.HelpCog.help_command, cog, interaction)

        embed = interaction.response.messages[-1]["kwargs"]["embed"]
        assert embed.fields

    async def test_help_for_specific_command(self):
        interaction = FakeInteraction()
        cog = help_module.HelpCog(FakeBot())

        await call_command(help_module.HelpCog.help_command, cog, interaction, "cek")

        embed = interaction.response.messages[-1]["kwargs"]["embed"]
        assert "cek" in embed.title

    async def test_help_for_unknown_command(self):
        interaction = FakeInteraction()
        cog = help_module.HelpCog(FakeBot())

        await call_command(help_module.HelpCog.help_command, cog, interaction, "doesnotexist")

        assert interaction.response.messages

    async def test_show_command_help_direct(self):
        interaction = FakeInteraction()
        cog = help_module.HelpCog(FakeBot())

        await cog.show_command_help(interaction, "diskon", "id")

        assert interaction.response.messages


class TestAboutAndGeneric:
    async def test_about_command_sends_embed(self):
        interaction = FakeInteraction(client=FakeBot(guilds=[FakeGuild()]))
        cog = about_module.AboutCog(FakeBot())

        await call_command(about_module.AboutCog.about_command, cog, interaction)

        assert interaction.followup.messages

    async def test_ping_reports_latency(self):
        interaction = FakeInteraction()
        cog = generic_module.GenericCog(FakeBot())

        await call_command(generic_module.GenericCog.ping, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert embed.title == "🏓 Pong!"


class TestStatusCog:
    async def test_status_summary(self, monkeypatch):
        interaction = FakeInteraction(client=FakeBot(guilds=[FakeGuild()]))
        cog = status_module.StatusCog(FakeBot())

        async def fake_fetch(**kwargs):
            return [{"title": "x"}]

        monkeypatch.setattr(status_module, "fetch_deals", fake_fetch)

        await call_command(status_module.StatusCog.status, cog, interaction)

        assert interaction.followup.messages

    async def test_status_detail(self, monkeypatch):
        interaction = FakeInteraction(client=FakeBot(guilds=[FakeGuild()]))
        cog = status_module.StatusCog(FakeBot())

        async def fake_fetch(**kwargs):
            return []

        monkeypatch.setattr(status_module, "fetch_deals", fake_fetch)

        await call_command(status_module.StatusCog.status, cog, interaction, detail=True)

        assert interaction.followup.messages


class TestLeaderboardCog:
    async def test_leaderboard_lists_users(self, monkeypatch):
        interaction = FakeInteraction()
        cog = leaderboard_cog_module.LeaderboardCog(FakeBot())
        leaderboard_module.leaderboard_manager.leaderboard_data = {
            str(index): {
                "points": 100 - index,
                "deals_viewed": 1,
                "wishlist_adds": 1,
                "commands_used": 1,
                "last_action": "2024-01-01T00:00:00",
                "join_date": "2024-01-01T00:00:00",
            }
            for index in range(1, 13)
        }

        async def fake_fetch_user(user_id):
            return FakeUser(user_id=user_id)

        monkeypatch.setattr(interaction.client, "fetch_user", fake_fetch_user)

        await call_command(leaderboard_cog_module.LeaderboardCog.leaderboard, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert len(embed.fields) == 10  # top 10 only; the caller is ranked first

    async def test_leaderboard_handles_unknown_users(self, monkeypatch):
        interaction = FakeInteraction()
        cog = leaderboard_cog_module.LeaderboardCog(FakeBot())
        leaderboard_module.leaderboard_manager.leaderboard_data = {
            "7": {"points": 5, "deals_viewed": 0, "wishlist_adds": 0, "commands_used": 0}
        }

        async def failing_fetch(user_id):
            raise RuntimeError("unknown user")

        monkeypatch.setattr(interaction.client, "fetch_user", failing_fetch)

        await call_command(leaderboard_cog_module.LeaderboardCog.leaderboard, cog, interaction)

        assert interaction.followup.messages

    async def test_mystats_without_data(self):
        interaction = FakeInteraction()
        cog = leaderboard_cog_module.LeaderboardCog(FakeBot())

        await call_command(leaderboard_cog_module.LeaderboardCog.mystats, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert embed.description

    async def test_mystats_with_data(self):
        interaction = FakeInteraction()
        cog = leaderboard_cog_module.LeaderboardCog(FakeBot())
        leaderboard_module.leaderboard_manager.leaderboard_data = {
            "1": {
                "points": 12,
                "deals_viewed": 2,
                "wishlist_adds": 1,
                "commands_used": 3,
                "last_action": "2024-01-01T00:00:00",
                "join_date": "2024-01-01T00:00:00",
            }
        }

        await call_command(leaderboard_cog_module.LeaderboardCog.mystats, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert embed.footer.text.startswith("Last active")


class TestAdminCog:
    def _webhooks(self):
        return {"main": {"url": "https://discord.com/api/webhooks/1/abc", "threshold": 75, "language": "en"}}

    async def test_webhook_add_requires_admin(self):
        interaction = FakeInteraction()
        cog = admin_module.AdminCog(FakeBot())

        await call_command(
            admin_module.AdminCog.webhook_add, cog, interaction, "main", "https://discord.com/api/webhooks/1/a"
        )

        assert webhook_module.webhook_manager.get_webhooks() == {}

    async def test_webhook_add_success(self):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())

        await call_command(
            admin_module.AdminCog.webhook_add,
            cog,
            interaction,
            "main",
            "https://discord.com/api/webhooks/1/abc",
            80,
            "id",
        )

        assert webhook_module.webhook_manager.get_webhooks()["main"]["threshold"] == 80

    @pytest.mark.parametrize(
        "url,threshold,language",
        [
            ("https://discord.com/api/webhooks/1/a", 0, "en"),
            ("https://discord.com/api/webhooks/1/a", 80, "fr"),
            ("https://example.com/hook", 80, "en"),
        ],
    )
    async def test_webhook_add_validations(self, url, threshold, language):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())

        await call_command(admin_module.AdminCog.webhook_add, cog, interaction, "main", url, threshold, language)

        assert webhook_module.webhook_manager.get_webhooks() == {}

    async def test_webhook_remove(self):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())
        webhook_module.webhook_manager.webhooks = self._webhooks()

        await call_command(admin_module.AdminCog.webhook_remove, cog, interaction, "main")

        assert webhook_module.webhook_manager.get_webhooks() == {}

    async def test_webhook_remove_unknown(self):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())

        await call_command(admin_module.AdminCog.webhook_remove, cog, interaction, "ghost")

        assert interaction.followup.messages

    async def test_webhook_list(self):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())
        webhook_module.webhook_manager.webhooks = self._webhooks()

        await call_command(admin_module.AdminCog.webhook_list, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert embed.fields

    async def test_webhook_list_empty(self):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())

        await call_command(admin_module.AdminCog.webhook_list, cog, interaction)

        assert interaction.followup.messages

    async def test_webhook_test_success(self, monkeypatch):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())
        webhook_module.webhook_manager.webhooks = self._webhooks()

        async def fake_send(url, payload):
            return True

        monkeypatch.setattr(webhook_module.webhook_manager, "send_webhook", fake_send)

        await call_command(admin_module.AdminCog.webhook_test, cog, interaction, "main")

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert "Test Successful" in embed.title

    async def test_webhook_test_failure_and_missing(self, monkeypatch):
        interaction = admin_interaction()
        cog = admin_module.AdminCog(FakeBot())
        webhook_module.webhook_manager.webhooks = self._webhooks()

        async def fake_send(url, payload):
            return False

        monkeypatch.setattr(webhook_module.webhook_manager, "send_webhook", fake_send)

        await call_command(admin_module.AdminCog.webhook_test, cog, interaction, "main")
        await call_command(admin_module.AdminCog.webhook_test, cog, interaction, "ghost")

        assert len(interaction.followup.messages) == 2


class TestFeedbackCog:
    # The shared fixture makes user "1" the operator (ADMIN_IDS) for every test.
    ADMIN_ID = 1

    async def test_viewfeedback_requires_admin(self):
        interaction = FakeInteraction()
        cog = feedback_cog_module.FeedbackCommandsCog(FakeBot())

        await call_command(feedback_cog_module.FeedbackCommandsCog.viewfeedback, cog, interaction)

        assert interaction.followup.messages

    async def test_viewfeedback_without_data(self, monkeypatch):
        interaction = FakeInteraction(user=FakeUser(user_id=self.ADMIN_ID), guild=FakeGuild())
        cog = feedback_cog_module.FeedbackCommandsCog(FakeBot())
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(None))

        await call_command(feedback_cog_module.FeedbackCommandsCog.viewfeedback, cog, interaction)

        assert interaction.followup.messages

    async def test_viewfeedback_paginates(self, monkeypatch):
        interaction = FakeInteraction(user=FakeUser(user_id=self.ADMIN_ID), guild=FakeGuild())
        cog = feedback_cog_module.FeedbackCommandsCog(FakeBot())
        entries = [
            {
                "username": f"user{index}",
                "user_id": str(index),
                "server_name": "server",
                "feedback": f"message {index}",
                "created_at": f"2024-01-0{index % 9 + 1} 10:00:00",
            }
            for index in range(6)
        ]
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(entries))

        await call_command(feedback_cog_module.FeedbackCommandsCog.viewfeedback, cog, interaction)

        assert interaction.followup.messages[-1]["kwargs"]["view"].total_pages == 2

    async def test_exportfeedback_without_data(self, monkeypatch):
        interaction = FakeInteraction(user=FakeUser(user_id=self.ADMIN_ID), guild=FakeGuild())
        cog = feedback_cog_module.FeedbackCommandsCog(FakeBot())
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(None))

        await call_command(feedback_cog_module.FeedbackCommandsCog.exportfeedback, cog, interaction)

        assert interaction.followup.messages

    async def test_exportfeedback_creates_csv(self, monkeypatch):
        interaction = FakeInteraction(user=FakeUser(user_id=self.ADMIN_ID), guild=FakeGuild())
        cog = feedback_cog_module.FeedbackCommandsCog(FakeBot())
        monkeypatch.setattr(
            cache_module.deal_cache,
            "aget",
            async_getter([{"user_id": "1", "username": "u", "feedback": "hi"}]),
        )

        await call_command(feedback_cog_module.FeedbackCommandsCog.exportfeedback, cog, interaction)

        assert interaction.followup.messages[-1]["kwargs"]["file"].filename.startswith("feedback_export_")


class TestInfoCog:
    async def test_privacy(self):
        interaction = FakeInteraction()
        cog = info_module.InfoCog(FakeBot())

        await call_command(info_module.InfoCog.privacy, cog, interaction)

        assert interaction.followup.messages

    async def test_remove_my_data_with_data(self):
        interaction = FakeInteraction()
        cog = info_module.InfoCog(FakeBot())
        config_module.config_manager.user_settings["1"] = {"region": "id"}

        await call_command(info_module.InfoCog.remove_my_data, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert "Data Dihapus" in embed.title

    async def test_remove_my_data_without_data(self):
        interaction = FakeInteraction()
        cog = info_module.InfoCog(FakeBot())

        await call_command(info_module.InfoCog.remove_my_data, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert "Tidak Ada Data" in embed.title

    async def test_feedback_command_persists_to_cache(self, monkeypatch):
        interaction = FakeInteraction(guild=FakeGuild(), client=FakeBot(channels=[FakeChannel(channel_id=9)]))
        cog = info_module.InfoCog(FakeBot())
        stored = {}
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter([]))
        monkeypatch.setattr(cache_module.deal_cache, "aset", async_setter(stored))
        config_module.config_manager.config["ADMIN_CHANNEL_ID"] = 9

        await call_command(info_module.InfoCog.feedback, cog, interaction, "Great bot!")

        assert stored["feedback"][0]["feedback"] == "Great bot!"
        assert interaction.client.get_channel(9).sent

    async def test_feedback_command_rejects_empty_message(self):
        interaction = FakeInteraction()
        cog = info_module.InfoCog(FakeBot())

        await call_command(info_module.InfoCog.feedback, cog, interaction, "<>")

        assert interaction.followup.messages


def test_cog_setup_functions_register_cogs():
    import asyncio

    for module, cog_class in [
        (settings_module, settings_module.SettingsCog),
        (help_module, help_module.HelpCog),
        (about_module, about_module.AboutCog),
        (generic_module, generic_module.GenericCog),
        (status_module, status_module.StatusCog),
        (leaderboard_cog_module, leaderboard_cog_module.LeaderboardCog),
        (admin_module, admin_module.AdminCog),
        (feedback_cog_module, feedback_cog_module.FeedbackCommandsCog),
        (info_module, info_module.InfoCog),
    ]:
        bot = FakeBot()

        asyncio.run(module.setup(bot))

        assert isinstance(bot.added_cogs[0], cog_class)


def test_wishlist_module_exposes_manager():
    assert wishlist_module.wishlist_manager.wishlists == {}
