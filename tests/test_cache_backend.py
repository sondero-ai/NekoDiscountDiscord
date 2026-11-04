"""Cache backend contract: TTL semantics, counters, corruption recovery, async wrappers."""

import asyncio
import json
import sqlite3
import time
from pathlib import Path

from src.services.cache import CacheBackend, SqliteCacheBackend


def store_stale(cache: SqliteCacheBackend, key: str, value: list, age_seconds: float) -> None:
    """Insert an entry with a backdated ``created_at`` so TTLs can be tested without sleeping."""
    with cache._connect() as connection:
        connection.execute(
            "INSERT INTO cache_entries (key, payload, created_at, ttl_seconds) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET payload = excluded.payload, "
            "created_at = excluded.created_at, ttl_seconds = excluded.ttl_seconds",
            (key, json.dumps(value), time.time() - age_seconds, cache.ttl_seconds),
        )


def make_cache(tmp_path: Path, ttl_seconds: int = 900) -> SqliteCacheBackend:
    return SqliteCacheBackend(db_file=tmp_path / "deals.sqlite3", ttl_seconds=ttl_seconds)


class TestTtlMatrix:
    def test_fresh_entry_is_returned(self, tmp_path):
        cache = make_cache(tmp_path)
        cache.set("k", [{"title": "Fresh"}])

        assert cache.get("k") == [{"title": "Fresh"}]

    def test_expired_entry_is_not_returned(self, tmp_path):
        cache = make_cache(tmp_path)
        store_stale(cache, "k", [{"title": "Old"}], 3600)

        assert cache.get("k") is None

    def test_missing_key_is_not_returned(self, tmp_path):
        cache = make_cache(tmp_path)

        assert cache.get("nope") is None

    def test_boundary_entry_just_inside_the_ttl_is_returned(self, tmp_path):
        cache = make_cache(tmp_path, ttl_seconds=60)
        store_stale(cache, "k", [{"title": "Borderline"}], 59)

        assert cache.get("k") == [{"title": "Borderline"}]

    def test_boundary_entry_just_outside_the_ttl_is_dropped(self, tmp_path):
        cache = make_cache(tmp_path, ttl_seconds=60)
        store_stale(cache, "k", [{"title": "Borderline"}], 61)

        assert cache.get("k") is None

    def test_corrupt_file_is_quarantined_and_rebuilt(self, tmp_path):
        db_file = tmp_path / "deals.sqlite3"
        db_file.write_bytes(b"not a database at all" * 100)

        cache = SqliteCacheBackend(db_file=db_file)

        assert cache.get("k") is None
        assert cache.set("k", [{"title": "After recovery"}]) is None
        assert cache.get("k") == [{"title": "After recovery"}]
        quarantined = list(tmp_path.glob("deals.sqlite3.corrupt-*"))
        assert len(quarantined) == 1
        assert quarantined[0].stat().st_size > 0

    def test_truncated_file_is_rebuilt_without_losing_availability(self, tmp_path):
        db_file = tmp_path / "deals.sqlite3"
        cache = make_cache(tmp_path)
        cache.set("k", [{"title": "Before"}])
        for suffix in ("", "-wal", "-shm"):
            path = tmp_path / f"deals.sqlite3{suffix}"
            if path.exists():
                path.unlink()
        db_file.write_bytes(b"")  # simulate an interrupted write that lost the header

        reopened = SqliteCacheBackend(db_file=db_file)

        assert reopened.get("k") is None  # the cached value is gone, but nothing crashes
        reopened.set("k", [{"title": "After"}])
        assert reopened.get("k") == [{"title": "After"}]


class TestCounters:
    def test_hits_and_misses_are_counted(self, tmp_path):
        cache = make_cache(tmp_path)
        cache.set("k", [{"title": "A"}])

        cache.get("k")
        cache.get("k")
        cache.get("missing")

        stats = cache.stats()
        assert stats["hits"] == 2
        assert stats["misses"] == 1
        assert stats["hit_rate"] == round(2 / 3, 3)

    def test_expired_entry_counts_as_a_miss_and_an_eviction(self, tmp_path):
        cache = make_cache(tmp_path)
        store_stale(cache, "k", [{"title": "Old"}], 3600)

        cache.get("k")

        stats = cache.stats()
        assert stats["hits"] == 0
        assert stats["misses"] == 1
        assert stats["expired_removed"] == 1
        assert stats["entries"] == 0

    def test_hit_rate_is_none_before_any_lookup(self, tmp_path):
        assert make_cache(tmp_path).stats()["hit_rate"] is None

    def test_entry_count_includes_expired_rows(self, tmp_path):
        cache = make_cache(tmp_path)
        cache.set("fresh", [{"title": "A"}])
        store_stale(cache, "stale", [{"title": "B"}], 3600)

        assert cache.entry_count() == 2
        assert cache.clear_expired() == 1
        assert cache.entry_count() == 1

    def test_clear_all_returns_the_number_of_rows(self, tmp_path):
        cache = make_cache(tmp_path)
        cache.set("a", [{"title": "A"}])
        cache.set("b", [{"title": "B"}])

        assert cache.clear_all() == 2
        assert cache.entry_count() == 0


class TestIntegrity:
    def test_integrity_ok_on_a_fresh_database(self, tmp_path):
        ok, detail = make_cache(tmp_path).integrity_ok()

        assert ok is True
        assert detail == "ok"

    def test_integrity_reports_a_broken_file(self, tmp_path):
        db_file = tmp_path / "broken.sqlite3"
        db_file.write_bytes(b"\x00" * 2048)
        cache = SqliteCacheBackend(db_file=tmp_path / "other.sqlite3")  # keeps this file untouched

        original_connect = cache._connect

        def connect_to_broken():
            return sqlite3.connect(db_file)

        cache._connect = connect_to_broken
        try:
            ok, detail = cache.integrity_ok()
        finally:
            cache._connect = original_connect

        assert ok is False
        assert detail


class TestAsyncWrappers:
    async def test_async_round_trip(self, tmp_path):
        cache = make_cache(tmp_path)

        await cache.aset("k", [{"title": "Async"}])

        assert await cache.aget("k") == [{"title": "Async"}]

    async def test_async_clear_expired_and_all(self, tmp_path):
        cache = make_cache(tmp_path)
        await cache.aset("fresh", [{"title": "A"}])
        store_stale(cache, "stale", [{"title": "B"}], 3600)

        assert await cache.aclear_expired() == 1
        assert await cache.aclear_all() == 1

    async def test_concurrent_writes_do_not_lose_entries(self, tmp_path):
        cache = make_cache(tmp_path)

        await asyncio.gather(*(cache.aset(f"key{index}", [{"title": str(index)}]) for index in range(20)))

        assert cache.entry_count() == 20
        assert await cache.aget("key7") == [{"title": "7"}]


class TestInterface:
    def test_sqlite_backend_implements_the_interface(self, tmp_path):
        assert isinstance(make_cache(tmp_path), CacheBackend)

    def test_deal_cache_is_the_shared_instance(self):
        from src.services.cache import deal_cache

        assert isinstance(deal_cache, SqliteCacheBackend)
        assert str(deal_cache.db_file).endswith(".sqlite3")
