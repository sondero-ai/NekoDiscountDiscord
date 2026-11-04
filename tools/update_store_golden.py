"""Regenerate ``tests/fixtures/expected_deals.json`` from the recorded payloads.

Run this ONLY when store parsing changes on purpose: it rewrites the golden file
from whatever the current code produces, which throws away the regression signal
for the scenario it covers.

    .venv/bin/python tools/update_store_golden.py           # rewrite
    .venv/bin/python tools/update_store_golden.py --check   # exit 1 if stale

It never touches the network and never writes runtime state.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import aiohttp  # noqa: E402

from tests.store_replay import (  # noqa: E402
    FIXTURES_DIR,
    ReplaySession,
    dump_expected,
    load_routes,
)


async def collect() -> dict:
    """Replay every fixture scenario through the current implementation."""
    module = importlib.import_module("src.services.deal_pipeline")
    routes = load_routes()
    original = aiohttp.ClientSession
    aiohttp.ClientSession = lambda *args, **kwargs: ReplaySession(routes, *args, **kwargs)
    try:
        return {
            "steam_featured_us": await module.fetch_steam_deals("us"),
            "steam_featured_id": await module.fetch_steam_deals("id"),
            "steam_steamspy_top100_us": await module.fetch_steam_deals("us", endpoint="top100in2weeks"),
            "epic_free_us": await module.fetch_epic_deals("us"),
            "epic_free_id": await module.fetch_epic_deals("id"),
            "gog_catalog_us": await module.fetch_gog_deals("us"),
            "gog_catalog_id": await module.fetch_gog_deals("id"),
            "pipeline_us": await module.fetch_deals(region="us", limit=50),
            "pipeline_id": await module.fetch_deals(region="id", limit=50),
        }
    finally:
        aiohttp.ClientSession = original


def main() -> int:
    check_only = "--check" in sys.argv
    target = FIXTURES_DIR / "expected_deals.json"
    rendered = dump_expected(asyncio.run(collect()))

    if check_only:
        current = target.read_text() if target.exists() else ""
        if current != rendered:
            print("expected_deals.json is stale; rerun without --check to update it")
            return 1
        print("expected_deals.json is up to date")
        return 0

    target.write_text(rendered)
    print(f"wrote {target} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
