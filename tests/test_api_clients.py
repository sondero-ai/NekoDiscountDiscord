"""Unit tests for the store API clients.

All HTTP traffic is replaced by fake aiohttp sessions; every payload below is a
trimmed recording of the real API shape.
"""

import aiohttp
import pytest

from src.api import base_client
from src.api.base_client import BaseAPIClient
from src.api.epic_client import EpicClient
from src.api.errors import StoreError, StoreRateLimited, StoreSchemaChanged
from src.api.gog_client import GogClient, _to_float
from src.api.steam_client import SteamClient


class FakeHTTPResponse:
    def __init__(self, status=200, payload=None, text="body"):
        self.status = status
        self.payload = payload
        self._text = text

    async def json(self):
        return self.payload

    async def text(self):
        return self._text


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
        # Reuse the last recorded response once the queue is exhausted.
        result = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return AsyncContext(result)


def patch_session(monkeypatch, responses):
    """Replace aiohttp.ClientSession with a fake returning ``responses`` in order."""
    session = FakeHTTPSession(responses)
    monkeypatch.setattr(base_client.aiohttp, "ClientSession", lambda *args, **kwargs: session)
    return session


class ConcreteClient(BaseAPIClient):
    def __init__(self, retry_count=3, retry_delay=0):
        super().__init__("https://api.example.com", retry_count=retry_count, retry_delay=retry_delay)

    async def fetch_deals(self, region="us", limit=20, **kwargs):
        return []


class TestBaseClientGet:
    async def test_returns_json_payload_on_200(self, monkeypatch):
        session = patch_session(monkeypatch, [FakeHTTPResponse(200, {"ok": True})])
        client = ConcreteClient()

        assert await client.get("/deals", params={"region": "us"}) == {"ok": True}
        assert session.calls[0]["url"] == "https://api.example.com/deals"
        assert session.calls[0]["params"] == {"region": "us"}

    async def test_full_url_overrides_base_url(self, monkeypatch):
        session = patch_session(monkeypatch, [FakeHTTPResponse(200, {"ok": True})])
        client = ConcreteClient()

        await client.get(full_url="https://other.example.com/x")

        assert session.calls[0]["url"] == "https://other.example.com/x"

    async def test_client_error_is_not_retried(self, monkeypatch):
        session = patch_session(monkeypatch, [FakeHTTPResponse(404, None)])
        client = ConcreteClient()

        with pytest.raises(StoreError) as excinfo:
            await client.get("/missing")

        assert excinfo.value.status == 404
        assert len(session.calls) == 1  # a rejected request is not worth repeating

    async def test_server_error_is_retried_then_succeeds(self, monkeypatch):
        session = patch_session(
            monkeypatch,
            [FakeHTTPResponse(500, None), FakeHTTPResponse(200, {"recovered": True})],
        )
        client = ConcreteClient()

        assert await client.get("/flaky") == {"recovered": True}
        assert len(session.calls) == 2

    async def test_raises_after_exhausting_retries(self, monkeypatch):
        session = patch_session(monkeypatch, [FakeHTTPResponse(503, None)])
        client = ConcreteClient(retry_count=2)

        with pytest.raises(StoreError) as excinfo:
            await client.get("/down")

        assert excinfo.value.status == 503
        assert len(session.calls) == 2

    async def test_rate_limit_is_reported_as_store_rate_limited(self, monkeypatch):
        session = patch_session(monkeypatch, [FakeHTTPResponse(429, None)])
        client = ConcreteClient()

        with pytest.raises(StoreRateLimited) as excinfo:
            await client.get("/limited")

        assert excinfo.value.status == 429
        assert len(session.calls) == 1

    async def test_client_error_exception_becomes_store_error(self, monkeypatch):
        patch_session(monkeypatch, [aiohttp.ClientConnectionError("boom")])
        client = ConcreteClient(retry_count=2)

        with pytest.raises(StoreError) as excinfo:
            await client.get("/broken")

        assert excinfo.value.status is None

    async def test_timeout_error_becomes_store_error(self, monkeypatch):
        patch_session(monkeypatch, [TimeoutError("slow")])
        client = ConcreteClient(retry_count=1)

        with pytest.raises(StoreError):
            await client.get("/slow")

    async def test_unexpected_error_propagates(self, monkeypatch):
        """A bug in the transport layer is ours to fix, not something to hide."""
        patch_session(monkeypatch, [RuntimeError("weird")])
        client = ConcreteClient(retry_count=1)

        with pytest.raises(RuntimeError):
            await client.get("/weird")


class TestFormatPriceByRegion:
    def setup_method(self):
        self.client = ConcreteClient()

    def test_indonesian_rupiah(self):
        assert self.client.format_price_by_region(1.5, "id") == "Rp22.500"

    def test_indonesian_rupiah_with_discount(self):
        assert self.client.format_price_by_region(2, "ID", 25) == "Diskon 25% - Rp30.000"

    def test_japanese_yen(self):
        assert self.client.format_price_by_region(10, "jp") == "¥1,400"

    def test_japanese_yen_with_discount(self):
        assert self.client.format_price_by_region(10, "JPY", 50).startswith("Diskon 50% - ")

    def test_usd_default(self):
        assert self.client.format_price_by_region(19.995, "us") == "$20.00"

    def test_usd_with_discount(self):
        assert self.client.format_price_by_region(19.99, "de", 30) == "Diskon 30% - $19.99"

    def test_string_price_is_parsed(self):
        assert self.client.format_price_by_region("12,5", "us") == "$12.50"

    def test_invalid_string_returns_original(self):
        assert self.client.format_price_by_region("free", "us") == "free"

    def test_invalid_number_is_rendered(self):
        assert self.client.format_price_by_region(float("nan"), "us") == "$nan"


STEAM_FEATURED_PAYLOAD = {
    "specials": {
        "items": [
            {
                "id": 10,
                "name": "Undiscounted Special",
                "final_price": 1999,
                "discount_percent": 0,
                "large_capsule_image": "https://cdn.example.com/10.jpg",
                "genres": [{"description": "Action"}, {"description": "Indie"}, {"id": "1"}],
            },
            {
                "id": 11,
                "name": "Half Off",
                "final_price": 999,
                "discount_percent": 50,
                "large_capsule_image": "https://cdn.example.com/11.jpg",
                "genres": "not-a-list",
            },
        ]
    },
    "top_sellers": {
        "items": [
            {"id": 12, "name": "Top Seller Deal", "final_price": 499, "discount_percent": 75},
            {"id": 13, "name": "Top Seller Full Price", "final_price": 2999, "discount_percent": 0},
        ]
    },
    "new_releases": {"items": []},
}


def _steam_search_row(
    app_id: str,
    title: str,
    discount: int = 50,
    price_minor: int = 1999,
    review_label: str = "Very Positive",
    review_count: int = 2500,
) -> str:
    """One search-result row in the real markup shape (attributes the parser anchors on)."""
    review = ""
    if review_count:
        tooltip = f"{review_label}&lt;br&gt;92% of the {review_count:,} user reviews for this game are positive."
        review = f'<span class="search_review_summary positive" data-tooltip-html="{tooltip}"></span>'
    discount_block = ""
    if discount:
        discount_block = (
            f'<div class="discount_block search_discount_block" data-discount="{discount}">'
            f'<div class="discount_pct">-{discount}%</div>'
            f'<div class="discount_final_price">discounted</div></div>'
        )
    return (
        f'<a href="https://store.steampowered.com/app/{app_id}/{title.replace(" ", "")}" '
        f'data-ds-appid="{app_id}" class="search_result_row">'
        f'<div class="search_name"><span class="title">{title}</span></div>'
        f"{review}{discount_block}"
        f'<div class="search_price_discount_combined" data-price-final="{price_minor}"></div>'
        f"</a>"
    )


def search_payload(rows: list[str]) -> dict:
    """The search endpoint's JSON envelope: ``total_count`` plus the rendered rows."""
    return {"success": 1, "total_count": len(rows), "results_html": "<div>" + "".join(rows) + "</div>"}


SEARCH_ROW_A = _steam_search_row("100", "Alpha", discount=50, price_minor=1999)
SEARCH_ROW_B = _steam_search_row(
    "200", "Beta", discount=90, price_minor=999, review_label="Overwhelmingly Positive", review_count=123_184
)
SEARCH_ROW_C = _steam_search_row(
    "300", "Gamma", discount=80, price_minor=1749, review_label="Mixed", review_count=15_000
)
SEARCH_ROW_FREE = _steam_search_row("400", "Giveaway", discount=100, price_minor=0, review_count=1200)
SEARCH_ROW_F2P = _steam_search_row("500", "Free To Play", discount=0, price_minor=0, review_count=100_000)
SEARCH_ROW_ID = _steam_search_row("600", "Rupiah Game", discount=50, price_minor=1_999_900)


class TestSteamClient:
    async def test_featured_deals_parsing(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, STEAM_FEATURED_PAYLOAD)])

        deals = await client.fetch_deals(region="us", limit=10, source="featured")

        titles = [deal["title"] for deal in deals]
        assert titles == ["Undiscounted Special", "Half Off", "Top Seller Deal"]
        assert deals[0]["price"] == "$19.99"
        assert deals[0]["genres"] == "Action, Indie"
        assert deals[1]["store"] == "Steam"
        assert deals[1]["genres"] == "Unknown"
        assert deals[2]["discount_percent"] == 75
        assert deals[2]["thumbnail"] == ""

    async def test_featured_deals_region_id_uses_rupiah(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, STEAM_FEATURED_PAYLOAD)])

        deals = await client.fetch_deals(region="id", limit=1, source="featured")

        # Steam already returns IDR for this region; the app truncates it to whole Rupiah.
        assert deals[0]["price"] == "Rp19"

    async def test_featured_deals_respects_limit(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, STEAM_FEATURED_PAYLOAD)])

        assert len(await client.fetch_deals(region="us", limit=2, source="featured")) == 2

    async def test_search_deals_merge_both_sorts_and_dedupe(self, monkeypatch):
        client = SteamClient()
        patch_session(
            monkeypatch,
            [
                FakeHTTPResponse(200, search_payload([SEARCH_ROW_A, SEARCH_ROW_B])),
                FakeHTTPResponse(200, search_payload([SEARCH_ROW_A, SEARCH_ROW_C])),
            ],
        )

        deals = await client.fetch_deals(region="us", limit=10)
        app_ids = [deal["app_id"] for deal in deals]

        assert app_ids == ["100", "200", "300"]  # A appears in both sorts, kept once
        assert [deal["tier"] for deal in deals] == ["B", "S", "B"]
        assert deals[0]["price"] == "Diskon 50% - $19.99"
        assert deals[0]["store_link"] == "https://store.steampowered.com/app/100/Alpha"
        assert deals[0]["review_count"] == 2_500
        assert deals[2]["review_label"] == "Mixed"
        assert deals[2]["tier"] == "B"  # 15 000 reviews alone would be A; the Mixed label demotes it

    async def test_search_region_id_price_uses_steam_idr(self, monkeypatch):
        client = SteamClient()
        patch_session(
            monkeypatch,
            [FakeHTTPResponse(200, search_payload([SEARCH_ROW_ID])), FakeHTTPResponse(200, search_payload([]))],
        )

        deals = await client.fetch_deals(region="id", limit=10)

        assert deals[0]["price"] == "Diskon 50% - Rp19.999"

    async def test_limit_keeps_both_sorts_represented(self, monkeypatch):
        client = SteamClient()
        deepest = [_steam_search_row(str(1000 + i), f"Deep{i}", discount=90, price_minor=1000) for i in range(10)]
        popular = [_steam_search_row(str(2000 + i), f"Known{i}", discount=50, price_minor=1000) for i in range(10)]
        patch_session(
            monkeypatch,
            [FakeHTTPResponse(200, search_payload(deepest)), FakeHTTPResponse(200, search_payload(popular))],
        )

        deals = await client.fetch_deals(region="us", limit=4)

        assert [deal["app_id"] for deal in deals] == ["1000", "2000", "1001", "2001"]

    async def test_free_specials_are_100_percent_off(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, search_payload([SEARCH_ROW_FREE]))])

        deals = await client.fetch_free_specials("us")

        assert [deal["app_id"] for deal in deals] == ["400"]
        assert deals[0]["is_free"] is True
        assert deals[0]["discount_percent"] == 100
        assert deals[0]["price"] == "Gratis!"

    async def test_free_specials_reject_free_to_play_rows(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, search_payload([SEARCH_ROW_F2P]))])

        assert await client.fetch_free_specials("us") == []

    async def test_search_rows_that_stop_parsing_raise(self, monkeypatch):
        client = SteamClient()
        markup = {"success": 1, "total_count": 18000, "results_html": "<div>redesigned markup</div>"}
        patch_session(monkeypatch, [FakeHTTPResponse(200, markup), FakeHTTPResponse(200, markup)])

        with pytest.raises(StoreSchemaChanged):
            await client.fetch_deals()

    async def test_one_broken_sort_still_returns_the_other(self, monkeypatch):
        client = SteamClient()
        broken = {"success": 1, "total_count": 18000, "results_html": "<div>redesigned markup</div>"}
        patch_session(
            monkeypatch, [FakeHTTPResponse(200, broken), FakeHTTPResponse(200, search_payload([SEARCH_ROW_A]))]
        )

        deals = await client.fetch_deals()

        assert [deal["app_id"] for deal in deals] == ["100"]

    async def test_empty_search_falls_back_to_featured(self, monkeypatch):
        client = SteamClient()
        patch_session(
            monkeypatch,
            [
                FakeHTTPResponse(200, search_payload([])),
                FakeHTTPResponse(200, search_payload([])),
                FakeHTTPResponse(200, STEAM_FEATURED_PAYLOAD),
            ],
        )

        deals = await client.fetch_deals(region="us", limit=3)

        assert [deal["title"] for deal in deals] == ["Undiscounted Special", "Half Off", "Top Seller Deal"]
        # Featured rows carry no review data, so they can never pass a quality gate.
        assert "tier" not in deals[0]

    async def test_include_free_merges_the_giveaway(self, monkeypatch):
        client = SteamClient()
        patch_session(
            monkeypatch,
            [
                FakeHTTPResponse(200, search_payload([SEARCH_ROW_A])),
                FakeHTTPResponse(200, search_payload([SEARCH_ROW_B])),
                FakeHTTPResponse(200, search_payload([SEARCH_ROW_FREE])),
            ],
        )

        deals = await client.fetch_deals(region="us", limit=10, include_free=True)
        free = [deal for deal in deals if deal.get("is_free")]

        assert [deal["app_id"] for deal in free] == ["400"]
        assert free[0]["price"] == "Gratis!"

    async def test_empty_payload_is_a_schema_change(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, None)])

        with pytest.raises(StoreSchemaChanged):
            await client.fetch_deals()

    async def test_get_app_details_success(self, monkeypatch):
        client = SteamClient()
        payload = {"42": {"success": True, "data": {"name": "Answer"}}}
        patch_session(monkeypatch, [FakeHTTPResponse(200, payload)])

        assert await client.get_app_details("42") == {"name": "Answer"}

    async def test_get_app_details_failure_paths(self, monkeypatch):
        client = SteamClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, {"42": {"success": False}})])
        assert await client.get_app_details("42") is None

        patch_session(monkeypatch, [FakeHTTPResponse(200, {})])
        assert await client.get_app_details("42") is None

    async def test_unexpected_error_propagates_to_the_pipeline(self, monkeypatch):
        client = SteamClient()

        async def boom(**kwargs):
            raise RuntimeError("kaput")

        monkeypatch.setattr(client, "get", boom)

        with pytest.raises(RuntimeError):
            await client.fetch_deals()


EPIC_PAYLOAD = {
    "data": {
        "Catalog": {
            "searchStore": {
                "elements": [
                    {
                        "title": "Freebie",
                        "promotions": {
                            "promotionalOffers": [
                                {
                                    "promotionalOffers": [
                                        {
                                            "startDate": "x",
                                            "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 0},
                                        }
                                    ]
                                }
                            ]
                        },
                        "keyImages": [{"url": "https://cdn.example.com/free.jpg"}],
                        "tags": [{"name": "Action"}, {"name": "Indie"}],
                    },
                    {
                        "title": "Upcoming Freebie",
                        "promotions": {"upcomingPromotionalOffers": [{"startDate": "y"}]},
                        "keyImages": [],
                        "tags": [],
                    },
                    {
                        "title": "Discounted Game",
                        "promotions": {},
                        "price": {"totalPrice": {"originalPrice": 2999, "discountPrice": 1499}},
                        "keyImages": [{"url": "https://cdn.example.com/disc.jpg"}],
                        "tags": [{"name": "RPG"}, {"name": ""}],
                    },
                    {
                        "title": "Full Price Game",
                        "price": {"totalPrice": {"originalPrice": 1999, "discountPrice": 1999}},
                    },
                    {
                        "title": "No Price Info",
                    },
                    {
                        "promotions": {"promotionalOffers": [{}]},
                    },
                ]
            }
        }
    }
}


class TestEpicClient:
    async def test_parses_free_upcoming_and_discounted_games(self, monkeypatch):
        client = EpicClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        deals = await client.fetch_deals(region="us", limit=10)

        by_title = {deal["title"]: deal for deal in deals}
        assert by_title["Freebie"]["price"] == "Gratis!"
        assert by_title["Freebie"]["discount_percent"] == 100
        assert by_title["Freebie"]["genres"] == "Action, Indie"
        assert by_title["Freebie"]["thumbnail"] == "https://cdn.example.com/free.jpg"
        # Upcoming giveaways are excluded: they are not free yet.
        assert "Upcoming Freebie" not in by_title
        assert by_title["Discounted Game"]["discount_percent"] == 50
        assert by_title["Discounted Game"]["price"] == "Diskon 50% - $14.99"
        assert by_title["Discounted Game"]["genres"] == "RPG"
        assert "Full Price Game" not in by_title
        assert "No Price Info" not in by_title

    async def test_region_id_uses_rupiah(self, monkeypatch):
        client = EpicClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        deals = await client.fetch_deals(region="id", limit=10)
        discounted = next(deal for deal in deals if deal["title"] == "Discounted Game")

        assert discounted["price"].startswith("Diskon 50% - Rp")

    async def test_respects_limit(self, monkeypatch):
        client = EpicClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, EPIC_PAYLOAD)])

        assert len(await client.fetch_deals(limit=1)) == 1

    async def test_empty_response_is_a_schema_change(self, monkeypatch):
        client = EpicClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, None)])

        with pytest.raises(StoreSchemaChanged):
            await client.fetch_deals()

    async def test_non_200_raises_store_error(self, monkeypatch):
        client = EpicClient()
        patch_session(monkeypatch, [FakeHTTPResponse(500, None)])

        with pytest.raises(StoreError):
            await client.fetch_deals()

    def test_helpers_handle_missing_fields(self):
        client = EpicClient()

        assert client._get_thumbnail({}) == ""
        assert client._get_genres({}) == "Unknown"
        assert client._get_price_info({}, "us") == ("Tidak ada info", 0, False)

    async def test_unexpected_error_propagates(self, monkeypatch):
        client = EpicClient()

        async def boom(**kwargs):
            raise RuntimeError("kaput")

        monkeypatch.setattr(client, "get", boom)

        with pytest.raises(RuntimeError):
            await client.fetch_deals()


GOG_PAYLOAD = {
    "products": [
        {
            "id": "1207658924",
            "title": "The Witcher 3",
            "price": {"final": "$9.99", "discount": "-50%", "finalMoney": {"amount": "9.99", "currency": "USD"}},
            "coverVertical": "https://cdn.example.com/w3.jpg",
            "genres": [{"name": "RPG"}, {"name": "Adventure"}, {"name": ""}],
            "storeLink": "https://gog.com/game/witcher3",
        },
        {
            "id": "1",
            "title": "Full Price",
            "price": {"final": "$19.99", "discount": "0%"},
            "genres": [],
        },
        {
            "id": "2",
            "title": "Derived Discount",
            "price": {
                "discount": None,
                "baseMoney": {"amount": "40.00", "currency": "USD"},
                "finalMoney": {"amount": "10.00", "currency": "USD"},
            },
            "genres": "Action",
            "coverHorizontal": "https://cdn.example.com/h.jpg",
        },
    ]
}


class TestGogClient:
    async def test_fetch_deals_parses_discounted_products(self, monkeypatch):
        client = GogClient()
        patch_session(monkeypatch, [FakeHTTPResponse(200, GOG_PAYLOAD)])

        deals = await client.fetch_deals(region="us", limit=10)

        assert len(deals) == 2
        witcher = deals[0]
        assert witcher["title"] == "The Witcher 3"
        assert witcher["price"] == "$9.99"
        assert witcher["discount_percent"] == 50
        assert witcher["genres"] == "RPG, Adventure"
        assert witcher["app_id"] == "1207658924"
        assert deals[1]["discount_percent"] == 75
        assert deals[1]["price"] == "10.00 USD"

    async def test_fetch_filtered_games_uses_filters(self, monkeypatch):
        client = GogClient()
        session = patch_session(monkeypatch, [FakeHTTPResponse(200, GOG_PAYLOAD)])

        deals = await client.fetch_filtered_games(region="us", limit=5, genres="rpg")

        assert len(deals) == 2
        assert "genres=rpg" in session.calls[0]["url"]

    async def test_empty_and_error_paths(self, monkeypatch):
        client = GogClient()

        patch_session(monkeypatch, [FakeHTTPResponse(200, None)])
        with pytest.raises(StoreSchemaChanged):
            await client.fetch_deals()
        with pytest.raises(StoreSchemaChanged):
            await client.fetch_filtered_games()

        async def boom(**kwargs):
            raise RuntimeError("kaput")

        monkeypatch.setattr(client, "get", boom)
        with pytest.raises(RuntimeError):
            await client.fetch_deals()
        with pytest.raises(RuntimeError):
            await client.fetch_filtered_games()

    def test_parse_discount_variants(self):
        assert GogClient._parse_discount({"discount": "-30%"}) == 30
        assert GogClient._parse_discount({"discount": "abc"}) == 0
        assert GogClient._parse_discount({"discount": -45}) == 45
        assert GogClient._parse_discount({"baseMoney": {"amount": 50}, "finalMoney": {"amount": 25}}) == 50
        assert GogClient._parse_discount({}) == 0

    def test_format_money_and_genres(self):
        assert GogClient._format_money({"amount": "9.99", "currency": "USD"}) == "9.99 USD"
        assert GogClient._format_money({}) == "N/A"
        assert GogClient._join_genres([{"name": "RPG"}, "Action", {"name": ""}]) == "RPG, Action"
        assert GogClient._join_genres([]) == "Unknown"
        assert GogClient._join_genres("Action") == "Action"
        assert GogClient._join_genres(None) == "Unknown"

    def test_product_without_price_is_skipped(self):
        client = GogClient()

        assert client._parse_product({"title": "Broken"}) is None
        assert client._parse_product({"title": "Broken", "price": {}}) is None

    def test_to_float_handles_bad_input(self):
        assert _to_float("1.5") == 1.5
        assert _to_float("abc") == 0.0
        assert _to_float(None) == 0.0


def test_api_package_exports_clients():
    from src.api import EpicClient as ExportedEpic
    from src.api import GogClient as ExportedGog
    from src.api import SteamClient as ExportedSteam

    assert ExportedSteam is SteamClient
    assert ExportedEpic is EpicClient
    assert ExportedGog is GogClient


@pytest.mark.parametrize("price,region", [(1.0, "us"), (2.0, "id")])
def test_format_price_smoke(price, region):
    client = ConcreteClient()
    assert isinstance(client.format_price_by_region(price, region), str)


class TestGogTiers:
    """GOG publishes ``reviewsCount`` and ``reviewsRating`` (0-50); both feed the tier."""

    @staticmethod
    def product(count, rating=None, discount="-50%"):
        return {
            "id": "1",
            "title": "Game",
            "price": {"discount": discount, "final": "$9.99"},
            "reviewsCount": count,
            "reviewsRating": rating,
            "genres": [{"name": "RPG"}],
        }

    def test_parse_adds_review_keys_and_tier(self):
        deal = GogClient()._parse_product(self.product(16_025, 48))

        assert (deal["review_count"], deal["review_rating"], deal["tier"]) == (16_025, 48, "S")

    def test_mid_count_is_a_tier(self):
        assert GogClient()._parse_product(self.product(5_000, 45))["tier"] == "A"

    def test_low_count_is_c(self):
        assert GogClient()._parse_product(self.product(110, 44))["tier"] == "C"

    def test_low_rating_demotes(self):
        assert GogClient()._parse_product(self.product(12_000, 30))["tier"] == "A"

    def test_missing_review_fields_do_not_break_parsing(self):
        product = {"id": "2", "title": "No reviews", "price": {"discount": "-30%", "final": "$5.00"}}

        deal = GogClient()._parse_product(product)

        assert (deal["review_count"], deal["review_rating"], deal["tier"]) == (0, None, "C")

    def test_string_rating_is_parsed(self):
        assert GogClient()._parse_product(self.product(500, "46"))["review_rating"] == 46

    async def test_fetch_deals_carries_the_tier(self, monkeypatch):
        patch_session(monkeypatch, [FakeHTTPResponse(200, GOG_PAYLOAD)])

        deals = await GogClient().fetch_deals(region="us", limit=10)

        assert all("tier" in deal for deal in deals)


class TestGogMalformedProducts:
    """A catalogue entry with a null where a block belongs must not take the store down."""

    async def test_a_null_price_block_is_skipped(self):
        from src.api.gog_client import GogClient

        assert GogClient()._parse_product({"id": "1", "title": "No price", "price": None}) is None

    async def test_a_missing_price_key_is_skipped(self):
        from src.api.gog_client import GogClient

        assert GogClient()._parse_product({"id": "1", "title": "No price"}) is None

    async def test_a_null_money_block_still_parses(self):
        from src.api.gog_client import GogClient

        deal = GogClient()._parse_product(
            {"id": "1", "title": "Priced", "price": {"discount": "-50%", "final": None, "finalMoney": None}}
        )

        assert deal is not None
        assert deal["price"] == "N/A"
        assert deal["discount_percent"] == 50

    async def test_a_null_beside_valid_rows_does_not_fail_the_page(self, monkeypatch):
        from src.api.gog_client import GogClient

        client = GogClient()
        rows = [
            {"id": "1", "title": "Good", "price": {"discount": "-60%", "final": "$4"}},
            {"id": "2", "title": "Null price", "price": None},
            {"id": "3", "title": "Bad type", "price": "not-a-dict"},
            {"id": "4", "title": "No discount", "price": {"discount": "0%"}},
            {"id": "5", "title": "Also good", "price": {"discount": "-20%", "final": "$8"}},
        ]

        async def fake_fetch_products(region, limit, sort, page=1):
            return rows if page == 1 else []

        monkeypatch.setattr(client, "_fetch_products", fake_fetch_products)

        deals = await client.fetch_deals(limit=10)

        assert [deal["app_id"] for deal in deals] == ["1", "5"]

    def test_the_discount_parser_accepts_nothing(self):
        from src.api.gog_client import GogClient

        assert GogClient()._parse_discount(None) == 0
        assert GogClient()._parse_discount({}) == 0
        assert GogClient()._format_money(None) == "N/A"


class TestGogSliceMerge:
    """``fetch_deals`` merges two pages of the same catalog sort.

    Sorting does not move GOG's catalogue (``popularity`` and ``discount`` return the same
    products in the same order), so the slices are pages, and each request asks for the largest
    page the endpoint accepts.
    """

    @staticmethod
    def product(app_id, discount="-50%"):
        return {
            "id": str(app_id),
            "title": f"Game {app_id}",
            "price": {"discount": discount, "final": "$9.99"},
            "reviewsCount": 1_000,
            "reviewsRating": 45,
            "genres": [{"name": "RPG"}],
        }

    def client(self, monkeypatch, pages):
        client = GogClient()
        calls = []

        async def fake_fetch_products(region, limit, sort, page=1):
            calls.append({"slice": f"{sort}:p{page}", "limit": limit})
            rows = pages.get((sort, page), [])
            if isinstance(rows, Exception):
                raise rows
            return rows

        monkeypatch.setattr(client, "_fetch_products", fake_fetch_products)
        return client, calls

    async def test_merges_both_pages_and_dedupes(self, monkeypatch):
        client, calls = self.client(
            monkeypatch,
            {
                ("discount", 1): [self.product(1), self.product(2), self.product(3)],
                ("discount", 2): [self.product(2), self.product(3), self.product(4)],
            },
        )

        deals = await client.fetch_deals(limit=10)

        assert [call["slice"] for call in calls] == ["discount:p1", "discount:p2"]
        assert [deal["app_id"] for deal in deals] == ["1", "2", "3", "4"]

    async def test_every_request_asks_for_the_largest_page(self, monkeypatch):
        from src.api.gog_client import CATALOG_PAGE_SIZE

        client, calls = self.client(monkeypatch, {("discount", 1): [self.product(1)]})

        await client.fetch_deals(limit=5)

        assert all(call["limit"] == CATALOG_PAGE_SIZE for call in calls)
        assert CATALOG_PAGE_SIZE == 100

    async def test_round_robin_keeps_both_pages_under_a_tight_limit(self, monkeypatch):
        client, _ = self.client(
            monkeypatch,
            {
                ("discount", 1): [self.product(10), self.product(11)],
                ("discount", 2): [self.product(20), self.product(21)],
            },
        )

        deals = await client.fetch_deals(limit=2)

        assert [deal["app_id"] for deal in deals] == ["10", "20"]

    async def test_explicit_sort_makes_one_request(self, monkeypatch):
        client, calls = self.client(monkeypatch, {("popularity", 1): [self.product(1)]})

        deals = await client.fetch_deals(limit=5, sort="popularity")

        assert [call["slice"] for call in calls] == ["popularity:p1"]
        assert [deal["app_id"] for deal in deals] == ["1"]

    async def test_one_broken_page_still_returns_the_other(self, monkeypatch):
        client, _ = self.client(
            monkeypatch,
            {
                ("discount", 1): [self.product(1)],
                ("discount", 2): StoreSchemaChanged(store="gog", detail="no products"),
            },
        )

        deals = await client.fetch_deals(limit=5)

        assert [deal["app_id"] for deal in deals] == ["1"]

    async def test_both_pages_broken_raises(self, monkeypatch):
        client, _ = self.client(
            monkeypatch,
            {
                ("discount", 1): StoreSchemaChanged(store="gog", detail="no products"),
                ("discount", 2): StoreSchemaChanged(store="gog", detail="no products"),
            },
        )

        with pytest.raises(StoreSchemaChanged):
            await client.fetch_deals(limit=5)

    async def test_pages_without_any_discount_return_nothing(self, monkeypatch):
        client, _ = self.client(monkeypatch, {("discount", 1): [self.product(1, "0%")], ("discount", 2): []})

        assert await client.fetch_deals(limit=5) == []
