"""Replay recorded store payloads through the fetch layer.

The fixtures in ``tests/fixtures/`` are real API responses captured once. Replaying
them keeps store parsing deterministic and lets the refactor change *how* deals are
fetched without changing *what* is produced.
"""

import json
from pathlib import Path

import aiohttp

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Marker that identifies which fixture serves a URL.
# Ordered: the most specific markers must win over the generic ones. Steam search URLs
# also contain "cc=id"/"featuredcategories"-adjacent markers, so every search marker has
# to precede "cc=id".
ROUTE_MARKERS = {
    "currencyCode=IDR&sortBy=discount&page=2": "gog_catalog_page2_id.json",
    "currencyCode=USD&sortBy=discount&page=2": "gog_catalog_page2_us.json",
    "maxprice=free&sort_by=Discount_DESC&infinite=1&cc=id": "steam_search_free_id.json",
    "maxprice=free&sort_by=Discount_DESC&infinite=1&cc=us": "steam_search_free_us.json",
    "sort_by=Discount_DESC&infinite=1&cc=id": "steam_search_discount_id.json",
    "sort_by=Discount_DESC&infinite=1&cc=us": "steam_search_discount_us.json",
    "sort_by=Reviews_DESC&infinite=1&cc=id": "steam_search_reviews_id.json",
    "sort_by=Reviews_DESC&infinite=1&cc=us": "steam_search_reviews_us.json",
    "cc=id": "steam_featured_id.json",
    "countryCode=ID": "gog_catalog_id.json",
    "featuredcategories": "steam_featured_us.json",
    "freeGamesPromotions": "epic_free_us.json",
    "catalog.gog.com": "gog_catalog_us.json",
}


class ReplayResponse:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._payload = payload

    async def json(self):
        return self._payload

    async def text(self):
        return json.dumps(self._payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class ReplaySession:
    """Minimal aiohttp.ClientSession stand-in backed by the recorded fixtures."""

    def __init__(self, routes: dict[str, dict], *args, **kwargs):
        self.routes = routes
        self.requested_urls: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def get(self, url, params=None, **kwargs):
        self.requested_urls.append(url)
        for marker, payload in self.routes.items():
            if marker in url:
                return ReplayResponse(200, payload)
        return ReplayResponse(404, {})


def load_routes() -> dict[str, dict]:
    """Serve every request from the recorded fixtures, keyed by URL marker."""
    routes = {}
    for marker, filename in ROUTE_MARKERS.items():
        routes[marker] = json.loads((FIXTURES_DIR / filename).read_text())
    return routes


def patch_http(monkeypatch) -> list[ReplaySession]:
    """Route every aiohttp session created by the app through the fixtures."""
    routes = load_routes()
    created: list[ReplaySession] = []

    def factory(*args, **kwargs):
        session = ReplaySession(routes, *args, **kwargs)
        created.append(session)
        return session

    monkeypatch.setattr(aiohttp, "ClientSession", factory)
    return created


def load_expected() -> dict:
    return json.loads((FIXTURES_DIR / "expected_deals.json").read_text())


def scenario_calls(module) -> dict[str, object]:
    """Every replay scenario, shared by the golden test and the golden updater.

    ``module`` is ``src.services.deal_pipeline``; keeping one table means the test and
    the tool can never drift apart.
    """

    def call(name):
        return lambda: getattr(module, name)()

    return {
        "steam_search_us": call("fetch_steam_deals"),
        "steam_search_id": lambda: module.fetch_steam_deals("id"),
        "steam_featured_us": lambda: module.fetch_steam_deals("us", source="featured"),
        "steam_featured_id": lambda: module.fetch_steam_deals("id", source="featured"),
        "steam_free_us": call("fetch_steam_free_specials"),
        "steam_free_id": lambda: module.fetch_steam_free_specials("id"),
        "epic_free_us": call("fetch_epic_deals"),
        "epic_free_id": lambda: module.fetch_epic_deals("id"),
        "gog_catalog_us": call("fetch_gog_deals"),
        "gog_catalog_id": lambda: module.fetch_gog_deals("id"),
        "pipeline_us": lambda: module.fetch_deals(region="us", limit=50),
        "pipeline_id": lambda: module.fetch_deals(region="id", limit=50),
    }


def dump_expected(data: dict) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"
