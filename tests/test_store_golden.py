"""Golden tests: recorded store payloads must always produce the same deals.

This is the safety net for the store-adapter refactor (R1). The fixtures are real
API responses, ``expected_deals.json`` is the output of the code as it was before
the refactor, and the comparison is exact.
"""

import importlib

import pytest

from tests.store_replay import dump_expected, load_expected, patch_http, scenario_calls

fetch_deals_module = importlib.import_module("src.services.deal_pipeline")

SCENARIOS = scenario_calls(fetch_deals_module)


async def pipeline():
    return await fetch_deals_module.fetch_deals(region="us", limit=50)


async def pipeline_id():
    return await fetch_deals_module.fetch_deals(region="id", limit=50)


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
async def test_store_output_is_stable(scenario, monkeypatch):
    patch_http(monkeypatch)
    expected = load_expected()[scenario]

    deals = await SCENARIOS[scenario]()

    assert deals == expected


async def test_pipeline_never_returns_unfree_promotions(monkeypatch):
    """A running sale is not a giveaway; only 0% promotions report is_free."""
    patch_http(monkeypatch)

    deals = await pipeline()

    free = [deal for deal in deals if deal.get("is_free")]
    assert free, "the recorded Epic payload contains one live giveaway"
    assert all(deal["price"] == "Gratis!" for deal in free)
    assert all("Segera Gratis" not in deal["price"] for deal in deals)


async def test_pipeline_respects_limit_and_sorting(monkeypatch):
    patch_http(monkeypatch)

    deals = await pipeline()

    assert len(deals) == 50
    from src.services.deal_filters import TIER_RANK

    keys = [(TIER_RANK.get(str(deal.get("tier") or ""), 2), -int(deal["discount_percent"])) for deal in deals]
    assert keys == sorted(keys)


async def test_pipeline_caps_steam_and_keeps_the_giveaway(monkeypatch):
    """Steam enumerates its whole catalogue; the pipeline must not let it bury the other stores."""
    patch_http(monkeypatch)

    deals = await pipeline()
    steam = [deal for deal in deals if deal["store"] == "Steam"]

    assert len(steam) <= 20
    assert any(deal["store"] == "GOG" for deal in deals)
    assert any(deal.get("is_free") for deal in deals)


def test_quality_filter_only_judges_rows_that_carry_review_data():
    from src.services.deal_filters import apply_quality_filter

    deals = [
        {"store": "Steam", "title": "Long tail", "tier": "C", "review_count": 12, "discount_percent": 90},
        {"store": "Steam", "title": "Known", "tier": "A", "review_count": 25_000, "discount_percent": 60},
        {"store": "Steam", "title": "Giveaway", "tier": "C", "review_count": 12, "is_free": True},
        {"store": "Steam", "title": "Fallback row", "discount_percent": 50},
        {"store": "GOG", "title": "No review data", "discount_percent": 40},
    ]

    kept = [deal["title"] for deal in apply_quality_filter(deals)]

    assert kept == ["Known", "Giveaway", "Fallback row", "No review data"]


def test_expected_file_is_sorted_json():
    """Keep the golden file diff-friendly."""
    from tests.store_replay import FIXTURES_DIR

    expected = load_expected()

    assert dump_expected(expected) == (FIXTURES_DIR / "expected_deals.json").read_text()
