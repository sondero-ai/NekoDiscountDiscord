#!/usr/bin/env python3
"""Report every Steam free-to-keep (100%-off) promotion exactly once.

One run is one poll, meant for a scheduled job (a Hermes cron script job or a systemd
timer): it queries the ``specials=1&maxprice=free`` search for the configured regions,
keeps the app ids that were never announced, and in ``--live`` mode posts each new
giveaway to a Discord webhook.

The default is a dry run. A dry run never posts and never writes the state file, so it
cannot swallow a giveaway that the live run should announce.

State: ``$NEKO_DATA_DIR/free_giveaway_state.json`` (pruned after 120 days).
Usage:
    python -m tools.free_giveaway_watch --json
    FREE_GIVEAWAY_WEBHOOK=<url> python -m tools.free_giveaway_watch --live
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

from src.config.paths import data_file
from src.services.deal_pipeline import fetch_steam_free_specials
from src.utils.discord_webhook import is_valid_webhook_url

DEFAULT_REGIONS = ("id", "us")
STATE_RETENTION_DAYS = 120
WEBHOOK_ENV = "FREE_GIVEAWAY_WEBHOOK"
ANNOUNCED_AT = "announced_at"
STATE_FILE = "free_giveaway_state.json"

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_SEND_FAILED = 3


def log(message: str) -> None:
    """Write one timestamped line to stderr (stdout stays machine-readable)."""
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{stamp} [free_giveaway_watch] {message}", file=sys.stderr)


def load_state(path: Path) -> dict[str, Any]:
    """Read the announced map; a missing or unreadable file counts as empty, never fatal."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"announced": {}}

    announced = raw.get("announced") if isinstance(raw, dict) else None
    return {"announced": announced if isinstance(announced, dict) else {}}


def prune_state(
    state: dict[str, Any],
    now: datetime.datetime | None = None,
    retention_days: int = STATE_RETENTION_DAYS,
) -> dict[str, Any]:
    """Drop entries older than the retention window so the file cannot grow forever.

    An entry whose timestamp cannot be parsed is kept: re-announcing a giveaway is the
    failure mode we care about, a stale line in a state file is not.
    """
    cutoff = (now or datetime.datetime.now(datetime.UTC)) - datetime.timedelta(days=retention_days)
    kept: dict[str, Any] = {}
    for app_id, entry in state.get("announced", {}).items():
        stamp = entry.get(ANNOUNCED_AT) if isinstance(entry, dict) else None
        try:
            seen_at = datetime.datetime.fromisoformat(str(stamp))
        except (TypeError, ValueError):
            kept[app_id] = entry
            continue
        if seen_at >= cutoff:
            kept[app_id] = entry
    return {"announced": kept}


def save_state(path: Path, state: dict[str, Any]) -> None:
    """Replace the state file atomically so a killed run cannot leave it half-written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(path.name + ".tmp")
    scratch.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    scratch.replace(path)


async def collect(regions: tuple[str, ...]) -> list[dict[str, Any]]:
    """Every free-to-keep promotion, one entry per app id (the first region wins)."""
    seen: set[str] = set()
    deals: list[dict[str, Any]] = []
    for region in regions:
        rows = await fetch_steam_free_specials(region)
        log(f"region={region} free_rows={len(rows)}")
        for deal in rows:
            app_id = str(deal.get("app_id") or "")
            if not app_id or app_id in seen:
                continue
            seen.add(app_id)
            deals.append({**deal, "region": region})
    return deals


def select_new(state: dict[str, Any], deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The deals whose app id was never announced before.

    A row without an app id is dropped: it cannot be deduped, and an announcement that
    repeats on every tick is worse than a missed one.
    """
    announced = state.get("announced", {})
    fresh: list[dict[str, Any]] = []
    for deal in deals:
        app_id = str(deal.get("app_id") or "")
        if not app_id or app_id in announced:
            continue
        fresh.append(deal)
    return fresh


def render(deal: dict[str, Any]) -> str:
    """One Discord message body for a giveaway."""
    app_id = deal.get("app_id")
    link = deal.get("store_link") or f"https://store.steampowered.com/app/{app_id}"
    region = str(deal.get("region") or "").upper()
    return f"🎁 **{deal.get('title', 'Unknown')}** — gratis (100% off) · Region {region}\n{link}"


def post(webhook_url: str, text: str) -> None:
    """POST one message; raises on any non-2xx answer so the caller can retry later."""
    payload = json.dumps({"content": text, "username": "NekoDiscount Giveaway"}).encode()
    request = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"webhook answered HTTP {response.status}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Announce new Steam free-to-keep promotions once.")
    parser.add_argument("--live", action="store_true", help="post and record state (default: dry run)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--region", action="append", default=None, help="scan this region; repeatable")
    parser.add_argument("--state", type=Path, default=None, help="state file path override")
    parser.add_argument("--webhook", default=None, help=f"webhook URL (default: ${WEBHOOK_ENV})")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    regions = tuple(args.region) if args.region else DEFAULT_REGIONS
    state_path = args.state or data_file(STATE_FILE)
    webhook = args.webhook or os.getenv(WEBHOOK_ENV, "")

    state = prune_state(load_state(state_path))
    known_before = len(state["announced"])

    deals = asyncio.run(collect(regions))
    fresh = select_new(state, deals)
    log(f"scanned={len(deals)} already_announced={known_before} new={len(fresh)} live={args.live}")

    if args.live and fresh and not is_valid_webhook_url(webhook):
        log(f"{WEBHOOK_ENV} is missing or not a canonical Discord webhook URL")
        return EXIT_CONFIG

    posted: list[Any] = []
    if args.live:
        stamp = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        for deal in fresh:
            try:
                post(webhook, render(deal))
            except Exception as exc:  # network, 4xx/5xx, DNS
                log(f"post failed for app_id={deal.get('app_id')}: {exc}")
                save_state(state_path, state)
                return EXIT_SEND_FAILED
            state["announced"][str(deal.get("app_id"))] = {ANNOUNCED_AT: stamp, "title": deal.get("title", "")}
            posted.append(deal)
        save_state(state_path, state)
        log(f"state written to {state_path} (announced={len(state['announced'])})")

    if args.json:
        print(json.dumps({"new": fresh, "announced_total": len(state["announced"])}, ensure_ascii=False, indent=2))
    elif fresh:
        for deal in fresh:
            print(render(deal))
    else:
        print("no new free-to-keep promotion")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(run())
