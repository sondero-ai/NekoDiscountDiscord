"""Error taxonomy for store clients.

Clients raise; the pipeline catches per store and keeps the results of the stores that
did work. Two failure classes matter during an incident:

- the store answered but with a shape we do not understand (``StoreSchemaChanged``)
  - the store is up and we are stale, so the fix is on our side;
- the store refused or timed out (``StoreError`` / ``StoreRateLimited``)
  - the fix is to wait or to stop hammering it.
"""

from __future__ import annotations

from typing import Any


class StoreError(Exception):
    """A store request failed in a way the caller must not ignore."""

    def __init__(self, store: str, detail: str, status: int | None = None) -> None:
        self.store = store
        self.detail = detail
        self.status = status
        super().__init__(f"{store}: {detail}" + (f" (status={status})" if status is not None else ""))


class StoreRateLimited(StoreError):
    """The store answered 429; ``retry_after`` is what it asked us to wait."""

    def __init__(self, store: str, detail: str, status: int | None = 429, retry_after: float | None = None) -> None:
        self.retry_after = retry_after
        super().__init__(store=store, detail=detail, status=status)


class StoreSchemaChanged(StoreError):
    """The payload arrived but no longer has the shape we parse.

    ``payload`` keeps a bounded sample for the log line, so an operator can see what
    changed without a debugger.
    """

    def __init__(self, store: str, detail: str, payload: Any = None) -> None:
        self.payload_sample = repr(payload)[:500] if payload is not None else None
        super().__init__(store=store, detail=detail, status=200)
