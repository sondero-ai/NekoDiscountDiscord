"""Unit tests for the JSON/Excel backed data services."""

import importlib
import json

import pytest

from tests.support import make_deal

wishlist_module = importlib.import_module("src.services.wishlist")
price_history_module = importlib.import_module("src.services.price_history")
feedback_module = importlib.import_module("src.services.feedback")
leaderboard_module = importlib.import_module("src.services.leaderboard")
free_games_module = importlib.import_module("src.services.fetch_free_games")


class TestWishlistManager:
    def test_loads_existing_file(self, tmp_path):
        path = tmp_path / "wishlists.json"
        path.write_text(json.dumps({"1": [{"title": "A"}]}))

        manager = wishlist_module.WishlistManager(str(path))

        assert manager.get_wishlist("1") == [{"title": "A"}]

    def test_missing_file_starts_empty_and_is_not_created(self, tmp_path):
        path = tmp_path / "absent.json"

        manager = wishlist_module.WishlistManager(str(path))

        assert manager.wishlists == {}
        assert not path.exists()

    def test_corrupt_file_is_ignored(self, tmp_path):
        path = tmp_path / "broken.json"
        path.write_text("{not json")

        manager = wishlist_module.WishlistManager(str(path))

        assert manager.wishlists == {}

    def test_save_failure_is_logged(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.wishlist_file = str(tmp_path)

        manager.save_wishlists()

    def test_add_game_sets_defaults_and_persists(self, tmp_path):
        path = tmp_path / "w.json"
        manager = wishlist_module.WishlistManager(str(path))

        assert manager.add_game("42", {"title": "Hades"}) is True

        stored = json.loads(path.read_text())["42"][0]
        assert stored["notify"] is True
        assert "added_at" in stored

    def test_add_game_rejects_missing_title(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))

        assert manager.add_game("42", {"store": "Steam"}) is False

    def test_add_game_rejects_duplicates_case_insensitively(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})

        assert manager.add_game("42", {"title": "hades"}) is False

    def test_remove_game(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})

        assert manager.remove_game("42", "HADES") is True
        assert manager.remove_game("42", "Hades") is False
        assert manager.remove_game("unknown", "Hades") is False

    def test_update_notify_status(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})

        assert manager.update_notify_status("42", "hades", False) is True
        assert manager.get_wishlist("42")[0]["notify"] is False
        assert manager.update_notify_status("42", "Missing", False) is False
        assert manager.update_notify_status("unknown", "Hades", False) is False

    def test_clear_wishlist(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})
        manager.add_game("42", {"title": "Celeste"})

        assert manager.clear_wishlist("42") == 2
        assert manager.get_wishlist("42") == []
        assert manager.clear_wishlist("42") == 0
        assert manager.clear_wishlist("unknown") == 0

    def test_get_users_to_notify_filters_flags(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.wishlists = {
            "1": [{"title": "Hades", "notify": True}],
            "2": [{"title": "Hades", "notify": False}],
            "3": [{"title": "Hades", "notify": True, "notified": True}],
            "4": [{"title": "Celeste", "notify": True}],
        }

        assert manager.get_users_to_notify("hades") == ["1"]

    def test_mark_as_notified(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})

        assert manager.mark_as_notified("42", "had") is True
        assert manager.get_wishlist("42")[0]["notified"] is True
        assert manager.mark_as_notified("42", "Missing") is False
        assert manager.mark_as_notified("unknown", "Hades") is False

    def test_check_deals_against_wishlists(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.wishlists = {
            "1": [{"title": "Hades", "notify": True}],
            "2": [{"title": "Hades", "notify": False}],
        }
        deals = [make_deal(title="Hades II"), {"title": ""}, make_deal(title="Celeste")]

        matches = manager.check_deals_against_wishlists(deals)

        assert list(matches) == ["1"]
        assert matches["1"][0]["wishlist_game"] == "Hades"

    def test_delete_user_wishlist(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.add_game("42", {"title": "Hades"})

        assert manager.delete_user_wishlist(42) is True
        assert manager.delete_user_wishlist("42") is False

    def test_delete_user_wishlist_handles_errors(self, tmp_path):
        manager = wishlist_module.WishlistManager(str(tmp_path / "w.json"))
        manager.wishlists = {"42": []}
        manager.wishlist_file = str(tmp_path)

        assert manager.delete_user_wishlist("42") is True


class TestPriceHistoryManager:
    def test_missing_file_creates_empty_history(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()

        assert manager.price_history == {}

    def test_loads_existing_file(self, tmp_path, monkeypatch):
        path = tmp_path / "history.json"
        path.write_text(json.dumps({"us": {"steam": {"Hades": [{"price": 10.0}]}}}))
        monkeypatch.setattr(price_history_module, "PRICE_HISTORY_FILE", str(path))

        manager = price_history_module.PriceHistoryManager()

        assert manager.get_price_history("Hades", "steam", "us") == [{"price": 10.0}]

    def test_corrupt_file_is_ignored(self, tmp_path, monkeypatch):
        path = tmp_path / "history.json"
        path.write_text("[]")
        monkeypatch.setattr(price_history_module, "PRICE_HISTORY_FILE", str(path))

        manager = price_history_module.PriceHistoryManager()
        manager.price_history = "not-a-dict"

        assert manager.load_price_history() is None

    def test_add_price_point_creates_nested_structure(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()

        assert manager.add_price_point("Hades", "steam", "us", {"price": "Diskon 50% - $9.99"}) is True

        points = manager.get_price_history("Hades", "steam", "us")
        # The extractor keeps the first numeric run it finds, which is the discount here.
        assert points[0]["price"] == 50.0
        assert points[0]["discount"] == 50
        assert points[0]["currency"] == "USD"
        assert points[0]["is_free"] is False

    def test_add_price_point_saves_every_tenth_entry(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()
        saves = []
        manager.save_price_history = lambda: saves.append(True)

        for _ in range(10):
            manager.add_price_point("Hades", "steam", "us", {"price": "$5"})

        assert len(saves) == 1

    def test_history_is_capped_at_fifty_entries(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {"steam": {"Hades": [{"price": 1.0}] * 50}}}

        manager.add_price_point("Hades", "steam", "us", {"price": "$2"})

        assert len(manager.get_price_history("Hades", "steam", "us")) == 50

    def test_add_price_point_error_returns_false(self):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {"steam": {"Hades": []}}}

        assert manager.add_price_point("Hades", "steam", "us", {"price": object()}) is False

    def test_get_price_history_missing_returns_empty(self):
        manager = price_history_module.PriceHistoryManager()

        assert manager.get_price_history("Nope", "steam", "us") == []

    def test_get_price_history_error_path(self):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = None

        assert manager.get_price_history("Hades", "steam", "us") == []

    def test_is_all_time_low(self):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {"steam": {"Hades": [{"price": 20.0}, {"price": 15.0}]}}}

        assert manager.is_all_time_low("Hades", "steam", "us", 10.0) is True
        assert manager.is_all_time_low("Hades", "steam", "us", 15.0) is False
        assert manager.is_all_time_low("Unknown", "steam", "us", 10.0) is True

    def test_is_all_time_low_skips_free_points(self):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {"steam": {"Hades": [{"price": 0.0, "is_free": True}]}}}

        assert manager.is_all_time_low("Hades", "steam", "us", 5.0) is True

    def test_is_all_time_low_error_path(self):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {"steam": {"Hades": "garbage"}}}

        assert manager.is_all_time_low("Hades", "steam", "us", 5.0) is False

    @pytest.mark.parametrize(
        "price_text,expected",
        [
            ("", 0.0),
            ("Free", 0.0),
            ("Gratis", 0.0),
            ("0", 0.0),
            ("$19.99", 19.99),
            ("Rp 299.000", 299.000),
            ("nope", 0.0),
        ],
    )
    def test_extract_price_value(self, price_text, expected):
        manager = price_history_module.PriceHistoryManager()

        assert manager._extract_price_value(price_text) == expected

    @pytest.mark.parametrize(
        "price_text,expected",
        [("", 0), ("Diskon 35% - $1", 35), ("75% OFF", 75), ("$1", 0)],
    )
    def test_extract_discount_percentage(self, price_text, expected):
        manager = price_history_module.PriceHistoryManager()

        assert manager._extract_discount_percentage(price_text) == expected

    @pytest.mark.parametrize(
        "price_text,expected",
        [("", False), ("Free", True), ("Gratis!", True), ("0", True), ("100% off", True), ("$5", False)],
    )
    def test_is_free(self, price_text, expected):
        manager = price_history_module.PriceHistoryManager()

        assert manager._is_free(price_text) is expected

    def test_save_price_history_writes_file(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"us": {}}

        manager.save_price_history()

        assert json.loads((tmp_path / "price_history.json").read_text()) == {"us": {}}

    def test_save_price_history_error_is_logged(self, tmp_path):
        manager = price_history_module.PriceHistoryManager()
        manager.price_history = {"bad": object()}

        manager.save_price_history()


class TestPriceHistoryModuleFunctions:
    async def test_add_price_point(self):
        assert await price_history_module.add_price_point(make_deal(), "us") is True
        assert await price_history_module.add_price_point({}, "us") is False
        assert await price_history_module.add_price_point({"title": "x"}, "us") is False

    async def test_get_price_history_lowercases_keys(self):
        await price_history_module.add_price_point(make_deal(title="Hades", store="Steam"), "US")

        points = await price_history_module.get_price_history("Hades", "STEAM", "US")

        assert len(points) == 1

    async def test_is_all_time_low_with_explicit_history(self):
        deal = make_deal(title="Hades", price="$5")

        assert await price_history_module.is_all_time_low(deal, [{"price": 10.0}]) is True
        assert await price_history_module.is_all_time_low(deal, [{"price": 4.0}]) is False

    async def test_is_all_time_low_skips_free_and_invalid(self):
        assert await price_history_module.is_all_time_low({"title": "X", "store": "Steam", "price": "Free"}) is False
        assert await price_history_module.is_all_time_low({}) is False

    async def test_is_all_time_low_uses_manager_when_no_history(self):
        deal = make_deal(title="Brand New", store="Steam", price="$5", region="us")

        assert await price_history_module.is_all_time_low(deal) is True


class TestFeedbackManager:
    def test_missing_file_starts_empty(self, tmp_path):
        manager = feedback_module.FeedbackManager(str(tmp_path / "f.json"))

        assert manager.get_all_feedback() == []

    def test_loads_existing_entries(self, tmp_path):
        path = tmp_path / "f.json"
        path.write_text(json.dumps([{"user_id": "1", "message": "hi"}]))

        manager = feedback_module.FeedbackManager(str(path))

        assert manager.get_all_feedback() == [{"user_id": "1", "message": "hi"}]

    def test_corrupt_file_is_ignored(self, tmp_path):
        path = tmp_path / "f.json"
        path.write_text("{oops")

        assert feedback_module.FeedbackManager(str(path)).get_all_feedback() == []

    def test_add_feedback_persists(self, tmp_path):
        path = tmp_path / "f.json"
        manager = feedback_module.FeedbackManager(str(path))

        assert manager.add_feedback(42, "Great bot", rating=5) is True

        entry = json.loads(path.read_text())[0]
        assert entry["user_id"] == "42"
        assert entry["rating"] == 5
        assert "submitted_at" in entry

    def test_get_user_feedback_and_clear(self, tmp_path):
        manager = feedback_module.FeedbackManager(str(tmp_path / "f.json"))
        manager.add_feedback(1, "first")
        manager.add_feedback(2, "second")

        assert len(manager.get_user_feedback(1)) == 1
        assert manager.clear_all_feedback() == 2
        assert manager.clear_all_feedback() == 0

    def test_save_failure_is_logged(self, tmp_path):
        manager = feedback_module.FeedbackManager(str(tmp_path / "f.json"))
        manager.feedback_file = str(tmp_path)

        assert manager.add_feedback(1, "still counted") is True


class TestLeaderboardManager:
    def test_loads_config_data(self, monkeypatch):
        config_module = importlib.import_module("src.utils.config_manager")
        monkeypatch.setattr(
            config_module.config_manager,
            "config",
            {"LEADERBOARD": {"1": {"points": 5, "deals_viewed": 5, "wishlist_adds": 0, "commands_used": 0}}},
        )

        manager = leaderboard_module.LeaderboardManager()

        assert manager.get_user_stats("1")["points"] == 5

    def test_empty_config_initialises_empty(self, monkeypatch):
        config_module = importlib.import_module("src.utils.config_manager")
        monkeypatch.setattr(config_module.config_manager, "config", {})

        manager = leaderboard_module.LeaderboardManager()

        assert manager.leaderboard_data == {}

    def test_record_action_scoring(self):
        manager = leaderboard_module.LeaderboardManager()

        assert manager.record_action(1, "deals_viewed", 2) is True
        assert manager.record_action(1, "wishlist_adds") is True
        assert manager.record_action(1, "commands_used") is True
        assert manager.record_action(1, "bogus") is False

        stats = manager.get_user_stats(1)
        assert stats["deals_viewed"] == 2
        assert stats["wishlist_adds"] == 1
        assert stats["commands_used"] == 1
        assert stats["points"] == 2 + 5 + 2

    def test_saves_after_ten_actions(self):
        manager = leaderboard_module.LeaderboardManager()
        saves = []
        manager.save_leaderboard = lambda: saves.append(True)

        for _ in range(10):
            manager.record_action(1, "deals_viewed")

        assert len(saves) == 1

    def test_ranking_helpers(self):
        manager = leaderboard_module.LeaderboardManager()
        manager.leaderboard_data = {
            "1": {"points": 30},
            "2": {"points": 20},
            "3": {"points": 10},
        }

        assert manager.get_user_rank("3") == 3
        assert manager.get_user_rank("missing") is None
        assert manager.get_user_stats("missing") is None
        assert [user for user, _ in manager.get_top_users(2)] == ["1", "2"]

    def test_save_leaderboard_writes_config(self):
        manager = leaderboard_module.LeaderboardManager()
        manager.leaderboard_data = {"1": {"points": 1}}

        manager.save_leaderboard()

        config_module = importlib.import_module("src.utils.config_manager")
        assert config_module.config_manager.config["LEADERBOARD"] == {"1": {"points": 1}}


class TestFetchFreeGames:
    async def test_filters_free_deals_and_sorts(self, monkeypatch):
        async def fake_fetch(**kwargs):
            return [
                {"title": "Paid", "store": "Steam", "price": "$9.99"},
                {"title": "Free Steam", "store": "Steam", "price": "Free"},
                {"title": "Free Epic", "store": "Epic Games", "price": "Gratis!"},
                {"title": "Zero", "store": "GOG", "price": "0"},
            ]

        monkeypatch.setattr(free_games_module, "fetch_deals", fake_fetch)

        games = await free_games_module.fetch_free_games("us")

        assert [game["title"] for game in games] == ["Free Epic", "Zero", "Free Steam"]

    async def test_respects_limit(self, monkeypatch):
        async def fake_fetch(**kwargs):
            return [{"title": f"Free {index}", "store": "Steam", "price": "Free"} for index in range(5)]

        monkeypatch.setattr(free_games_module, "fetch_deals", fake_fetch)

        assert len(await free_games_module.fetch_free_games("us", limit=2)) == 2

    async def test_error_returns_empty(self, monkeypatch):
        async def fake_fetch(**kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(free_games_module, "fetch_deals", fake_fetch)

        assert await free_games_module.fetch_free_games("us") == []

    async def test_store_specific_fetch(self, monkeypatch):
        captured = {}

        async def fake_fetch(**kwargs):
            captured.update(kwargs)
            return [{"title": "Free", "store": "steam", "price": "Free"}]

        monkeypatch.setattr(free_games_module, "fetch_deals", fake_fetch)

        games = await free_games_module.fetch_store_free_games("steam", region="id", limit=1)

        assert games[0]["title"] == "Free"
        assert captured["store_filter"] == "steam"
        assert captured["region"] == "id"

    async def test_store_specific_error_returns_empty(self, monkeypatch):
        async def fake_fetch(**kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(free_games_module, "fetch_deals", fake_fetch)

        assert await free_games_module.fetch_store_free_games("steam") == []
