"""Liveness marker for the gateway connection.

``on_ready`` fires when Discord accepts the session; the file it writes is what the
healthcheck reads to answer "is the bot still connected, or is the process up while the
gateway session is dead?". Monitoring the process alone cannot tell those apart.
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config.paths import data_file
from src.utils.logger import log_event, logger

HEARTBEAT_FILE_NAME = "gateway_heartbeat.json"
HEARTBEAT_INTERVAL_SECONDS = 300


def heartbeat_file() -> Path:
    """Path of the heartbeat document."""
    return data_file(HEARTBEAT_FILE_NAME)


def write_heartbeat(**fields: Any) -> dict[str, Any]:
    """Record that the gateway session is alive right now."""
    payload: dict[str, Any] = {
        "pid": os.getpid(),
        "at": datetime.now(UTC).isoformat(),
        **fields,
    }
    try:
        path = heartbeat_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_to_json(payload))
    except OSError as exc:
        log_event(logger, "heartbeat_write_failed", error=type(exc).__name__, detail=str(exc))
    return payload


def read_heartbeat() -> dict[str, Any] | None:
    """Return the last heartbeat, or None when it is missing or unreadable."""
    path = heartbeat_file()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def heartbeat_age_seconds(payload: dict[str, Any] | None = None) -> float | None:
    """Seconds since the last heartbeat, or None when there is no usable timestamp."""
    payload = payload if payload is not None else read_heartbeat()
    if not payload or not payload.get("at"):
        return None
    try:
        written_at = datetime.fromisoformat(str(payload["at"]))
    except ValueError:
        return None
    if written_at.tzinfo is None:
        written_at = written_at.replace(tzinfo=UTC)
    return (datetime.now(UTC) - written_at).total_seconds()


async def _heartbeat_loop(interval_seconds: int) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        write_heartbeat()


def start_heartbeat_loop(interval_seconds: int = HEARTBEAT_INTERVAL_SECONDS) -> asyncio.Task | None:
    """Start the periodic heartbeat; returns None when there is no running loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    return loop.create_task(_heartbeat_loop(interval_seconds))


def _to_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2)
