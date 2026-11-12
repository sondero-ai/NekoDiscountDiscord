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
from typing import Any

from src.api.errors import StoreError, StoreSchemaChanged
from src.config.paths import ENV_FILE, data_dir, data_file
from src.utils.heartbeat import heartbeat_age_seconds, read_heartbeat
from src.utils.logger import log_event, logger

JSON_SENTINEL = "HEALTHCHECK_JSON"
DEFAULT_MAX_HEARTBEAT_AGE_SECONDS = 900
PROBE_LIMIT = 1

#: A store probe is retried when the failure is a dropped connection rather than a broken contract.
#: This host's egress drops new connections in bursts (measured 2026-11-12: 36% of requests, at both
#: the routing and the resolver layer, bursts from 2s to 12s), so a single blip used to flip the
#: healthcheck to unhealthy and page the operator. Three attempts 5s apart outlast the longest burst
#: seen; a parse failure is never retried, because it will not fix itself and the retry only adds
#: load to a store that is already answering.
PROBE_ATTEMPTS = 3
PROBE_RETRY_DELAY_SECONDS = 5.0


def _check(name: str, ok: bool, detail: str, transient: bool = False) -> dict[str, Any]:
    """One check result.

    ``transient`` marks a failure the host's flaky egress can explain, so a watchdog can decide
    whether to page the operator now or to look again in a minute.
    """
    return {"name": name, "ok": ok, "detail": detail, "transient": transient}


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
    """A corrupt cache means every command re-scans the stores; check the file first."""
    from src.services.cache import deal_cache

    ok, detail = deal_cache.integrity_ok()
    if not ok:
        return _check("cache", False, f"{deal_cache.db_file} is unusable: {detail}")

    stats = deal_cache.stats()
    return _check(
        "cache",
        True,
        f"{deal_cache.db_file} ok; entries={stats['entries']} hits={stats['hits']} misses={stats['misses']}",
    )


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


def _is_transient(exc: BaseException) -> bool:
    """True when the failure looks like a dropped connection, not a broken payload contract."""
    if isinstance(exc, StoreSchemaChanged):
        return False
    if isinstance(exc, StoreError):
        # ``status is None`` means the request never got an answer: timeout, reset, DNS.
        return exc.status is None
    return isinstance(exc, (OSError, TimeoutError, asyncio.TimeoutError))


async def _probe_store(
    name: str,
    fetcher,
    attempts: int = PROBE_ATTEMPTS,
    retry_delay: float = PROBE_RETRY_DELAY_SECONDS,
) -> dict[str, Any]:
    """Probe one store, retrying a dropped connection before calling it a failure."""
    error: BaseException | None = None
    retried = False

    for attempt in range(1, attempts + 1):
        try:
            deals = await fetcher()
        except Exception as exc:  # noqa: BLE001 - the probe reports, it does not raise
            error = exc
            if attempt < attempts and _is_transient(exc):
                retried = True
                log_event(
                    logger,
                    "healthcheck_probe_retry",
                    level=30,
                    store=name,
                    attempt=attempt,
                    of=attempts,
                    detail=str(exc)[:200],
                )
                await asyncio.sleep(retry_delay)
                continue
            break
        else:
            detail = f"{len(deals)} deal(s) in a 1-deal probe"
            return _check(f"{name}_store", True, detail + (" (after a retry)" if retried else ""))

    if error is None:  # pragma: no cover - the loop returns or records an error before this point
        return _check(f"{name}_store", False, "probe produced no result")

    note = f" (retried {attempts - 1}x)" if retried else ""
    transient = _is_transient(error)
    if isinstance(error, StoreError):
        detail = f"{type(error).__name__}: {error.detail} (status={error.status}){note}"
    else:
        detail = f"{type(error).__name__}: {error}{note}"
    return _check(f"{name}_store", False, detail, transient=transient)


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

    failed = [check for check in checks if not check["ok"]]
    return {
        "ok": not failed,
        "checked_at": datetime.now(UTC).isoformat(),
        # True when every failure is one the host's flaky egress explains: the watchdog then
        # looks again instead of paging the operator.
        "network_trouble_only": bool(failed) and all(check["transient"] for check in failed),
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
