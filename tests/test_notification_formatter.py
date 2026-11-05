"""Unit tests for the shared deal row layout and the price/quality lines behind it."""

import pytest

from src.models.deal import Deal
from src.services.notification_formatter import (
    clean_price_text,
    compact_review_count,
    deal_row,
    format_price_line,
    format_quality_line,
    is_placeholder,
)


class TestCompactReviewCount:
    @pytest.mark.parametrize(
        ("count", "expected"),
        [
            (0, "0"),
            (950, "950"),
            (1_000, "1k"),
            (2_500, "2.5k"),
            (12_500, "12.5k"),
            (123_456, "123k"),
            (534_000, "534k"),
            (1_234_567, "1.2M"),
            (10_000_000, "10M"),
        ],
    )
    def test_steam_style_shorthand(self, count, expected):
        assert compact_review_count(count) == expected


class TestCleanPriceText:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("Diskon 90% - $1.99", "$1.99"),
            ("Diskon 50% - Rp19.999", "Rp 19.999"),
            ("90% off - $4.99", "$4.99"),
            ("Discount 25% - €9.99", "€9.99"),
            ("$1.99", "$1.99"),
            ("Rp 34.900", "Rp 34.900"),
            ("Rp164.500", "Rp 164.500"),
            ("Gratis!", "Gratis!"),
            ("", ""),
        ],
    )
    def test_prefix_is_dropped(self, raw, expected):
        assert clean_price_text(raw) == expected


class TestIsPlaceholder:
    @pytest.mark.parametrize("value", ["Tidak ada info", "No info", "Unknown", "Tidak diketahui", "-", "", None])
    def test_placeholders(self, value):
        assert is_placeholder(value) is True

    @pytest.mark.parametrize("value", ["Gratis sampai 05 Nov 2026", "Action, RPG", "Tidak ada"])
    def test_real_values(self, value):
        assert is_placeholder(value) is False


class TestFormatPriceLine:
    def test_steam_discount_row_shows_price_once(self):
        deal = {"store": "Steam", "price": "Diskon 90% - $1.99", "discount_percent": 90}

        assert format_price_line(deal, "en") == "💰 **$1.99** · 🔥 **-90%**"

    def test_gog_row_reads_the_same_way(self):
        deal = {"store": "GOG", "price": "$1.99", "discount_percent": 90}

        assert format_price_line(deal, "en") == "💰 **$1.99** · 🔥 **-90%**"

    def test_giveaway_is_labelled(self):
        assert format_price_line({"is_free": True, "price": "Gratis!"}, "id") == "🎁 **Gratis**"

    def test_zero_price_counts_as_free(self):
        assert format_price_line({"price": "Rp 0", "discount_percent": 100}, "en") == "🎁 **Free**"

    def test_full_price_row_has_no_percentage(self):
        assert format_price_line({"price": "$19.99", "discount_percent": 0}, "en") == "💰 **$19.99**"


class TestFormatQualityLine:
    def test_tier_with_reviews(self):
        assert format_quality_line({"tier": "A", "review_count": 12_500}, "en") == "⭐ **A** · 12.5k reviews"

    def test_tier_without_reviews(self):
        assert format_quality_line({"tier": "S", "review_count": 0}, "en") == "⭐ **S**"

    def test_localized_review_label(self):
        assert format_quality_line({"tier": "S", "review_count": 534_000}, "id") == "⭐ **S** · 534k ulasan"

    @pytest.mark.parametrize("deal", [{"store": "GOG", "discount_percent": 80}, {"store": "Epic Games"}])
    def test_store_without_review_data_gets_no_line(self, deal):
        assert format_quality_line(deal, "en") == ""

    def test_deal_model_has_no_tier_attribute(self):
        """``Deal`` predates the tier gate; it must not raise and must not add a line."""
        deal = Deal(title="Cyberpunk 2077", store="Steam", price="Rp 300.000")

        assert format_quality_line(deal, "en") == ""


class TestDealRow:
    def test_two_line_row_for_a_gog_deal(self):
        deal = {
            "title": "Alan Wake",
            "store": "GOG",
            "price": "$1.49",
            "discount_percent": 85,
            "tier": "A",
            "review_count": 2_500,
            "genres": "Action, Horror",
            "duration": "Tidak ada info",
            "store_link": "https://www.gog.com/en/game/alan_wake",
        }

        name, value = deal_row(deal, "id")

        assert name == "[**Alan Wake**](https://www.gog.com/en/game/alan_wake)"
        assert value == "> 💰 **$1.49** · 🔥 **-85%** · 🎲 GOG\n> ⭐ **A** · 2.5k ulasan · 🏷️ Action, Horror"

    def test_placeholder_lines_are_dropped(self):
        deal = {"title": "Bare", "store": "Steam", "price": "$4.99", "duration": "Tidak ada info", "genres": "Unknown"}

        name, value = deal_row(deal, "en")

        assert name == "**Bare**"
        assert value == "> 💰 **$4.99** · 🎮 Steam"

    def test_giveaway_row_carries_its_window_in_the_readers_language(self):
        deal = {
            "title": "Sorry We're Closed",
            "store": "Epic Games",
            "price": "Gratis!",
            "is_free": True,
            "free_until": "2026-11-05",
            "duration": "",
        }

        _, indonesian = deal_row(deal, "id")
        _, english = deal_row(deal, "en")

        assert indonesian == "> 🎁 **Gratis** · 🌟 Epic Games\n> ⏱️ Gratis sampai 5 Nov 2026"
        assert english == "> 🎁 **Free** · 🌟 Epic Games\n> ⏱️ Free until Nov 5, 2026"

    def test_promo_end_date_is_localized_not_stored_as_a_sentence(self):
        deal = {
            "title": "LISA",
            "store": "Epic Games",
            "price": "Diskon 40% - $14.99",
            "discount_percent": 40,
            "promo_until": "2026-11-10",
        }

        _, indonesian = deal_row(deal, "id")
        _, english = deal_row(deal, "en")

        assert "⏱️ Promo sampai 10 Nov 2026" in indonesian
        assert "⏱️ Deal ends Nov 10, 2026" in english

    def test_a_plain_duration_text_still_prints(self):
        deal = {"title": "Push", "store": "Steam", "price": "$2.99", "duration": "3 hari"}

        _, value = deal_row(deal, "id")

        assert "⏱️ 3 hari" in value

    def test_all_time_low_badge_is_appended(self):
        deal = {"title": "Cheap", "store": "Steam", "price": "$1.99", "discount_percent": 80, "is_all_time_low": True}

        _, value = deal_row(deal, "en")

        assert "📉 **[All-Time Low!]**" in value

    def test_deal_model_renders_without_extra_keys(self):
        deal = Deal(title="Cyberpunk 2077", store="Steam", price="Rp 300.000", genres="RPG", thumbnail="")

        name, value = deal_row(deal, "id")

        assert name == "**Cyberpunk 2077**"
        assert value.startswith("> 💰 **Rp 300.000** · 🎮 Steam")

    def test_genres_and_duration_can_be_hidden(self):
        deal = {"title": "Push", "store": "GOG", "price": "$2.99", "genres": "Action", "duration": "3 hari"}

        _, value = deal_row(deal, "en", show_genres=False, show_duration=False)

        assert value == "> 💰 **$2.99** · 🎲 GOG"


class TestFormatDuration:
    def test_dates_read_the_way_the_language_writes_them(self):
        from src.services.notification_formatter import format_date

        assert format_date("2026-11-05", "id") == "5 Nov 2026"
        assert format_date("2026-11-05", "en") == "Nov 5, 2026"
        assert format_date("2026-01-31T15:00:00Z", "id") == "31 Jan 2026"
        assert format_date("2026-05-01", "id") == "1 Mei 2026"
        assert format_date("2026-08-01", "id") == "1 Agu 2026"

    def test_an_unparsable_date_is_passed_through(self):
        from src.services.notification_formatter import format_date

        assert format_date("soon", "en") == "soon"
        assert format_date("", "en") == ""

    def test_free_window_beats_the_promo_window(self):
        from src.services.notification_formatter import format_duration

        deal = {"is_free": True, "free_until": "2026-11-05", "promo_until": "2026-11-10"}

        assert format_duration(deal, "en") == "Free until Nov 5, 2026"

    def test_placeholder_duration_renders_nothing(self):
        from src.services.notification_formatter import format_duration

        assert format_duration({"duration": "Tidak ada info"}, "en") == ""
        assert format_duration({}, "id") == ""


class TestNotificationEmbeds:
    def test_free_games_embed_prints_the_duration_once(self):
        from src.services.notification_formatter import free_games_embed

        deal = {
            "title": "Sorry We're Closed",
            "store": "Epic Games",
            "price": "Gratis!",
            "is_free": True,
            "free_until": "2026-11-05",
            "duration": "",
            "genres": "Horror",
            "thumbnail": "",
        }

        embed = free_games_embed([deal], "id")

        value = embed.fields[0].value
        assert value.count("Gratis sampai 5 Nov 2026") == 1
        assert value == "> 🎁 **Gratis** · 🌟 Epic Games\n> ⏱️ Gratis sampai 5 Nov 2026"

    def test_free_games_embed_falls_back_to_a_localized_window(self):
        from src.services.notification_formatter import free_games_embed

        deal = {"title": "Giveaway", "store": "Steam", "price": "Gratis!", "is_free": True, "duration": "Unknown"}

        embed = free_games_embed([deal], "en")

        assert "Limited time" in embed.fields[0].value

    def test_wishlist_embed_carries_price_and_quality(self):
        from src.services.notification_formatter import wishlist_discount_embed

        embed = wishlist_discount_embed(
            {
                "title": "Dying Light",
                "store": "Steam",
                "price": "$9.99",
                "discount_percent": 75,
                "tier": "A",
                "review_count": 12_500,
                "genres": "Zombie",
                "thumbnail": "",
            },
            "en",
        )

        assert embed.fields[0].value == "> 💰 **$9.99** · 🔥 **-75%** · 🎮 Steam\n> ⭐ **A** · 12.5k reviews · 🏷️ Zombie"

    def test_all_time_low_embed_keeps_the_previous_lowest(self):
        from src.services.notification_formatter import all_time_low_embed

        embed = all_time_low_embed(
            {
                "title": "Rust",
                "store": "Steam",
                "price": "$19.99",
                "discount_percent": 50,
                "tier": "S",
                "review_count": 534_000,
                "genres": "Action",
                "thumbnail": "",
            },
            [{"price": 24.99}],
            "id",
        )

        assert "> 📉 **Harga Terendah Sebelumnya**: $24.99" in embed.fields[0].value
