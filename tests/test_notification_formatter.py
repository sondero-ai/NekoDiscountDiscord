"""Unit tests for the tier line shown in the daily update embed."""

import pytest

from src.models.deal import Deal
from src.services.notification_formatter import compact_review_count, format_tier_line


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


class TestFormatTierLine:
    def test_steam_row_with_tier_and_reviews(self):
        deal = {"store": "Steam", "tier": "A", "review_count": 12_500}

        assert format_tier_line(deal, "en") == "> ⭐ **Tier**: A · 12.5k reviews"

    def test_steam_row_without_review_count_shows_tier_only(self):
        assert format_tier_line({"tier": "S", "review_count": 0}, "en") == "> ⭐ **Tier**: S"

    def test_localized_label(self):
        assert format_tier_line({"tier": "S", "review_count": 534_000}, "id") == ("> ⭐ **Tier**: S · 534k ulasan")

    def test_store_without_review_data_gets_no_line(self):
        assert format_tier_line({"store": "GOG", "discount_percent": 80}, "en") == ""
        assert format_tier_line({"store": "Epic Games"}, "id") == ""

    def test_deal_model_has_no_tier_attribute(self):
        """``Deal`` predates the tier gate; it must not raise and must not add a line."""
        deal = Deal(title="Cyberpunk 2077", store="Steam", price="Rp 300.000")

        assert format_tier_line(deal, "en") == ""
