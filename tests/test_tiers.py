"""Unit tests for the per-store tier scale in ``src/models/tiers.py``."""

import pytest

from src.models.tiers import (
    GOG_THRESHOLDS,
    STEAM_THRESHOLDS,
    TIERS,
    demote,
    tier_from_count,
    tier_from_gog_reviews,
)


class TestSteamScale:
    @pytest.mark.parametrize(
        ("count", "expected"),
        [(0, "C"), (999, "C"), (1_000, "B"), (9_999, "B"), (10_000, "A"), (99_999, "A"), (100_000, "S")],
    )
    def test_thresholds(self, count, expected):
        assert tier_from_count(count, STEAM_THRESHOLDS) == expected

    def test_default_is_the_steam_scale(self):
        assert tier_from_count(123_456) == "S"


class TestGogScale:
    @pytest.mark.parametrize(
        ("count", "expected"),
        [(0, "C"), (499, "C"), (500, "B"), (1_999, "B"), (2_000, "A"), (9_999, "A"), (10_000, "S")],
    )
    def test_thresholds_are_lower_than_steam(self, count, expected):
        assert tier_from_count(count, GOG_THRESHOLDS) == expected

    def test_sixteen_thousand_reviews_is_top_tier_on_gog_not_steam(self):
        """The whole point of a second scale: GOG's biggest title would be mid-tier on Steam."""
        assert tier_from_count(16_025, GOG_THRESHOLDS) == "S"
        assert tier_from_count(16_025, STEAM_THRESHOLDS) == "A"

    def test_low_rating_demotes_one_step(self):
        assert tier_from_gog_reviews(12_000, rating=46) == "S"
        assert tier_from_gog_reviews(12_000, rating=30) == "A"

    def test_missing_rating_does_not_demote(self):
        assert tier_from_gog_reviews(12_000, rating=None) == "S"

    def test_rating_at_the_floor_is_kept(self):
        assert tier_from_gog_reviews(12_000, rating=35) == "S"

    def test_lowest_tier_cannot_be_demoted_further(self):
        assert tier_from_gog_reviews(10, rating=30) == "C"


class TestDemote:
    def test_walks_down_the_ladder(self):
        assert [demote(tier) for tier in TIERS] == ["A", "B", "C", "C"]

    def test_unknown_tier_falls_to_the_bottom(self):
        assert demote("X") == "C"
        assert demote("") == "C"
