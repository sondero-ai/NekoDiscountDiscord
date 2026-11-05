"""Unit tests for the persistent notification dedupe state.

The point of the file is that a restart must not re-announce what was already sent, so most
tests build a second state/service instance over the same path.
"""

import importlib
import json
import time
from pathlib import Path

import pytest

from tests.support import FakeBot, FakeChannel

state_module = importlib.import_module("src.services.notification_state")
service_module = importlib.import_module("src.services.notification_service")


@pytest.fixture
def state_path(tmp_path):
    return Path(tmp_path) / "notification_state.json"


class TestPersistence:
    def test_free_games_survive_a_new_instance(self, state_path):
        first = state_module.NotificationState(state_path)
        first.remember_free_games("id", {"Sorry We're Closed", "Rust"})

        second = state_module.NotificationState(state_path)

        assert second.known_free_games("id") == {"Sorry We're Closed", "Rust"}
        assert second.known_free_games("us") == set()

    def test_state_is_written_atomically(self, state_path):
        state = state_module.NotificationState(state_path)
        state.remember_free_games("us", {"A"})

        payload = json.loads(state_path.read_text(encoding="utf-8"))
        assert payload["free_games"] == {"us": ["A"]}
        assert payload["version"] == 1
        assert list(state_path.parent.glob("*.tmp")) == []

    def test_wishlist_window_survives_a_new_instance(self, state_path):
        first = state_module.NotificationState(state_path)
        first.mark_wishlist_notified("1", "Hades", when=time.time() - 60)

        second = state_module.NotificationState(state_path)

        assert second.is_wishlist_notified_recently("1", "Hades") is True
        assert second.is_wishlist_notified_recently("1", "Other") is False

    def test_all_time_low_markers_survive(self, state_path):
        first = state_module.NotificationState(state_path)
        first.mark_all_time_low_notified("Hades-Steam")

        second = state_module.NotificationState(state_path)

        assert second.is_all_time_low_notified("Hades-Steam") is True
        assert second.is_all_time_low_notified("Rust-Steam") is False


class TestRobustness:
    def test_missing_file_starts_empty(self, state_path):
        state = state_module.NotificationState(state_path)

        assert state.as_dict() == {"free_games": {}, "wishlist": {}, "all_time_low": []}

    def test_corrupt_file_is_ignored(self, state_path):
        state_path.write_text("{not json", encoding="utf-8")

        state = state_module.NotificationState(state_path)

        assert state.as_dict() == {"free_games": {}, "wishlist": {}, "all_time_low": []}

    def test_unexpected_shapes_fall_back_to_empty(self, state_path):
        state_path.write_text(
            json.dumps({"free_games": ["not", "a", "map"], "wishlist": 3, "all_time_low": {"a": 1}}),
            encoding="utf-8",
        )

        state = state_module.NotificationState(state_path)

        assert state.as_dict() == {"free_games": {}, "wishlist": {}, "all_time_low": []}

    def test_unwritable_path_does_not_raise(self, tmp_path):
        state = state_module.NotificationState(Path(tmp_path) / "missing-dir" / "state.json")

        state.remember_free_games("us", {"A"})  # creates the directory, must not raise

        assert state.known_free_games("us") == {"A"}


class TestCaps:
    def test_free_games_are_capped_per_region(self, state_path):
        state = state_module.NotificationState(state_path)
        state.remember_free_games("us", {f"game-{index}" for index in range(150)})

        assert len(state.known_free_games("us")) == state_module.MAX_FREE_GAMES_PER_REGION

    def test_all_time_low_entries_are_capped(self, state_path):
        state = state_module.NotificationState(state_path)
        for index in range(state_module.MAX_ALL_TIME_LOW_ENTRIES + 50):
            state.mark_all_time_low_notified(f"game-{index}")

        assert len(state.all_time_low) == state_module.MAX_ALL_TIME_LOW_ENTRIES
        assert state.is_all_time_low_notified(f"game-{state_module.MAX_ALL_TIME_LOW_ENTRIES + 49}") is True

    def test_prune_drops_only_stale_wishlist_entries(self, state_path):
        state = state_module.NotificationState(state_path)
        now = time.time()
        state.mark_wishlist_notified("1", "Fresh", when=now)
        state.mark_wishlist_notified("1", "Stale", when=now - 40 * 24 * 60 * 60)

        removed = state.prune(now=now)

        assert removed == 1
        assert state.wishlist_notified_at("1", "Fresh") > 0
        assert state.wishlist_notified_at("1", "Stale") == 0


class TestServiceRestart:
    """The regression this state exists for: a restart used to re-announce everything."""

    async def test_second_service_instance_does_not_reannounce(self, state_path, monkeypatch):
        free_games = [{"title": "Sorry We're Closed"}]
        sent = []

        async def fake_fetch(region):
            return list(free_games)

        async def fake_send(user_id, games):
            sent.append((user_id, [game["title"] for game in games]))

        monkeypatch.setattr(service_module, "fetch_free_games", fake_fetch)

        def build():
            service = service_module.NotificationService(FakeBot(channels=[FakeChannel(channel_id=1000)]))
            service.state = state_module.NotificationState(state_path)
            service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
            monkeypatch.setattr(service, "send_free_games_notification", fake_send)
            return service

        first = build()
        await first.check_free_games()
        assert sent == [("1", ["Sorry We're Closed"])]

        second = build()  # a fresh process, same state file
        await second.check_free_games()

        assert sent == [("1", ["Sorry We're Closed"])]  # no second ping

    async def test_a_genuinely_new_gift_after_a_restart_is_announced(self, state_path, monkeypatch):
        sent = []

        async def fake_send(user_id, games):
            sent.append([game["title"] for game in games])

        monkeypatch.setattr(service_module, "fetch_free_games", lambda region: _free(["Old Game"]))

        service = service_module.NotificationService(FakeBot())
        service.state = state_module.NotificationState(state_path)
        service.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        monkeypatch.setattr(service, "send_free_games_notification", fake_send)
        await service.check_free_games()

        monkeypatch.setattr(service_module, "fetch_free_games", lambda region: _free(["Old Game", "New Game"]))
        restarted = service_module.NotificationService(FakeBot())
        restarted.state = state_module.NotificationState(state_path)
        restarted.subscribed_users = {"1": {"channel_id": 1000, "region": "us", "types": ["free"]}}
        monkeypatch.setattr(restarted, "send_free_games_notification", fake_send)
        await restarted.check_free_games()

        assert sent == [["Old Game"], ["New Game"]]

    async def test_regions_do_not_overwrite_each_other(self, state_path, monkeypatch):
        async def fake_fetch(region):
            return [{"title": f"{region}-game"}]

        monkeypatch.setattr(service_module, "fetch_free_games", fake_fetch)

        service = service_module.NotificationService(FakeBot())
        service.state = state_module.NotificationState(state_path)
        service.subscribed_users = {
            "1": {"channel_id": 1000, "region": "us", "types": []},
            "2": {"channel_id": 1000, "region": "id", "types": []},
        }

        await service.check_free_games()

        assert service.state.known_free_games("us") == {"us-game"}
        assert service.state.known_free_games("id") == {"id-game"}


async def _free(titles):
    return [{"title": title} for title in titles]
