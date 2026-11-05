"""Smoke and behaviour tests for the deal browsing cogs.

Commands are invoked through their ``Command.callback`` with a fake interaction,
so no gateway connection or network access is involved.
"""

import importlib

import discord
import pytest

from src.constants.colors import EmbedColors
from tests.support import FakeBot, FakeChannel, FakeInteraction, call_command, make_deal, sample_deals

deal_cog_module = importlib.import_module("src.cogs.deal_commands")
store_cog_module = importlib.import_module("src.cogs.store_commands")
discount_cog_module = importlib.import_module("src.cogs.discount_commands")
free_games_cog_module = importlib.import_module("src.cogs.free_games")
genre_cog_module = importlib.import_module("src.cogs.genre_commands")


def patch_fetch(monkeypatch, module, deals, recorder=None):
    async def fake_fetch(*args, **kwargs):
        if recorder is not None:
            recorder.append({"args": args, "kwargs": kwargs})
        return [dict(deal) for deal in deals]

    monkeypatch.setattr(module, "fetch_deals", fake_fetch)


class TestDealCog:
    async def test_cek_builds_paginated_embeds(self, monkeypatch):
        interaction = FakeInteraction()
        cog = deal_cog_module.DealCog(FakeBot())
        patch_fetch(monkeypatch, deal_cog_module, sample_deals(12))

        async def fake_price_point(deal, region):
            return True

        async def fake_atl(deal):
            return False

        monkeypatch.setattr(deal_cog_module, "add_price_point", fake_price_point)
        monkeypatch.setattr(deal_cog_module, "is_all_time_low", fake_atl)

        await call_command(deal_cog_module.DealCog.cek, cog, interaction, limit=5)

        assert interaction.response.deferred is True
        sent = interaction.followup.messages[-1]["kwargs"]
        assert sent["view"].total_pages == len(sent["view"].embeds)

    async def test_cek_without_deals_edits_status_message(self, monkeypatch):
        interaction = FakeInteraction()
        cog = deal_cog_module.DealCog(FakeBot())
        patch_fetch(monkeypatch, deal_cog_module, [])

        await call_command(deal_cog_module.DealCog.cek, cog, interaction)

        assert interaction.followup.messages

    async def test_cek_single_deal_still_sends_summary_page(self, monkeypatch):
        interaction = FakeInteraction()
        cog = deal_cog_module.DealCog(FakeBot())
        patch_fetch(monkeypatch, deal_cog_module, [make_deal(store="Steam")])

        async def fake_atl(deal):
            return True

        async def fake_price_point(deal, region):
            return True

        monkeypatch.setattr(deal_cog_module, "add_price_point", fake_price_point)
        monkeypatch.setattr(deal_cog_module, "is_all_time_low", fake_atl)

        await call_command(deal_cog_module.DealCog.cek, cog, interaction)

        view = interaction.followup.messages[-1]["kwargs"]["view"]
        assert view.total_pages == 2  # summary page + one detail page

    async def test_cek_passes_the_tier_choice_to_the_pipeline(self, monkeypatch):
        interaction = FakeInteraction()
        cog = deal_cog_module.DealCog(FakeBot())
        recorder = []
        patch_fetch(monkeypatch, deal_cog_module, sample_deals(6), recorder)

        async def fake_atl(deal):
            return False

        async def fake_price_point(deal, region):
            return True

        monkeypatch.setattr(deal_cog_module, "add_price_point", fake_price_point)
        monkeypatch.setattr(deal_cog_module, "is_all_time_low", fake_atl)

        choice = deal_cog_module.app_commands.Choice(name="S — review terbanyak", value="S")
        await call_command(deal_cog_module.DealCog.cek, cog, interaction, limit=5, tier=choice)

        assert recorder[0]["kwargs"]["tier_filter"] == "S"
        # A filtered result must not be served to an unfiltered request.
        assert recorder[0]["kwargs"]["cache_key"].endswith(":tierS")

        summary = interaction.followup.messages[-1]["kwargs"]["view"].embeds[0]
        assert "**S**" in summary.fields[0].value

    async def test_cek_without_a_tier_filters_nothing(self, monkeypatch):
        interaction = FakeInteraction()
        cog = deal_cog_module.DealCog(FakeBot())
        recorder = []
        patch_fetch(monkeypatch, deal_cog_module, sample_deals(3), recorder)

        async def fake_atl(deal):
            return False

        async def fake_price_point(deal, region):
            return True

        monkeypatch.setattr(deal_cog_module, "add_price_point", fake_price_point)
        monkeypatch.setattr(deal_cog_module, "is_all_time_low", fake_atl)

        await call_command(deal_cog_module.DealCog.cek, cog, interaction, limit=5)

        assert recorder[0]["kwargs"]["tier_filter"] == "all"
        assert recorder[0]["kwargs"]["cache_key"].endswith(":tierall")

        embeds = interaction.followup.messages[-1]["kwargs"]["view"].embeds
        assert "Tier" not in embeds[0].fields[0].value


class TestStoreCog:
    @pytest.mark.parametrize("store", ["steam", "epic", "gog"])
    async def test_store_commands_send_embeds(self, monkeypatch, store):
        interaction = FakeInteraction()
        cog = store_cog_module.StoreCog(FakeBot())
        recorder = []
        patch_fetch(monkeypatch, store_cog_module, sample_deals(6), recorder)
        command = getattr(store_cog_module.StoreCog, store)

        await call_command(command, cog, interaction)

        assert recorder[0]["kwargs"]["store_filter"] == store
        assert interaction.followup.messages[-1]["kwargs"]["view"].total_pages >= 1

    async def test_invalid_limit_is_rejected(self, monkeypatch):
        interaction = FakeInteraction()
        cog = store_cog_module.StoreCog(FakeBot())
        patch_fetch(monkeypatch, store_cog_module, sample_deals(1))

        await call_command(store_cog_module.StoreCog.steam, cog, interaction, limit=99)

        assert interaction.followup.messages[0]["kwargs"]["ephemeral"] is True

    async def test_no_deals_edits_status_message(self, monkeypatch):
        interaction = FakeInteraction()
        cog = store_cog_module.StoreCog(FakeBot())
        patch_fetch(monkeypatch, store_cog_module, [])

        await call_command(store_cog_module.StoreCog.gog, cog, interaction)

        assert interaction.followup.messages


class TestDiscountCog:
    async def test_diskon_filters_and_paginates(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())
        deals = [make_deal(discount_percent=60), make_deal(discount_percent=90), make_deal(discount_percent=10)]
        patch_fetch(monkeypatch, discount_cog_module, deals)

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, min_percent=50)

        assert interaction.followup.messages[-1]["kwargs"]["embed"].title.startswith("💸")

    async def test_diskon_rejects_bad_limit(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, limit=0)

        assert interaction.followup.messages

    async def test_diskon_rejects_bad_percentage(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, min_percent=101)

        assert interaction.followup.messages

    async def test_diskon_rejects_unknown_store(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, store="origin")

        assert interaction.followup.messages

    async def test_diskon_accepts_store_filter(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())
        recorder = []
        patch_fetch(monkeypatch, discount_cog_module, [make_deal(discount_percent=80)], recorder)

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, store="Steam", limit=5)

        assert recorder[0]["kwargs"]["store_filter"] == "steam"

    async def test_diskon_without_matches_edits_status(self, monkeypatch):
        interaction = FakeInteraction()
        cog = discount_cog_module.DiscountCog(FakeBot())
        patch_fetch(monkeypatch, discount_cog_module, [make_deal(discount_percent=5)])

        await call_command(discount_cog_module.DiscountCog.diskon, cog, interaction, min_percent=90)

        assert interaction.followup.messages


class TestFreeGamesCog:
    async def test_gratis_sends_free_games(self, monkeypatch):
        interaction = FakeInteraction()
        cog = free_games_cog_module.FreeGamesCog(FakeBot())
        deals = [
            make_deal(title="Free One", price="Free"),
            make_deal(title="Free Two", price="Gratis!"),
            make_deal(title="Demo Game", price="Free", genres="Demo"),
            make_deal(title="Paid", price="$5"),
        ]
        patch_fetch(monkeypatch, free_games_cog_module, deals)

        await call_command(free_games_cog_module.FreeGamesCog.gratis, cog, interaction)

        assert interaction.original_responses

    async def test_gratis_without_deals(self, monkeypatch):
        interaction = FakeInteraction()
        cog = free_games_cog_module.FreeGamesCog(FakeBot())
        patch_fetch(monkeypatch, free_games_cog_module, [])

        await call_command(free_games_cog_module.FreeGamesCog.gratis, cog, interaction)

        assert interaction.original_responses

    async def test_gratis_without_freebies(self, monkeypatch):
        interaction = FakeInteraction()
        cog = free_games_cog_module.FreeGamesCog(FakeBot())
        patch_fetch(monkeypatch, free_games_cog_module, [make_deal(price="$9.99")])

        await call_command(free_games_cog_module.FreeGamesCog.gratis, cog, interaction)

        assert interaction.original_responses

    async def test_gratis_respects_limit(self, monkeypatch):
        interaction = FakeInteraction()
        cog = free_games_cog_module.FreeGamesCog(FakeBot())
        recorder = []
        patch_fetch(
            monkeypatch,
            free_games_cog_module,
            [make_deal(price="Free", title=f"Free {index}") for index in range(8)],
            recorder,
        )

        await call_command(free_games_cog_module.FreeGamesCog.gratis, cog, interaction, limit=2)

        assert recorder[0]["kwargs"]["limit"] == 6


class TestGenreCog:
    async def test_autocomplete_populates_and_filters(self, monkeypatch):
        calls = []

        async def fake_populate(bot):
            calls.append(bot)

        monkeypatch.setattr(genre_cog_module, "populate_genre_cache", fake_populate)
        monkeypatch.setattr(genre_cog_module, "_GENRE_CACHE", [])

        choices = await genre_cog_module.get_genre_autocomplete(FakeInteraction(), "act")

        # The curated defaults are used until the background refresh completes.
        assert [choice.value for choice in choices] == ["Action"]
        assert calls == []

    async def test_autocomplete_returns_matches(self, monkeypatch):
        monkeypatch.setattr(genre_cog_module, "_GENRE_CACHE", ["Action", "Adventure", "RPG"])

        choices = await genre_cog_module.get_genre_autocomplete(FakeInteraction(), "ad")

        assert [choice.value for choice in choices] == ["Adventure"]

    async def test_autocomplete_empty_input_returns_first_25(self, monkeypatch):
        monkeypatch.setattr(genre_cog_module, "_GENRE_CACHE", [f"Genre {index}" for index in range(40)])

        choices = await genre_cog_module.get_genre_autocomplete(FakeInteraction(), "")

        assert len(choices) == 25

    async def test_populate_genre_cache_extracts_genres(self):
        async def fake_fetch(**kwargs):
            return [{"genres": "Action, RPG"}, {"genres": "Unknown"}, {"genres": ""}]

        original = genre_cog_module.fetch_deals
        genre_cog_module.fetch_deals = fake_fetch
        try:
            await genre_cog_module.populate_genre_cache(FakeBot())
        finally:
            genre_cog_module.fetch_deals = original

        assert genre_cog_module._GENRE_CACHE == ["Action", "RPG"]

    async def test_populate_genre_cache_handles_errors(self):
        async def fake_fetch(**kwargs):
            raise RuntimeError("boom")

        original = genre_cog_module.fetch_deals
        genre_cog_module.fetch_deals = fake_fetch
        try:
            await genre_cog_module.populate_genre_cache(FakeBot())
        finally:
            genre_cog_module.fetch_deals = original

    async def test_filtergenre_sends_paginated_results(self, monkeypatch):
        interaction = FakeInteraction()
        cog = genre_cog_module.GenreCog(FakeBot())
        patch_fetch(monkeypatch, genre_cog_module, sample_deals(6))

        await call_command(genre_cog_module.GenreCog.filtergenre, cog, interaction, "RPG")

        assert interaction.followup.messages[-1]["kwargs"]["view"].total_pages == 2

    async def test_filtergenre_rejects_short_genre(self):
        interaction = FakeInteraction()
        cog = genre_cog_module.GenreCog(FakeBot())

        await call_command(genre_cog_module.GenreCog.filtergenre, cog, interaction, "R")

        assert interaction.followup.messages

    async def test_filtergenre_without_results(self, monkeypatch):
        interaction = FakeInteraction()
        cog = genre_cog_module.GenreCog(FakeBot())
        patch_fetch(monkeypatch, genre_cog_module, [])

        await call_command(genre_cog_module.GenreCog.filtergenre, cog, interaction, "RPG")

        assert interaction.followup.messages

    async def test_listgenres_groups_by_letter(self, monkeypatch):
        interaction = FakeInteraction()
        cog = genre_cog_module.GenreCog(FakeBot())
        patch_fetch(
            monkeypatch,
            genre_cog_module,
            [{"title": "A", "store": "Steam", "price": "$1", "genres": "Action, RPG", "thumbnail": ""}],
        )

        await call_command(genre_cog_module.GenreCog.listgenres, cog, interaction)

        embed = interaction.followup.messages[-1]["kwargs"]["embed"]
        assert [field.name for field in embed.fields] == ["📌 A", "📌 R"]

    async def test_listgenres_without_data(self, monkeypatch):
        interaction = FakeInteraction()
        cog = genre_cog_module.GenreCog(FakeBot())
        patch_fetch(monkeypatch, genre_cog_module, [])

        await call_command(genre_cog_module.GenreCog.listgenres, cog, interaction)

        assert interaction.followup.messages


def test_cog_setup_registers_instance():
    import asyncio

    for module, cog_class in [
        (deal_cog_module, deal_cog_module.DealCog),
        (store_cog_module, store_cog_module.StoreCog),
        (discount_cog_module, discount_cog_module.DiscountCog),
        (free_games_cog_module, free_games_cog_module.FreeGamesCog),
        (genre_cog_module, genre_cog_module.GenreCog),
    ]:
        bot = FakeBot()

        asyncio.run(module.setup(bot))

        assert isinstance(bot.added_cogs[0], cog_class)


def test_fake_channel_is_messageable():
    import discord

    assert isinstance(FakeChannel(), discord.abc.Messageable)


class TestBuildDealEmbeds:
    """The /cek layout: summary, free section, discount pages, shared row layout."""

    def deal(self, index, **overrides):
        deal = make_deal(title=f"Game {index}", store="GOG", price="$1.99", discount_percent=70)
        deal.update({"tier": "B", "review_count": 2_000, "genres": "Action", "duration": "Tidak ada info"})
        deal.update(overrides)
        return deal

    def test_summary_page_is_not_numbered(self):
        embeds = deal_cog_module.build_deal_embeds([self.deal(1), self.deal(2)], "us", "en", deal_count=9)

        summary = embeds[0]
        assert summary.footer.text == "Last updated • 9 deals • Region: US"
        assert "Found **9** game deals!" in summary.description
        assert embeds[1].footer.text == "Page 1/1 • Region: US"

    def test_free_rows_get_their_own_section(self):
        free = self.deal(1, store="Epic Games", price="Free", is_free=True, genres="Unknown")
        embeds = deal_cog_module.build_deal_embeds([free, self.deal(2)], "us", "en")

        assert embeds[1].title == "🎁 Free Games"
        assert embeds[2].title == "💸 Discounted Deals"

    def test_rows_per_page_is_eight_and_pages_are_counted(self):
        embeds = deal_cog_module.build_deal_embeds([self.deal(index) for index in range(9)], "us", "en")

        pages = embeds[1:]
        assert [len(page.fields) for page in pages] == [8, 1]
        assert pages[0].title == "💸 Discounted Deals (1/2)"
        assert pages[1].title == "💸 Discounted Deals (2/2)"
        assert pages[0].footer.text == "Page 1/2 • Region: US"
        assert pages[1].footer.text == "Page 2/2 • Region: US"

    def test_titles_are_linked_and_rows_share_the_layout(self):
        deal = self.deal(1, store_link="https://www.gog.com/en/game/game_1")

        embeds = deal_cog_module.build_deal_embeds([deal], "us", "en")

        name, value = embeds[1].fields[0].name, embeds[1].fields[0].value
        assert name == "[**Game 1**](https://www.gog.com/en/game/game_1)"
        assert value == "> 💰 **$1.99** · 🔥 **-70%** · 🎲 GOG\n> ⭐ **B** · 2k reviews · 🏷️ Action"

    def test_singular_count_in_english(self):
        free = self.deal(1, store="Epic Games", price="Free", is_free=True)

        embeds = deal_cog_module.build_deal_embeds([free], "en", "en")

        assert "• 🎁 1 free game" in embeds[0].fields[0].value

    def test_tier_spread_lists_only_present_tiers(self):
        embeds = deal_cog_module.build_deal_embeds(
            [self.deal(1, tier="S"), self.deal(2, tier="B"), self.deal(3, tier="C")], "us", "en"
        )

        assert embeds[0].fields[1].name == "⭐ Tier spread"
        assert embeds[0].fields[1].value == "**S** 1 · **B** 1 · **C** 1"

    def test_no_tier_data_leaves_the_spread_field_out(self):
        embeds = deal_cog_module.build_deal_embeds([self.deal(1, tier=None)], "us", "en")

        assert len(embeds[0].fields) == 1

    def test_free_section_page_is_green(self):
        free = self.deal(1, store="Epic Games", price="Free", is_free=True)

        embeds = deal_cog_module.build_deal_embeds([free], "us", "en")

        assert embeds[0].color == discord.Color.from_rgb(*EmbedColors.SUCCESS)
        assert embeds[1].color == discord.Color.from_rgb(*EmbedColors.SUCCESS)
