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
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# The pipeline records every scan in the price history. This tool replays recorded payloads, so
# those fixture prices must never reach the live state file: send the whole run to a scratch dir.
os.environ.setdefault("NEKO_DATA_DIR", tempfile.mkdtemp(prefix="neko-golden-"))
os.environ.setdefault("NEKO_LOG_DIR", tempfile.mkdtemp(prefix="neko-golden-logs-"))
os.environ.setdefault("DISCORD_TOKEN", "golden-tool")

import aiohttp  # noqa: E402

from tests.store_replay import (  # noqa: E402
    FIXTURES_DIR,
    ReplaySession,
    dump_expected,
    load_routes,
    scenario_calls,
)


async def collect() -> dict:
    """Replay every fixture scenario through the current implementation."""
    module = importlib.import_module("src.services.deal_pipeline")
    routes = load_routes()
    original = aiohttp.ClientSession
    aiohttp.ClientSession = lambda *args, **kwargs: ReplaySession(routes, *args, **kwargs)
    try:
        results = {}
        for name, call in scenario_calls(module).items():
            results[name] = await call()
        return results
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
