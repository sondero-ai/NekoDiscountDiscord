"""Persistent dedupe state for user notifications.

The service used to keep "what have I already announced" in memory only, so every process start
treated the currently free games as new and pinged the subscriber again — measured on
2026-11-05: six identical ``New Free Games Available!`` messages in one morning, one per
restart. The state lives in one JSON file (``data/notification_state.json``) that is written
atomically and loaded at construction, so a restart is no longer a fresh memory.

Everything here is advisory: a missing, empty or corrupt file resets the state instead of
raising, because a lost dedupe record must never stop a notification from being sent.
"""

from __future__ import annotations

import datetime
import json
import os
import time
from pathlib import Path
from typing import Any

from src.config.paths import data_file, ensure_data_dir
from src.utils.logger import log_event, logger

#: State file name inside the data directory.
STATE_FILE_NAME = "notification_state.json"

#: Titles kept per region when remembering what is currently free.
MAX_FREE_GAMES_PER_REGION = 100

#: All-time-low markers kept before the oldest are dropped.
MAX_ALL_TIME_LOW_ENTRIES = 500

#: A wishlist entry is forgotten this long after the last notification (the send window is 7
#: days; the extra margin keeps the record around long enough to stay meaningful).
WISHLIST_RETENTION_DAYS = 30


class NotificationState:
    """Dedupe state for free-game, wishlist and all-time-low notifications."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else data_file(STATE_FILE_NAME)
        self.free_games: dict[str, list[str]] = {}
        self.wishlist: dict[str, dict[str, float]] = {}
        self.all_time_low: list[str] = []
        self.load()

    # -- persistence ---------------------------------------------------------

    def load(self) -> None:
        """Read the state file; a missing or unreadable file starts empty."""
        try:
            with open(self.path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            return
        except (json.JSONDecodeError, OSError) as exc:
            log_event(logger, "notification_state_unreadable", level=30, path=str(self.path), detail=str(exc))
            return

        if not isinstance(raw, dict):
            log_event(logger, "notification_state_invalid", level=30, path=str(self.path))
            return

        free_games = raw.get("free_games")
        if isinstance(free_games, dict):
            self.free_games = {
                str(region): [str(title) for title in titles]
                for region, titles in free_games.items()
                if isinstance(titles, list)
            }

        wishlist = raw.get("wishlist")
        if isinstance(wishlist, dict):
            loaded: dict[str, dict[str, float]] = {}
            for user_id, entries in wishlist.items():
                if not isinstance(entries, dict):
                    continue
                loaded[str(user_id)] = {
                    str(title): float(when) for title, when in entries.items() if isinstance(when, (int, float))
                }
            self.wishlist = loaded

        all_time_low = raw.get("all_time_low")
        if isinstance(all_time_low, list):
            self.all_time_low = [str(entry) for entry in all_time_low]

    def save(self) -> None:
        """Write the state atomically: a reader sees either the old or the new file."""
        try:
            ensure_data_dir()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "free_games": self.free_games,
                "wishlist": self.wishlist,
                "all_time_low": self.all_time_low,
            }
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        except OSError as exc:
            log_event(logger, "notification_state_save_failed", level=40, path=str(self.path), detail=str(exc))

    def as_dict(self) -> dict[str, Any]:
        """The state as plain data (used by the tests and the deploy-time seeding script)."""
        return {"free_games": self.free_games, "wishlist": self.wishlist, "all_time_low": self.all_time_low}

    # -- free games ----------------------------------------------------------

    def known_free_games(self, region: str) -> set[str]:
        """Titles already announced as free for this region."""
        return set(self.free_games.get(region, []))

    def remember_free_games(self, region: str, titles: set[str] | list[str]) -> None:
        """Record the titles currently free in a region and persist the state."""
        self.free_games[region] = sorted(titles)[-MAX_FREE_GAMES_PER_REGION:]
        self.save()

    # -- wishlist ------------------------------------------------------------

    def wishlist_notified_at(self, user_id: str, title: str) -> float:
        """Timestamp of the last wishlist notification for a game, or ``0`` when never sent."""
        return float(self.wishlist.get(user_id, {}).get(title, 0.0))

    def is_wishlist_notified_recently(
        self, user_id: str, title: str, window_days: float = 7, now: float | None = None
    ) -> bool:
        """True when this game was announced to this user inside the window."""
        last = self.wishlist_notified_at(user_id, title)
        if not last:
            return False
        moment = time.time() if now is None else now
        return (moment - last) < window_days * 24 * 60 * 60

    def mark_wishlist_notified(self, user_id: str, title: str, when: float | None = None) -> None:
        """Record a sent wishlist notification and persist the state."""
        self.wishlist.setdefault(user_id, {})[title] = time.time() if when is None else when
        self.save()

    # -- all-time low --------------------------------------------------------

    def is_all_time_low_notified(self, game_id: str) -> bool:
        """True when this game already produced an all-time-low notification."""
        return game_id in self.all_time_low

    def mark_all_time_low_notified(self, game_id: str) -> None:
        """Record an all-time-low notification and persist the state."""
        if game_id not in self.all_time_low:
            self.all_time_low.append(game_id)
        self.all_time_low = self.all_time_low[-MAX_ALL_TIME_LOW_ENTRIES:]
        self.save()

    # -- housekeeping --------------------------------------------------------

    def prune(self, now: float | None = None) -> int:
        """Drop wishlist entries older than the retention window; returns how many went."""
        moment = time.time() if now is None else now
        cutoff = moment - WISHLIST_RETENTION_DAYS * 24 * 60 * 60
        removed = 0
        for user_id in list(self.wishlist):
            entries = self.wishlist[user_id]
            for title in list(entries):
                if entries[title] < cutoff:
                    del entries[title]
                    removed += 1
            if not entries:
                del self.wishlist[user_id]
        if removed:
            self.save()
        return removed
