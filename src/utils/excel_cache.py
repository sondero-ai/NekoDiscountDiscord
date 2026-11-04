"""Deprecated Excel cache — kept so old imports keep working for one release.

The cache backend is now :mod:`src.services.cache` (SQLite). This module forwards to it:
``ExcelCache("...")`` opens a SQLite file at that path, and the method names stay the
same. It will be deleted once nothing imports it; new code uses ``deal_cache``.
"""

from __future__ import annotations

import warnings
from typing import Any

from src.config.paths import data_file
from src.services.cache import DEFAULT_TTL_SECONDS, SqliteCacheBackend


class ExcelCache:
    """Compatibility wrapper around :class:`SqliteCacheBackend`."""

    def __init__(self, cache_file: str | None = None, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        warnings.warn(
            "src.utils.excel_cache.ExcelCache is deprecated; use src.services.cache.deal_cache",
            DeprecationWarning,
            stacklevel=2,
        )
        self.cache_file = str(cache_file or data_file("deals_cache.sqlite3"))
        self.cache_duration = None  # kept for callers that read it
        self._backend = SqliteCacheBackend(db_file=self.cache_file, ttl_seconds=ttl_seconds)

    def _sanitize_key(self, key: str) -> str:
        """Keys are plain SQLite text now; kept for backwards compatibility."""
        return key

    def get_data(self, key: str) -> list[dict[str, Any]] | None:
        """Return the cached deals for ``key``, or None when missing or expired."""
        return self._backend.get(key)

    def save_data(self, key: str, data: list[dict[str, Any]]) -> None:
        """Store ``data`` under ``key``."""
        self._backend.set(key, data)

    def clear_expired(self) -> int:
        """Remove expired entries and return how many were dropped."""
        return self._backend.clear_expired()

    def clear_all(self) -> int:
        """Remove every entry and return how many were dropped."""
        return self._backend.clear_all()


#: Single shared instance; callers should prefer ``src.services.cache.deal_cache``.
excel_cache = ExcelCache()
