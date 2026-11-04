"""Tests for the store error taxonomy and the pipeline's per-store failure handling."""

import importlib
import logging

from src.api.errors import StoreError, StoreRateLimited, StoreSchemaChanged
from src.utils.logger import log_event

pipeline_module = importlib.import_module("src.services.deal_pipeline")


class ErroredStore:
    """Store stand-in whose fetch raises what a real client raises."""

    def __init__(self, error):
        self.error = error

    async def fetch_deals(self, **kwargs):
        raise self.error


class WorkingStore:
    def __init__(self, deals):
        self.deals = deals

    async def fetch_deals(self, **kwargs):
        return list(self.deals)


def patch_stores(monkeypatch, steam=None, epic=None, gog=None):
    monkeypatch.setattr(pipeline_module, "SteamClient", lambda: steam or WorkingStore([]))
    monkeypatch.setattr(pipeline_module, "EpicClient", lambda: epic or WorkingStore([]))
    monkeypatch.setattr(pipeline_module, "GogClient", lambda: gog or WorkingStore([]))


class TestErrorTaxonomy:
    def test_store_error_carries_store_status_and_detail(self):
        error = StoreError(store="epic", detail="request rejected", status=403)

        assert error.store == "epic"
        assert error.status == 403
        assert "epic" in str(error) and "403" in str(error)

    def test_rate_limited_keeps_retry_after(self):
        error = StoreRateLimited(store="gog", detail="slow down", retry_after=12.5)

        assert isinstance(error, StoreError)
        assert error.retry_after == 12.5
        assert error.status == 429

    def test_schema_changed_keeps_a_bounded_payload_sample(self):
        payload = {"unexpected": "x" * 2000}

        error = StoreSchemaChanged(store="steam", detail="no categories", payload=payload)

        assert error.status == 200
        assert error.payload_sample is not None
        assert len(error.payload_sample) <= 500


class TestPipelineStoreFailures:
    async def test_one_failing_store_does_not_hide_the_others(self, monkeypatch):
        patch_stores(
            monkeypatch,
            steam=ErroredStore(StoreError(store="steam", detail="request rejected", status=403)),
            epic=WorkingStore([{"title": "Epic Free", "store": "Epic Games", "price": "Gratis!", "is_free": True}]),
        )
        failures: list[dict] = []

        deals = await pipeline_module.fetch_deals(failures=failures)

        assert [deal["title"] for deal in deals] == ["Epic Free"]
        assert failures == [{"store": "steam", "error": "StoreError", "status": 403, "detail": "request rejected"}]

    async def test_rate_limited_store_is_recorded_with_its_status(self, monkeypatch):
        patch_stores(
            monkeypatch,
            gog=ErroredStore(StoreRateLimited(store="gog", detail="slow down", retry_after=5)),
        )
        failures: list[dict] = []

        await pipeline_module.fetch_deals(failures=failures)

        assert failures[0]["store"] == "gog"
        assert failures[0]["error"] == "StoreRateLimited"
        assert failures[0]["status"] == 429

    async def test_schema_change_is_recorded_separately(self, monkeypatch):
        patch_stores(
            monkeypatch,
            epic=ErroredStore(StoreSchemaChanged(store="epic", detail="elements missing", payload={})),
        )
        failures: list[dict] = []

        await pipeline_module.fetch_deals(failures=failures)

        assert failures == [
            {"store": "epic", "error": "StoreSchemaChanged", "status": 200, "detail": "elements missing"}
        ]

    async def test_unexpected_store_bug_is_caught_and_recorded(self, monkeypatch):
        patch_stores(
            monkeypatch,
            steam=ErroredStore(RuntimeError("kaput")),
            gog=WorkingStore([{"title": "GOG Deal", "store": "GOG", "price": "$1"}]),
        )
        failures: list[dict] = []

        deals = await pipeline_module.fetch_deals(failures=failures)

        assert [deal["title"] for deal in deals] == ["GOG Deal"]
        assert failures == [{"store": "steam", "error": "RuntimeError", "status": None, "detail": "kaput"}]

    async def test_failures_are_optional(self, monkeypatch):
        """Existing callers that do not ask for a failure report keep working."""
        patch_stores(monkeypatch, steam=ErroredStore(StoreError(store="steam", detail="down", status=500)))

        assert await pipeline_module.fetch_deals() == []


class TestLogEvents:
    def test_event_line_is_greppable(self, caplog):
        with caplog.at_level(logging.INFO, logger="NekoDiscount"):
            log_event(pipeline_module.logger, "steam_fetch_ok", deals=3)

        assert caplog.messages[-1] == "steam_fetch_ok deals=3"

    def test_values_with_spaces_are_quoted(self, caplog):
        with caplog.at_level(logging.INFO, logger="NekoDiscount"):
            log_event(pipeline_module.logger, "steam_fetch_failed", detail="no usable answer")

        assert caplog.messages[-1] == "steam_fetch_failed detail='no usable answer'"

    def test_none_values_are_dropped(self, caplog):
        with caplog.at_level(logging.INFO, logger="NekoDiscount"):
            log_event(pipeline_module.logger, "cache_hit", key="all:us", store=None)

        assert caplog.messages[-1] == "cache_hit key=all:us"

    def test_events_have_no_emoji(self, caplog):
        """Event lines are for grep; the emoji belong to user-facing strings."""
        with caplog.at_level(logging.INFO, logger="NekoDiscount"):
            log_event(pipeline_module.logger, "gog_fetch_ok", deals=20)

        assert all(ord(char) < 0x2000 for char in caplog.messages[-1])
