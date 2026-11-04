"""Regression tests for the P2 maintenance pass.

Covers the free-game listing accuracy (Epic upcoming giveaways), the shared deal cache,
cache-expiry cleanup and rate-limiter bucket pruning.
"""

import importlib
import time

import pytest

from src.services.cache import SqliteCacheBackend

fetch_deals_module = importlib.import_module("src.services.deal_filters")
epic_client_module = importlib.import_module("src.api.epic_client")
pipeline_module = importlib.import_module("src.services.deal_pipeline")
user_preferences_module = importlib.import_module("src.services.user_preferences")
cache_module = importlib.import_module("src.services.cache")
rate_limiter_module = importlib.import_module("src.utils.rate_limiter")
feedback_cog_module = importlib.import_module("src.cogs.feedback_commands")
info_cog_module = importlib.import_module("src.cogs.info_commands")
settings_cog_module = importlib.import_module("src.cogs.settings_commands")
free_games_module = importlib.import_module("src.cogs.free_games")
free_games_service = importlib.import_module("src.services.fetch_free_games")


class TestEpicPromotionClassification:
    @pytest.mark.parametrize(
        ("promotions", "expected"),
        [
            ({}, (None, None)),
            ({"promotionalOffers": []}, (None, None)),
            # 0% off = giveaway
            (
                {
                    "promotionalOffers": [
                        {
                            "promotionalOffers": [
                                {
                                    "endDate": "2026-11-10T15:00:00.000Z",
                                    "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 0},
                                }
                            ]
                        }
                    ]
                },
                ("free", "2026-11-10"),
            ),
            # Any other percentage is a paid sale, not a giveaway
            (
                {
                    "promotionalOffers": [
                        {
                            "promotionalOffers": [
                                {
                                    "endDate": "2026-11-10T06:59:00.000Z",
                                    "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 60},
                                }
                            ]
                        }
                    ]
                },
                ("discount", "2026-11-10"),
            ),
            ({"upcomingPromotionalOffers": [{}]}, ("soon", None)),
        ],
    )
    def test_status(self, promotions, expected):
        assert epic_client_module.parse_epic_promotion(promotions) == expected

    def test_active_promotion_wins_over_upcoming(self):
        status, _ = epic_client_module.parse_epic_promotion(
            {
                "promotionalOffers": [{"promotionalOffers": [{"discountSetting": {"discountPercentage": 0}}]}],
                "upcomingPromotionalOffers": [{}],
            }
        )

        assert status == "free"


class TestIsFreeDeal:
    @pytest.mark.parametrize(
        ("deal", "expected"),
        [
            ({"price": "Segera Gratis!"}, False),
            ({"price": "Free soon"}, False),
            ({"price": "Gratis!"}, True),
            ({"price": "Free"}, True),
            ({"price": "0"}, True),
            ({"price": "100% off"}, True),
            ({"price": "Diskon 100% - Rp0"}, True),
            ({"price": "$1.99"}, False),
            ({"price": ""}, False),
            ({"price": "$1.99", "is_free": True}, True),
        ],
    )
    def test_detection(self, deal, expected):
        assert fetch_deals_module.is_free_deal(deal) is expected


class TestSharedCacheBackend:
    def test_every_module_uses_the_same_instance(self):
        shared = cache_module.deal_cache

        assert pipeline_module.deal_cache is shared
        assert feedback_cog_module.deal_cache is shared
        assert info_cog_module.deal_cache is shared
        assert user_preferences_module.deal_cache is shared


class TestClearExpired:
    def test_removes_only_stale_entries(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "cache.sqlite3", ttl_seconds=60)
        cache.set("fresh", [{"title": "a"}])
        cache.ttl_seconds = 0
        cache.set("stale", [{"title": "b"}])

        assert cache.clear_expired() == 1
        assert cache.get("fresh") == [{"title": "a"}]
        assert cache.get("stale") is None

    def test_missing_database_is_a_noop(self, tmp_path):
        cache = SqliteCacheBackend(tmp_path / "absent.sqlite3")

        assert cache.clear_expired() == 0


class TestRateLimiterPruning:
    async def test_idle_user_buckets_are_dropped(self):
        limiter = rate_limiter_module.RateLimiter()
        await limiter.add_request("help", "1")
        limiter.user_limits["help"]["2"] = [time.time() - 10_000]

        await limiter.check_rate_limit("help", "1")

        assert "2" not in limiter.user_limits["help"]
        assert "1" in limiter.user_limits["help"]

    async def test_recent_user_buckets_survive(self):
        limiter = rate_limiter_module.RateLimiter()
        await limiter.add_request("help", "1")
        await limiter.add_request("help", "2")

        await limiter.check_rate_limit("help", "1")

        assert {"1", "2"} <= set(limiter.user_limits["help"])


class TestFreeGameFiltering:
    async def test_upcoming_promotions_never_reach_the_free_list(self, monkeypatch):
        deals = [
            {"title": "Actually Free", "price": "Gratis!", "store": "Epic Games"},
            {"title": "Coming Soon", "price": "Segera Gratis!", "store": "Epic Games"},
            {"title": "Paid", "price": "$4.99", "store": "GOG"},
        ]

        async def fake_fetch_deals(region=None, limit=None, **kwargs):
            return deals

        monkeypatch.setattr(free_games_service, "fetch_deals", fake_fetch_deals)

        free = await free_games_service.fetch_free_games(region="us")

        assert [deal["title"] for deal in free] == ["Actually Free"]

    def test_cog_uses_the_shared_filter(self):
        assert free_games_module.is_free_deal is fetch_deals_module.is_free_deal
