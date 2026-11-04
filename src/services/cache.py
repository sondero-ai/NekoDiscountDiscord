"""Deal cache behind one interface.

The cache used to be an Excel workbook driven by pandas: every read loaded the whole
file into a DataFrame, so a cache hit cost more than the HTTP request it replaced and
pandas had to be imported at runtime. This module keeps the same semantics (a key holds
a JSON list of deal dicts, entries expire after a TTL) on stdlib ``sqlite3``.

Entries are stored one row per key, so an expired key is deleted by an indexed
``DELETE`` rather than by rewriting every sheet.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config.paths import data_file
from src.utils.logger import log_event, logger

DEFAULT_TTL_SECONDS = 900

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache_entries (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    created_at REAL NOT NULL,
    ttl_seconds INTEGER NOT NULL
)
"""


class CacheBackend(ABC):
    """Read/write/expire interface the pipeline codes against."""

    def __init__(self, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
        self.hits = 0
        self.misses = 0
        self.expired_removed = 0

    @abstractmethod
    def get(self, key: str) -> list[dict[str, Any]] | None:
        """Return the cached value, or None when missing or expired."""

    @abstractmethod
    def set(self, key: str, value: list[dict[str, Any]]) -> None:
        """Store a value under ``key``, replacing any previous entry."""

    @abstractmethod
    def clear_expired(self) -> int:
        """Delete expired entries and return how many were removed."""

    @abstractmethod
    def clear_all(self) -> int:
        """Delete every entry and return how many were removed."""

    def stats(self) -> dict[str, Any]:
        """Counters for the healthcheck."""
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 3) if total else None,
            "entries": self.entry_count(),
            "expired_removed": self.expired_removed,
        }

    @abstractmethod
    def entry_count(self) -> int:
        """Number of stored entries, expired ones included."""

    async def aget(self, key: str) -> list[dict[str, Any]] | None:
        """Async wrapper: sqlite IO is blocking."""
        return await asyncio.to_thread(self.get, key)

    async def aset(self, key: str, value: list[dict[str, Any]]) -> None:
        """Async wrapper for :meth:`set`."""
        await asyncio.to_thread(self.set, key, value)

    async def aclear_expired(self) -> int:
        """Async wrapper for :meth:`clear_expired`."""
        return await asyncio.to_thread(self.clear_expired)

    async def aclear_all(self) -> int:
        """Async wrapper for :meth:`clear_all`."""
        return await asyncio.to_thread(self.clear_all)


class SqliteCacheBackend(CacheBackend):
    """SQLite-backed cache; one row per key with its own TTL."""

    def __init__(self, db_file: str | Path | None = None, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        super().__init__(ttl_seconds=ttl_seconds)
        self.db_file = str(db_file or data_file("deals_cache.sqlite3"))
        self._prepare()
        log_event(logger, "cache_backend_ready", file=self.db_file, ttl_seconds=ttl_seconds)

    # -- internals ---------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_file, timeout=5)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _prepare(self) -> None:
        """Create the schema, recovering from a corrupt database instead of crashing.

        A truncated file (an interrupted write, a full disk) makes sqlite raise on open;
        the operator cares that caching works, not about the damaged file, so it is moved
        aside and rebuilt.
        """
        try:
            with self._connect() as connection:
                connection.execute(SCHEMA)
                if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("quick_check failed")
        except sqlite3.DatabaseError as exc:
            self._recover(exc)

    def _recover(self, exc: Exception) -> None:
        path = Path(self.db_file)
        quarantined = path.with_suffix(path.suffix + f".corrupt-{datetime.now():%Y%m%d-%H%M%S}")
        try:
            if path.exists():
                path.replace(quarantined)
            with self._connect() as connection:
                connection.execute(SCHEMA)
        except OSError as move_error:  # cannot isolate it: report and run uncached
            log_event(
                logger,
                "cache_recovered",
                level=logging.ERROR,
                file=self.db_file,
                error=type(exc).__name__,
                detail=f"cannot quarantine: {move_error}",
            )
            return
        log_event(
            logger,
            "cache_recovered",
            level=logging.WARNING,
            file=self.db_file,
            quarantined=str(quarantined),
            error=type(exc).__name__,
        )

    def _run(self, operation: Callable[[sqlite3.Connection], Any], default: Any) -> Any:
        try:
            with self._connect() as connection:
                return operation(connection)
        except sqlite3.DatabaseError as exc:
            log_event(
                logger,
                "cache_operation_failed",
                level=logging.ERROR,
                file=self.db_file,
                error=type(exc).__name__,
                detail=str(exc),
            )
            return default

    # -- interface ---------------------------------------------------------
    def get(self, key: str) -> list[dict[str, Any]] | None:
        def operation(connection: sqlite3.Connection) -> list[dict[str, Any]] | None:
            row = connection.execute(
                "SELECT payload, created_at, ttl_seconds FROM cache_entries WHERE key = ?", (key,)
            ).fetchone()
            if row is None:
                return None
            payload, created_at, ttl_seconds = row
            if self._is_expired(created_at, ttl_seconds):
                connection.execute("DELETE FROM cache_entries WHERE key = ?", (key,))
                self.expired_removed += 1
                log_event(logger, "cache_entry_expired", key=key)
                return None
            return json.loads(payload)

        result = self._run(operation, default=None)
        if result is None:
            self.misses += 1
            return None
        self.hits += 1
        return result

    def set(self, key: str, value: list[dict[str, Any]]) -> None:
        payload = json.dumps(value)

        def operation(connection: sqlite3.Connection) -> None:
            connection.execute(
                "INSERT INTO cache_entries (key, payload, created_at, ttl_seconds) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET payload = excluded.payload, "
                "created_at = excluded.created_at, ttl_seconds = excluded.ttl_seconds",
                (key, payload, time.time(), self.ttl_seconds),
            )

        self._run(operation, default=None)

    def clear_expired(self) -> int:
        def operation(connection: sqlite3.Connection) -> int:
            cursor = connection.execute("DELETE FROM cache_entries WHERE created_at + ttl_seconds <= ?", (time.time(),))
            return cursor.rowcount or 0

        removed = self._run(operation, default=0)
        self.expired_removed += removed
        return removed

    def clear_all(self) -> int:
        def operation(connection: sqlite3.Connection) -> int:
            cursor = connection.execute("DELETE FROM cache_entries")
            return cursor.rowcount or 0

        return self._run(operation, default=0)

    def entry_count(self) -> int:
        def operation(connection: sqlite3.Connection) -> int:
            return int(connection.execute("SELECT COUNT(*) FROM cache_entries").fetchone()[0])

        return self._run(operation, default=0)

    def integrity_ok(self) -> tuple[bool, str]:
        """Check the database file the way the healthcheck needs it."""

        def operation(connection: sqlite3.Connection) -> tuple[bool, str]:
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
            return result == "ok", str(result)

        return self._run(operation, default=(False, f"{self.db_file} is unreadable"))

    @staticmethod
    def _is_expired(created_at: float, ttl_seconds: int) -> bool:
        return created_at + ttl_seconds <= time.time()


#: Shared instance used by the pipeline and the cogs.
deal_cache = SqliteCacheBackend()
