"""Readiness probe for the bot: ``python -m src.healthcheck``.

Answers, in one command, the questions an operator asks when the bot looks quiet:

1. is the token present and loadable?
2. is the data directory writable (settings and cache can be saved)?
3. is the cache file readable?
4. does each store still answer, and with the shape we parse?
5. is the gateway session alive (heartbeat written by ``on_ready``)?

Exit code 0 when everything passes, 1 otherwise. ``--json`` prints one machine-readable
document for the watchdog; ``--no-network`` skips the store probes so the check is safe
to run in a test or on a metered host.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.api.errors import StoreError
from src.config.paths import ENV_FILE, data_dir, data_file
from src.utils.heartbeat import heartbeat_age_seconds, read_heartbeat

JSON_SENTINEL = "HEALTHCHECK_JSON"
DEFAULT_MAX_HEARTBEAT_AGE_SECONDS = 900
PROBE_LIMIT = 1


def _check(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def check_token() -> dict[str, Any]:
    """The token must come from the environment, never from a state file."""
    if os.getenv("DISCORD_TOKEN"):
        return _check("token", True, "DISCORD_TOKEN is set")

    from dotenv import load_dotenv

    load_dotenv(ENV_FILE)
    if os.getenv("DISCORD_TOKEN"):
        return _check("token", True, f"DISCORD_TOKEN loaded from {ENV_FILE}")
    return _check("token", False, f"no DISCORD_TOKEN in the environment or {ENV_FILE}")


def check_data_dir() -> dict[str, Any]:
    """Settings, wishlists and the cache are written here, so it has to be writable."""
    directory = data_dir()
    probe = data_file(".healthcheck-probe")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok")
        probe.unlink()
    except OSError as exc:
        return _check("data_dir", False, f"{directory} is not writable: {exc}")
    return _check("data_dir", True, f"{directory} is writable")


def check_cache() -> dict[str, Any]:
    """A corrupt workbook silently hides every cached deal, so read it for real."""
    import openpyxl

    from src.utils.excel_cache import excel_cache as shared_cache

    path = Path(shared_cache.cache_file)
    if not path.exists():
        return _check("cache", True, f"{path} does not exist yet; it is created on first write")

    try:
        openpyxl.load_workbook(path, read_only=True).close()
    except Exception as exc:  # noqa: BLE001 - any failure here means "cache unusable"
        return _check("cache", False, f"{path} is unreadable: {type(exc).__name__}: {exc}")
    return _check("cache", True, f"{path} readable")


def check_heartbeat(max_age_seconds: int = DEFAULT_MAX_HEARTBEAT_AGE_SECONDS) -> dict[str, Any]:
    """A live process with a stale heartbeat means the gateway session dropped."""
    payload = read_heartbeat()
    if payload is None:
        return _check("gateway_heartbeat", False, "no heartbeat file; the bot has not been ready yet")

    age = heartbeat_age_seconds(payload)
    if age is None:
        return _check("gateway_heartbeat", False, f"heartbeat has no usable timestamp: {payload}")
    if age > max_age_seconds:
        return _check("gateway_heartbeat", False, f"stale: last heartbeat {int(age)}s ago (pid {payload.get('pid')})")
    return _check(
        "gateway_heartbeat",
        True,
        f"last heartbeat {int(age)}s ago as {payload.get('user', 'unknown')} (pid {payload.get('pid')})",
    )


async def _probe_store(name: str, fetcher) -> dict[str, Any]:
    try:
        deals = await fetcher()
    except StoreError as exc:
        return _check(f"{name}_store", False, f"{type(exc).__name__}: {exc.detail} (status={exc.status})")
    except Exception as exc:  # noqa: BLE001 - the probe reports, it does not raise
        return _check(f"{name}_store", False, f"{type(exc).__name__}: {exc}")
    return _check(f"{name}_store", True, f"{len(deals)} deal(s) in a 1-deal probe")


async def check_stores(region: str = "us") -> list[dict[str, Any]]:
    """One cheap request per store: does it answer, and do we still understand it?"""
    from src.api.epic_client import EpicClient
    from src.api.gog_client import GogClient
    from src.api.steam_client import SteamClient

    return [
        await _probe_store("steam", lambda: SteamClient().fetch_deals(region=region, limit=PROBE_LIMIT)),
        await _probe_store("epic", lambda: EpicClient().fetch_deals(region=region, limit=PROBE_LIMIT)),
        await _probe_store("gog", lambda: GogClient().fetch_deals(region=region, limit=PROBE_LIMIT)),
    ]


async def run_checks(include_network: bool = True, region: str = "us") -> dict[str, Any]:
    """Run every check and return the report document."""
    checks = [check_token(), check_data_dir(), check_cache(), check_heartbeat()]
    if include_network:
        checks.extend(await check_stores(region=region))

    return {
        "ok": all(check["ok"] for check in checks),
        "checked_at": datetime.now(UTC).isoformat(),
        "checks": checks,
    }


def format_json(report: dict[str, Any]) -> str:
    """One line, prefixed with a sentinel.

    Importing the modules under test prints startup lines to stdout, so the document
    cannot be "the whole of stdout". The sentinel makes the line findable and the
    single-line form makes it unambiguous:

        HEALTHCHECK_JSON {"ok": false, ...}
    """
    return f"{JSON_SENTINEL} {json.dumps(report, separators=(',', ':'))}"


def parse_json_report(text: str) -> dict[str, Any]:
    """Extract the document from captured stdout; raise ValueError when absent."""
    for line in text.splitlines():
        if line.startswith(JSON_SENTINEL):
            return json.loads(line[len(JSON_SENTINEL) :].strip())
    raise ValueError(f"no {JSON_SENTINEL} line in the healthcheck output")


def silence_console_logging() -> None:
    """Stop the application logger from writing to stdout during a ``--json`` run.

    File logging stays on, so the run is still discoverable in ``logs/bot.log``.
    """
    from src.utils.logger import logger as app_logger

    for handler in list(app_logger.handlers):
        if isinstance(handler, logging.StreamHandler) and getattr(handler, "stream", None) is sys.stdout:
            app_logger.removeHandler(handler)


def format_human(report: dict[str, Any]) -> str:
    """One greppable line per check."""
    lines = [f"healthcheck ok={report['ok']} at={report['checked_at']}"]
    for check in report["checks"]:
        status = "ok" if check["ok"] else "FAIL"
        lines.append(f"  {status:<4} {check['name']}: {check['detail']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NekoDiscount readiness probe")
    parser.add_argument("--json", action="store_true", help="print one JSON document")
    parser.add_argument("--no-network", action="store_true", help="skip the store probes")
    parser.add_argument("--region", default="us", help="region used for the store probes")
    args = parser.parse_args(argv)

    if args.json:
        silence_console_logging()

    report = asyncio.run(run_checks(include_network=not args.no_network, region=args.region))

    print(format_json(report) if args.json else format_human(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
