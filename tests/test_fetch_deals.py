"""Unit tests for the multi-store deal fetching service.

Store clients and HTTP sessions are replaced with fakes; payloads are embedded
recordings of the real API responses.
"""

import importlib

import aiohttp
import pytest

from src.api.errors import StoreError, StoreSchemaChanged
from src.api.steam_client import SteamClient
from tests.support import async_getter, async_setter, sample_deals

fetch_deals_module = importlib.import_module("src.services.deal_pipeline")
pipeline_module = importlib.import_module("src.services.deal_pipeline")
cache_module = importlib.import_module("src.services.cache")
price_history_module = importlib.import_module("src.services.price_history")


def store_client(store):
    """Zero-arg factory handing the pipeline the same fake store instance."""
    return lambda: store


class FakeHTTPResponse:
    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload

    async def json(self):
        return self.payload


class AsyncContext:
    def __init__(self, value):
        self.value = value

    async def __aenter__(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value

    async def __aexit__(self, *exc_info):
        return False


class FakeHTTPSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    def get(self, url, params=None):
        self.calls.append({"url": url, "params": params})
        result = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return AsyncContext(result)


def patch_session(monkeypatch, responses):
    session = FakeHTTPSession(responses)
    monkeypatch.setattr(aiohttp, "ClientSession", lambda *args, **kwargs: session)
    return session


class FakeStore:
    """Callable store fetcher that records how it was invoked."""

    def __init__(self, deals=None, error=None):
        self.deals = deals or []
        self.error = error
        self.calls = []

    async def __call__(self, *args, **kwargs):
        self.calls.append({"args": args, "kwargs": kwargs})
        if self.error is not None:
            raise self.error
        return list(self.deals)

    async def fetch_deals(self, **kwargs):
        """Client-style entry point used by the pipeline."""
        return await self(**kwargs)


class TestSanitizeCacheKey:
    def test_replaces_excel_unsafe_characters(self):
        assert fetch_deals_module.sanitize_cache_key("all:us/steam?*[]") == "all_us_steam____"

    def test_truncates_long_keys(self):
        key = "x" * 40

        assert fetch_deals_module.sanitize_cache_key(key) == "x" * 30

    def test_keeps_short_safe_keys(self):
        assert fetch_deals_module.sanitize_cache_key("free_games:us") == "free_games_us"


class TestGetDiscountPercentage:
    @pytest.mark.parametrize(
        "price_text,expected",
        [
            ("", 0),
            (None, 0),
            ("Free", 100),
            ("Gratis!", 100),
            ("Diskon 35% - $9.99", 35),
            ("70% OFF", 70),
            ("$9.99", 0),
        ],
    )
    def test_parses_known_formats(self, price_text, expected):
        assert fetch_deals_module.get_discount_percentage(price_text) == expected


class TestFormatPriceByRegion:
    def test_usd(self):
        assert SteamClient().format_price_by_region(9.5, "us") == "$9.50"

    def test_usd_with_discount(self):
        assert SteamClient().format_price_by_region(9.5, "us", 50) == "Diskon 50% - $9.50"

    def test_idr(self):
        assert SteamClient().format_price_by_region(1.0, "id").startswith("Rp")

    def test_idr_with_discount(self):
        assert SteamClient().format_price_by_region(1.0, "id", 20).startswith("Diskon 20% - Rp")

    def test_jpy(self):
        assert SteamClient().format_price_by_region(2.0, "jp") == "¥280"

    def test_jpy_with_discount(self):
        assert SteamClient().format_price_by_region(2.0, "JPY", 10) == "Diskon 10% - ¥280"

    def test_invalid_value_falls_back(self):
        assert SteamClient().format_price_by_region("nope", "us") == "nope"


class TestApplyGenreFilter:
    def test_exact_genre_match(self):
        deals = [{"title": "A", "genres": "Action, RPG"}, {"title": "B", "genres": "Puzzle"}]

        assert [deal["title"] for deal in fetch_deals_module.apply_genre_filter(deals, "rpg")] == ["A"]

    def test_genre_inferred_from_title(self):
        deals = [{"title": "Space Horror Story", "genres": "Unknown"}]

        result = fetch_deals_module.apply_genre_filter(deals, "horror")

        assert result[0]["genres"] == "Horror"

    def test_partial_keyword_matching_when_few_results(self):
        deals = [
            {"title": "One", "genres": "Action Adventure"},
            {"title": "Two", "genres": "Adventure"},
            {"title": "Three", "genres": "RPG"},
        ]

        result = fetch_deals_module.apply_genre_filter(deals, "action adventure")

        assert {deal["title"] for deal in result} == {"One", "Two"}

    def test_title_fallback_when_genre_missing(self):
        deals = [{"title": "Cyberpunk Adventure", "genres": ""}]

        result = fetch_deals_module.apply_genre_filter(deals, "cyberpunk adventure")

        assert [deal["title"] for deal in result] == ["Cyberpunk Adventure"]

    def test_relaxed_keyword_fallback(self):
        deals = [{"title": "Zombie Survival", "genres": "Unknown"}]

        result = fetch_deals_module.apply_genre_filter(deals, "zombie tactics")

        assert [deal["title"] for deal in result] == ["Zombie Survival"]


class TestFetchDeals:
    async def test_combines_every_store_and_enriches_fields(self, monkeypatch):
        steam = FakeStore(sample_deals(2, ("Steam",)))
        epic = FakeStore([{"title": "Epic Game", "store": "Epic Games", "price": "Gratis!"}])
        gog = FakeStore([{"title": "GOG Game", "store": "GOG", "price": "Diskon 40% - $5"}])

        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=steam: store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=epic: store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=gog: store)

        deals = await pipeline_module.fetch_deals(region="us", limit=10)

        assert {deal["store"] for deal in deals} == {"Steam", "Epic Games", "GOG"}
        for deal in deals:
            assert deal["thumbnail"]
            assert deal["store_icon"]
            assert deal["store_color"]
            assert deal["duration"]
        epic_deal = next(deal for deal in deals if deal["store"] == "Epic Games")
        assert epic_deal["discount_percent"] == 100
        gog_deal = next(deal for deal in deals if deal["store"] == "GOG")
        assert gog_deal["discount_percent"] == 40

    async def test_sorts_by_discount_and_applies_limit(self, monkeypatch):
        monkeypatch.setattr(
            pipeline_module,
            "SteamClient",
            store_client(
                FakeStore(
                    [
                        {"title": "Small", "store": "Steam", "price": "$1", "discount_percent": 10},
                        {"title": "Huge", "store": "Steam", "price": "$1", "discount_percent": 90},
                        {"title": "Medium", "store": "Steam", "price": "$1", "discount_percent": 50},
                    ]
                ),
            ),
        )
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(limit=2)

        assert [deal["title"] for deal in deals] == ["Huge", "Medium"]

    async def test_store_filter_only_calls_matching_store(self, monkeypatch):
        steam = FakeStore(sample_deals(1, ("Steam",)))
        epic = FakeStore()
        gog = FakeStore()
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=steam: store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=epic: store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=gog: store)

        await pipeline_module.fetch_deals(store_filter="EPIC")

        assert steam.calls == []
        assert len(epic.calls) == 1
        assert gog.calls == []

    async def test_search_and_discount_filters(self, monkeypatch):
        monkeypatch.setattr(
            pipeline_module,
            "SteamClient",
            store_client(
                FakeStore(
                    [
                        {"title": "Elden Ring", "store": "Steam", "price": "$40", "discount_percent": 20},
                        {"title": "Elden Ring Deluxe", "store": "Steam", "price": "$50", "discount_percent": 80},
                        {"title": "Other", "store": "Steam", "price": "$5", "discount_percent": 90},
                    ]
                ),
            ),
        )
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(search_term="elden", discount_filter=50)

        assert [deal["title"] for deal in deals] == ["Elden Ring Deluxe"]

    async def test_genre_filter_is_applied(self, monkeypatch):
        monkeypatch.setattr(
            pipeline_module,
            "SteamClient",
            store_client(
                FakeStore(
                    [
                        {"title": "RPG One", "store": "Steam", "price": "$1", "genres": "RPG"},
                        {"title": "Puzzle One", "store": "Steam", "price": "$1", "genres": "Puzzle"},
                    ]
                ),
            ),
        )
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(genre_filter="rpg")

        assert [deal["title"] for deal in deals] == ["RPG One"]

    async def test_cache_hit_short_circuits_network(self, monkeypatch):
        cached = [{"title": "Cached", "store": "Steam", "price": "$1"}]
        store = FakeStore(sample_deals(1))
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=store: store)
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(cached))

        deals = await pipeline_module.fetch_deals(cache_key="all_deals:us")

        assert deals == cached
        assert store.calls == []

    async def test_cache_key_is_sanitized_and_results_cached(self, monkeypatch):
        stored = {}
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(None))
        monkeypatch.setattr(cache_module.deal_cache, "aset", async_setter(stored))
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=FakeStore(sample_deals(2, ("Steam",))): store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        await pipeline_module.fetch_deals(cache_key="all/deals:us")

        assert "all_deals_us" in stored

    async def test_cache_hit_applies_the_requested_limit(self, monkeypatch):
        # The entry is the full ranked list; a hit must still honour the caller's limit,
        # otherwise a small /cek would serve a larger one a truncated list.
        cached = [{"title": f"Game {index}", "store": "Steam", "price": "$1"} for index in range(5)]
        store = FakeStore(sample_deals(1))
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=store: store)
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(cached))

        deals = await pipeline_module.fetch_deals(cache_key="all_deals:us", limit=2)

        assert [deal["title"] for deal in deals] == ["Game 0", "Game 1"]
        assert store.calls == []

    async def test_cache_stores_the_list_before_the_limit_slice(self, monkeypatch):
        stored = {}
        monkeypatch.setattr(cache_module.deal_cache, "aget", async_getter(None))
        monkeypatch.setattr(cache_module.deal_cache, "aset", async_setter(stored))
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=FakeStore(sample_deals(6, ("Steam",))): store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(cache_key="all_deals:us", limit=2)

        assert len(deals) == 2
        assert len(stored["all_deals_us"]) == 6

    async def test_store_exception_results_in_empty_list(self, monkeypatch):
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=FakeStore(error=RuntimeError("boom")): store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        assert await pipeline_module.fetch_deals() == []

    async def test_limit_of_zero_keeps_all_deals(self, monkeypatch):
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=FakeStore(sample_deals(6, ("Steam",))): store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        assert len(await pipeline_module.fetch_deals(limit=0)) == 6


STEAM_FEATURED_PAYLOAD = {
    "specials": {
        "items": [
            {"id": 1, "name": "Special", "final_price": 999, "discount_percent": 50, "genres": [{"description": "RPG"}]}
        ]
    },
    "top_sellers": {"items": [{"id": 2, "name": "Seller", "final_price": 499, "discount_percent": 75}]},
}

EPIC_PAYLOAD = {
    "data": {
        "Catalog": {
            "searchStore": {
                "elements": [
                    {
                        "title": "Epic Free",
                        "promotions": {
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
                        "keyImages": [{"url": "https://cdn.example.com/e.jpg"}],
                        "tags": [{"name": "Action"}],
                    },
                    {
                        "title": "Epic Sale",
                        "promotions": {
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
                        "price": {"totalPrice": {"originalPrice": 2499, "discountPrice": 1499}},
                    },
                    {
                        "title": "Epic Soon",
                        "promotions": {"upcomingPromotionalOffers": [{"promotionalOffers": [{"startDate": "x"}]}]},
                    },
                    {
                        "title": "Epic Deal",
                        "price": {"totalPrice": {"originalPrice": 2000, "discountPrice": 1000}},
                        "tags": [],
                    },
                ]
            }
        }
    }
}


class TestFetchSteamDeals:
    async def test_featured_payload(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, STEAM_FEATURED_PAYLOAD)])

        deals = await fetch_deals_module.fetch_steam_deals("us", source="featured")

        assert [deal["title"] for deal in deals] == ["Special", "Seller"]
        assert deals[0]["genres"] == "RPG"
        assert deals[0]["price"] == "Diskon 50% - $9.99"

    async def test_a_null_catalog_block_raises_a_schema_error(self, monkeypatch):
        # "data": null must reach the schema guard, not blow up with AttributeError.
        patch_session(monkeypatch, [FakeHTTPResponse(200, {"data": None})])

        with pytest.raises(StoreSchemaChanged):
            await fetch_deals_module.fetch_epic_deals("us")

    async def test_a_null_catalog_level_raises_a_schema_error(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, {"data": {"Catalog": None}})])

        with pytest.raises(StoreSchemaChanged):
            await fetch_deals_module.fetch_epic_deals("us")

    async def test_non_200_status_raises(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(500, None)])

        with pytest.raises(StoreError):
            await fetch_deals_module.fetch_steam_deals("us")

    async def test_exception_propagates(self, monkeypatch):
        patch_session(monkeypatch, [RuntimeError("boom")])

        with pytest.raises(RuntimeError):
            await fetch_deals_module.fetch_steam_deals("us")


class TestFetchEpicDeals:
    async def test_payload_parsing(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        deals = await fetch_deals_module.fetch_epic_deals("us")

        titles = [deal["title"] for deal in deals]
        assert titles == ["Epic Free", "Epic Sale", "Epic Deal"]

        free_deal = deals[0]
        assert free_deal["discount_percent"] == 100
        assert free_deal["genres"] == "Action"
        assert free_deal["is_free"] is True
        # The end date is data; the sentence is built at render time, in the reader's language.
        assert free_deal["free_until"] == "2026-11-10"
        assert free_deal["promo_until"] is None
        assert free_deal["duration"] == ""

        # A running sale is also a promo block, but it is not free
        sale = deals[1]
        assert sale["is_free"] is False
        assert sale["price"] == "Diskon 40% - $14.99"
        assert sale["free_until"] is None
        assert sale["promo_until"] == "2026-11-10"

        assert deals[2]["discount_percent"] == 50

    async def test_upcoming_giveaways_are_not_listed(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        deals = await fetch_deals_module.fetch_epic_deals("us")

        # "Epic Soon" is not free yet, so it must not show up as a free game
        assert "Epic Soon" not in {deal["title"] for deal in deals}
        assert all(deal.get("price") != "Segera Gratis!" for deal in deals)

    async def test_region_id_prices(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        deals = await fetch_deals_module.fetch_epic_deals("id")

        by_title = {deal["title"]: deal for deal in deals}
        assert by_title["Epic Deal"]["price"].startswith("Diskon 50% - Rp")

    async def test_non_200_status_raises(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(500, None)])

        with pytest.raises(StoreError):
            await fetch_deals_module.fetch_epic_deals("us")

    async def test_exception_propagates(self, monkeypatch):
        patch_session(monkeypatch, [RuntimeError("boom")])

        with pytest.raises(RuntimeError):
            await fetch_deals_module.fetch_epic_deals("us")


class TestFetchGogDeals:
    async def test_delegates_to_gog_client(self, monkeypatch):
        captured = {}

        class StubClient:
            async def fetch_deals(self, region, limit):
                captured["region"] = region
                captured["limit"] = limit
                return [{"title": "GOG Game", "store": "GOG", "price": "$1"}]

        monkeypatch.setattr(fetch_deals_module, "GogClient", StubClient)

        deals = await fetch_deals_module.fetch_gog_deals("id", limit=7)

        assert captured == {"region": "id", "limit": 7}
        assert deals[0]["title"] == "GOG Game"


class TestStoreRowBudgets:
    """Each store gets a row budget so the deepest catalogue cannot fill the listing."""

    @staticmethod
    def patch_stores(monkeypatch, deals):
        monkeypatch.setattr(pipeline_module, "SteamClient", store_client(FakeStore(deals["Steam"])))
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(deals["Epic Games"]): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(deals["GOG"]): store)

    @staticmethod
    def rows(store, count):
        return [
            {
                "title": f"{store} {index}",
                "store": store,
                "app_id": str(index),
                "price": "$1",
                "discount_percent": 50 - (index % 10),
            }
            for index in range(count)
        ]

    async def test_each_store_is_capped(self, monkeypatch):
        self.patch_stores(
            monkeypatch,
            {"Steam": self.rows("Steam", 40), "GOG": self.rows("GOG", 60), "Epic Games": self.rows("Epic Games", 2)},
        )

        deals = await pipeline_module.fetch_deals(limit=200)

        counts = {}
        for deal in deals:
            counts[deal["store"]] = counts.get(deal["store"], 0) + 1
        assert counts == {"Steam": 20, "GOG": 28, "Epic Games": 2}

    async def test_a_store_filter_skips_the_cap(self, monkeypatch):
        self.patch_stores(
            monkeypatch,
            {"Steam": self.rows("Steam", 40), "GOG": self.rows("GOG", 60), "Epic Games": []},
        )

        deals = await pipeline_module.fetch_deals(store_filter="GOG", limit=200)

        assert len(deals) == 60

    async def test_the_cap_keeps_the_best_ranked_rows(self, monkeypatch):
        # Deals are ranked (tier, then discount) before the cap, so a store loses its worst rows.
        deals_in = [
            {"title": f"GOG {index}", "store": "GOG", "app_id": str(index), "price": "$1", "discount_percent": index}
            for index in range(30)
        ]
        self.patch_stores(monkeypatch, {"Steam": [], "GOG": deals_in, "Epic Games": []})

        deals = await pipeline_module.fetch_deals(limit=200)

        assert {deal["app_id"] for deal in deals} == {str(index) for index in range(2, 30)}


class TestPriceHistoryRecording:
    """The pipeline is the only writer of the price history; it also decides the ATL flag."""

    @staticmethod
    def patch_stores(monkeypatch, deals):
        monkeypatch.setattr(pipeline_module, "SteamClient", store_client(FakeStore(deals)))
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

    async def test_pipeline_records_every_scan(self, monkeypatch):
        self.patch_stores(
            monkeypatch, [{"title": "Hades", "store": "Steam", "price": "Diskon 50% - $9.99", "discount_percent": 50}]
        )

        await pipeline_module.fetch_deals(region="us")

        points = price_history_module.price_history_manager.get_price_history("Hades", "Steam", "us")
        assert [point["price"] for point in points] == [9.99]

    async def test_second_scan_flags_a_new_all_time_low(self, monkeypatch):
        self.patch_stores(monkeypatch, [{"title": "Hades", "store": "Steam", "price": "$9.99", "discount_percent": 50}])
        await pipeline_module.fetch_deals(region="us")

        self.patch_stores(monkeypatch, [{"title": "Hades", "store": "Steam", "price": "$4.99", "discount_percent": 75}])
        deals = await pipeline_module.fetch_deals(region="us")

        assert deals[0]["is_all_time_low"] is True
        assert price_history_module.price_history_manager.get_price_history("Hades", "Steam", "us")[-1]["price"] == 4.99

    async def test_first_scan_is_not_an_all_time_low(self, monkeypatch):
        self.patch_stores(monkeypatch, [{"title": "Hades", "store": "Steam", "price": "$9.99", "discount_percent": 50}])

        deals = await pipeline_module.fetch_deals(region="us")

        assert "is_all_time_low" not in deals[0]

    async def test_history_file_is_written_to_the_data_dir(self, monkeypatch):
        self.patch_stores(monkeypatch, [{"title": "Hades", "store": "Steam", "price": "$9.99", "discount_percent": 50}])

        await pipeline_module.fetch_deals(region="us")

        assert price_history_module.price_history_manager.path.exists()


class TestTierFilter:
    """``/cek tier=`` keeps rows at or above the requested tier."""

    def rows(self):
        return [
            {"title": "S game", "store": "Steam", "tier": "S", "discount_percent": 50},
            {"title": "A game", "store": "GOG", "tier": "A", "discount_percent": 50},
            {"title": "B game", "store": "GOG", "tier": "B", "discount_percent": 60},
            {"title": "C game", "store": "Steam", "tier": "C", "discount_percent": 90},
            {"title": "Epic giveaway", "store": "Epic Games", "discount_percent": 100},
        ]

    def test_tier_s_keeps_only_s_and_unranked_rows(self):
        kept = fetch_deals_module.apply_tier_filter(self.rows(), "S")

        assert [row["title"] for row in kept] == ["S game", "Epic giveaway"]

    def test_tier_a_keeps_s_and_a(self):
        kept = fetch_deals_module.apply_tier_filter(self.rows(), "A")

        assert [row["title"] for row in kept] == ["S game", "A game", "Epic giveaway"]

    def test_tier_b_keeps_everything_but_c(self):
        kept = fetch_deals_module.apply_tier_filter(self.rows(), "B")

        assert [row["title"] for row in kept] == ["S game", "A game", "B game", "Epic giveaway"]

    @pytest.mark.parametrize("value", [None, "", "all", "ALL", "C", "z"])
    def test_missing_or_unknown_tier_filters_nothing(self, value):
        assert len(fetch_deals_module.apply_tier_filter(self.rows(), value)) == 5

    def test_lowercase_choice_is_accepted(self):
        assert len(fetch_deals_module.apply_tier_filter(self.rows(), "s")) == 2

    async def test_pipeline_applies_the_filter(self, monkeypatch):
        steam = FakeStore(
            [
                {
                    "title": "S game",
                    "store": "Steam",
                    "tier": "S",
                    "price": "$1",
                    "discount_percent": 60,
                    "review_count": 200_000,
                },
                {
                    "title": "C game",
                    "store": "Steam",
                    "tier": "C",
                    "price": "$1",
                    "discount_percent": 90,
                    "review_count": 2_000,
                },
            ]
        )
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=steam: store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(limit=10, tier_filter="S")

        assert [deal["title"] for deal in deals] == ["S game"]

    async def test_pipeline_without_a_filter_keeps_every_tier(self, monkeypatch):
        steam = FakeStore(
            [
                {
                    "title": "S game",
                    "store": "Steam",
                    "tier": "S",
                    "price": "$1",
                    "discount_percent": 60,
                    "review_count": 200_000,
                },
                {
                    "title": "B game",
                    "store": "Steam",
                    "tier": "B",
                    "price": "$1",
                    "discount_percent": 70,
                    "review_count": 2_000,
                },
            ]
        )
        monkeypatch.setattr(pipeline_module, "SteamClient", lambda store=steam: store)
        monkeypatch.setattr(pipeline_module, "EpicClient", lambda store=FakeStore(): store)
        monkeypatch.setattr(pipeline_module, "GogClient", lambda store=FakeStore(): store)

        deals = await pipeline_module.fetch_deals(limit=10)

        assert len(deals) == 2


class TestIsTierFilter:
    @pytest.mark.parametrize("value", ["S", "a", "b", " B "])
    def test_accepts_real_tiers(self, value):
        assert fetch_deals_module.is_tier_filter(value) is True

    @pytest.mark.parametrize("value", [None, "", "all", "C", "z", 0])
    def test_rejects_the_rest(self, value):
        assert fetch_deals_module.is_tier_filter(value) is False
