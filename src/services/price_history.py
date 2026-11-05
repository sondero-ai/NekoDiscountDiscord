"""Price history and all-time-low detection.

The history is a plain JSON file (``data/price_history.json``) shaped as
``{region: {store: {title: [point, ...]}}}`` where a point is
``{price, date, discount, currency, is_free}``.

It exists for two things: the ``📉 all-time low`` badge on a deal row and the all-time-low
notification. Both were dead before this module was rewritten:

* nothing ever wrote the file — points were only appended from ``/cek`` and saved every *tenth*
  point *per game*, so a game seen once was never persisted and the file never appeared;
* ``is_all_time_low`` returned ``True`` for a game with no history at all (everything is an
  all-time low when you know nothing) and ``False`` for a genuine new low, because the current
  price was already in the history it was compared against.

So the rule is now explicit: a deal is at an all-time low when at least one earlier, non-free
point exists **and** the current price is strictly below the cheapest of them. A price that only
repeats the previous low is not an all-time low again. The flag is decided here, once per scan,
*before* the point is appended — ``is_all_time_low`` on the deal row is the single source of
truth for the badge and the notification.
"""

from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path
from typing import Any

from src.config.paths import data_file
from src.utils.logger import log_event, logger

#: Where the history lives. Resolved lazily through the module attribute so tests can point it
#: at a temporary directory after import.
PRICE_HISTORY_FILE = str(data_file("price_history.json"))

#: Points kept per game (oldest dropped first).
MAX_POINTS_PER_GAME = 50

#: Games kept in total; the least recently seen are dropped beyond this.
MAX_TRACKED_GAMES = 5000

#: A game with no price point this long is forgotten.
PRUNE_AFTER_DAYS = 180

_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "Rp": "IDR"}

_NUMBER_RE = re.compile(r"\d[\d.,]*")

#: ``Diskon 50% - ``, ``-50% ``, ``50% OFF `` — Steam and Epic embed the discount in the price.
_DISCOUNT_PREFIX_RE = re.compile(r"^\s*(?:diskon\s*)?\d{1,3}\s*%\s*(?:off)?\s*[-–:]?\s*", re.IGNORECASE)


class PriceHistoryManager:
    """Reads, extends and persists the price history."""

    def __init__(self, path: Path | str | None = None) -> None:
        self._path = Path(path) if path is not None else None
        # {region: {store: {title: [{price, date, discount, currency, is_free}]}}}
        self.price_history: dict[str, Any] = {}
        self.load_price_history()

    @property
    def path(self) -> Path:
        """The history file, resolved now so a test can redirect ``PRICE_HISTORY_FILE``."""
        return self._path or Path(PRICE_HISTORY_FILE)

    # -- persistence ---------------------------------------------------------

    def load_price_history(self) -> None:
        """Load the history; a missing, empty or corrupt file starts an empty history."""
        try:
            with open(self.path, encoding="utf-8") as handle:
                loaded = json.load(handle)
        except FileNotFoundError:
            self.price_history = {}
            return
        except (json.JSONDecodeError, OSError) as exc:
            log_event(logger, "price_history_unreadable", level=30, path=str(self.path), detail=str(exc))
            self.price_history = {}
            return

        if not isinstance(loaded, dict):
            log_event(logger, "price_history_invalid", level=30, path=str(self.path))
            self.price_history = {}
            return

        self.price_history = loaded
        log_event(logger, "price_history_loaded", path=str(self.path), regions=len(loaded))

    def save_price_history(self) -> None:
        """Write the history atomically: a reader sees either the old or the new file."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(self.price_history, handle, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        except (OSError, TypeError, ValueError) as exc:
            log_event(logger, "price_history_save_failed", level=40, path=str(self.path), detail=str(exc))

    # -- recording -----------------------------------------------------------

    def record_scan(self, deals: list[dict[str, Any]] | None, region: str) -> int:
        """Record one scan: append a point per deal, decide each deal's all-time-low flag, save once.

        Returns the number of points added. Never raises: a listing must not fail because the
        history could not be written.
        """
        region_key = (region or "us").lower()
        added = 0
        try:
            for deal in deals or ():
                if not isinstance(deal, dict):
                    continue
                title = str(deal.get("title") or "").strip()
                store = str(deal.get("store") or "").strip().lower()
                if not title or not store:
                    continue

                points = self._points(region_key, store, title)
                price = self._deal_price(deal)
                is_free = self._deal_is_free(deal)
                discount = self._deal_discount(deal)
                currency = self._deal_currency(deal)

                # Decided before the point is appended: the current price must not be part of
                # the baseline it is compared against. Only the positive case is stored, so a
                # deal row stays lean.
                baseline = self._cheapest(points)
                if not is_free and price is not None and baseline is not None and price < baseline:
                    deal["is_all_time_low"] = True
                else:
                    deal.pop("is_all_time_low", None)

                if self._append_point(points, price, discount, currency, is_free):
                    added += 1

            if added:
                self.prune()
                self.save_price_history()
                log_event(logger, "price_history_recorded", region=region_key, points=added, games=self.game_count())
            return added
        except Exception as exc:  # never break a listing over history bookkeeping
            log_event(logger, "price_history_record_failed", level=40, region=region_key, error=type(exc).__name__)
            return added

    def _points(self, region: str, store: str, title: str) -> list[dict[str, Any]]:
        """Return (creating if needed) the point list for one game."""
        if not isinstance(self.price_history, dict):
            self.price_history = {}
        by_store = self.price_history.setdefault(region, {})
        by_title = by_store.setdefault(store, {})
        return by_title.setdefault(title, [])

    def _append_point(
        self, points: list[dict[str, Any]], price: float | None, discount: int, currency: str, is_free: bool
    ) -> bool:
        """Append a point, or refresh the timestamp of an unchanged one. True when a point was added."""
        now = datetime.datetime.now()
        point = {
            "price": price,
            "date": now.isoformat(timespec="seconds"),
            "discount": discount,
            "currency": currency,
            "is_free": is_free,
        }
        if points:
            last = points[-1]
            same_day = str(last.get("date", ""))[:10] == now.date().isoformat()
            if same_day and last.get("price") == price and last.get("discount") == discount:
                # A cached or repeated scan the same day: keep one point per game per day.
                last["date"] = point["date"]
                return False

        points.append(point)
        if len(points) > MAX_POINTS_PER_GAME:
            del points[: len(points) - MAX_POINTS_PER_GAME]
        return True

    # -- queries -------------------------------------------------------------

    def get_price_history(self, game_title: str, store: str, region: str) -> list[dict[str, Any]]:
        """Points recorded for one game, oldest first (empty when the game is unknown)."""
        try:
            return self.price_history.get(region.lower(), {}).get(store.lower(), {}).get(game_title, [])
        except AttributeError:
            return []

    def is_all_time_low(self, game_title: str, store: str, region: str, current_price: float) -> bool:
        """True when ``current_price`` is strictly below the cheapest earlier non-free point."""
        points = self.get_price_history(game_title, store, region)
        baseline = self._cheapest(points)
        if baseline is None or current_price is None:
            return False
        return current_price < baseline

    @staticmethod
    def _cheapest(points: list[dict[str, Any]]) -> float | None:
        """Cheapest non-free price in ``points``, or ``None`` when there is nothing to compare."""
        prices: list[float] = []
        for point in points:
            if not isinstance(point, dict) or point.get("is_free"):
                continue
            price = point.get("price")
            if isinstance(price, (int, float)):
                prices.append(float(price))
        return min(prices) if prices else None

    def game_count(self) -> int:
        """How many games are tracked across every region and store."""
        total = 0
        for by_store in self.price_history.values():
            if not isinstance(by_store, dict):
                continue
            for by_title in by_store.values():
                if isinstance(by_title, dict):
                    total += len(by_title)
        return total

    # -- housekeeping --------------------------------------------------------

    def prune(self, now: datetime.datetime | None = None) -> int:
        """Forget games unseen for ``PRUNE_AFTER_DAYS`` and the least recently seen beyond the cap."""
        now = now or datetime.datetime.now()
        cutoff = (now - datetime.timedelta(days=PRUNE_AFTER_DAYS)).isoformat()
        entries: list[tuple[str, str, str, str]] = []  # (last seen, region, store, title)

        for region, by_store in list(self.price_history.items()):
            if not isinstance(by_store, dict):
                del self.price_history[region]
                continue
            for store, by_title in list(by_store.items()):
                if not isinstance(by_title, dict):
                    del by_store[store]
                    continue
                for title, points in list(by_title.items()):
                    last_seen = str(points[-1].get("date", "")) if points else ""
                    if last_seen < cutoff:
                        del by_title[title]
                        continue
                    entries.append((last_seen, region, store, title))
                if not by_title:
                    del by_store[store]
            if not by_store:
                del self.price_history[region]

        removed = 0
        if len(entries) > MAX_TRACKED_GAMES:
            entries.sort()
            for _, region, store, title in entries[: len(entries) - MAX_TRACKED_GAMES]:
                del self.price_history[region][store][title]
                removed += 1
        return removed

    # -- parsing -------------------------------------------------------------

    def _deal_price(self, deal: dict[str, Any]) -> float | None:
        """Numeric price of a deal: a numeric field when the store provides one, else the text."""
        for key in ("price_value", "price_numeric", "final_price"):
            value = deal.get(key)
            if isinstance(value, (int, float)):
                return float(value)
        return self._extract_price_value(str(deal.get("price", "")))

    def _deal_is_free(self, deal: dict[str, Any]) -> bool:
        """Whether the deal is free: the store's flag when present, else the price text."""
        flag = deal.get("is_free")
        if isinstance(flag, bool):
            return flag
        return self._is_free(str(deal.get("price", "")))

    def _deal_discount(self, deal: dict[str, Any]) -> int:
        """Discount percentage: the store's number when present, else parsed from the price text."""
        value = deal.get("discount_percent")
        if isinstance(value, (int, float)):
            return int(value)
        return self._extract_discount_percentage(str(deal.get("price", "")))

    def _deal_currency(self, deal: dict[str, Any]) -> str:
        """Currency code of a deal: an explicit field, else inferred from the price symbol."""
        currency = deal.get("currency")
        if isinstance(currency, str) and currency:
            return currency.upper()
        text = str(deal.get("price", ""))
        for symbol, code in _CURRENCY_SYMBOLS.items():
            if symbol in text:
                return code
        return "USD"

    def _extract_price_value(self, price_text: str) -> float | None:
        """Parse a price string into a number, or ``None`` when there is no price in it.

        Handles both conventions in the stores' payloads: ``$1,234.56`` (comma groups, dot
        decimal) and ``Rp164.500`` (dot groups, no decimals).
        """
        if not price_text:
            return None
        if self._is_free(price_text):
            return 0.0

        match = _NUMBER_RE.search(_DISCOUNT_PREFIX_RE.sub("", str(price_text)))
        if not match:
            return None

        number = match.group(0).rstrip(".,")
        if not number:
            return None

        try:
            return float(self._normalise_number(number))
        except ValueError:
            return None

    @staticmethod
    def _normalise_number(number: str) -> str:
        """Turn a digits-and-separators run into a plain float literal.

        ``1,234.56`` and ``1.234,56`` keep their decimal separator; ``299.000`` and ``1.234.567``
        are thousands groups (the stores print IDR that way, with no decimals).
        """
        if "." in number and "," in number:
            if number.rfind(".") > number.rfind(","):
                return number.replace(",", "")
            return number.replace(".", "").replace(",", ".")
        separator = "." if "." in number else ("," if "," in number else "")
        if not separator:
            return number
        parts = number.split(separator)
        if len(parts) > 2:  # 1.234.567
            return number.replace(separator, "")
        whole, fraction = parts
        if len(fraction) == 3 and len(whole) <= 3:  # 299.000 -> grouping, not a decimal
            return whole + fraction
        return f"{whole}.{fraction}"

    def _extract_discount_percentage(self, price_text: str) -> int:
        """Discount percentage embedded in a price string (``Diskon 50% - $9.99`` -> 50)."""
        match = re.search(r"(\d{1,3})\s*%", str(price_text or ""))
        return int(match.group(1)) if match else 0

    def _is_free(self, price_text: str) -> bool:
        """Whether a price string says the game is free."""
        if not price_text:
            return False
        lowered = str(price_text).lower()
        return any(token in lowered for token in ("free", "gratis", "100% off")) or str(price_text).strip() == "0"


# Global instance
price_history_manager = PriceHistoryManager()


async def record_scan(deals: list[dict[str, Any]] | None, region: str) -> int:
    """Record a whole scan in the price history and flag each deal's all-time low."""
    return price_history_manager.record_scan(deals, region)


async def get_price_history(game_title: str, store: str, region: str) -> list[dict[str, Any]]:
    """Price points recorded for one game, oldest first."""
    return price_history_manager.get_price_history(game_title, store, region)
