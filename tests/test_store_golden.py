"""Golden tests: recorded store payloads must always produce the same deals.

This is the safety net for the store-adapter refactor (R1). The fixtures are real
API responses, ``expected_deals.json`` is the output of the code as it was before
the refactor, and the comparison is exact.
"""

import importlib

import pytest

from tests.store_replay import dump_expected, load_expected, patch_http

fetch_deals_module = importlib.import_module("src.services.deal_pipeline")


async def steam_featured():
    return await fetch_deals_module.fetch_steam_deals("us")


async def steam_steamspy():
    return await fetch_deals_module.fetch_steam_deals("us", endpoint="top100in2weeks")


async def epic_free():
    return await fetch_deals_module.fetch_epic_deals("us")


async def gog_catalog():
    return await fetch_deals_module.fetch_gog_deals("us")


async def steam_featured_id():
    return await fetch_deals_module.fetch_steam_deals("id")


async def epic_free_id():
    return await fetch_deals_module.fetch_epic_deals("id")


async def gog_catalog_id():
    return await fetch_deals_module.fetch_gog_deals("id")


async def pipeline():
    return await fetch_deals_module.fetch_deals(region="us", limit=50)


async def pipeline_id():
    return await fetch_deals_module.fetch_deals(region="id", limit=50)


SCENARIOS = {
    "steam_featured_us": steam_featured,
    "steam_featured_id": steam_featured_id,
    "steam_steamspy_top100_us": steam_steamspy,
    "epic_free_us": epic_free,
    "epic_free_id": epic_free_id,
    "gog_catalog_us": gog_catalog,
    "gog_catalog_id": gog_catalog_id,
    "pipeline_us": pipeline,
    "pipeline_id": pipeline_id,
}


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
    discounts = [deal["discount_percent"] for deal in deals]
    assert discounts == sorted(discounts, reverse=True)


def test_expected_file_is_sorted_json():
    """Keep the golden file diff-friendly."""
    from tests.store_replay import FIXTURES_DIR

    expected = load_expected()

    assert dump_expected(expected) == (FIXTURES_DIR / "expected_deals.json").read_text()
