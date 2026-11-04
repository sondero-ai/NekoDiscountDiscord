"""Preference validation and persistence."""

import importlib

import pytest

prefs_module = importlib.import_module("src.services.user_preferences")
config_module = importlib.import_module("src.utils.config_manager")
language_module = importlib.import_module("src.utils.language_manager")
cache_module = importlib.import_module("src.services.cache")


class FakeConfigManager:
    def __init__(self) -> None:
        self.config = {"MIN_DISCOUNT": 50, "SCAN_LIMIT": 20, "UI_THEME": "colorful"}
        self.min_discount = 50
        self.saved = 0
        self.preferences: dict[tuple[str, str], object] = {}

    def save_config(self) -> None:
        self.saved += 1

    def set_user_preference(self, user_id: str, key: str, value: object) -> None:
        self.preferences[(user_id, key)] = value


@pytest.fixture
def fake_config(monkeypatch, tmp_path):
    fake = FakeConfigManager()
    monkeypatch.setattr(prefs_module, "config_manager", fake)
    monkeypatch.setattr(cache_module, "deal_cache", cache_module.SqliteCacheBackend(db_file=tmp_path / "c.sqlite3"))
    monkeypatch.setattr(prefs_module, "deal_cache", cache_module.deal_cache)
    return fake


class TestLanguage:
    def test_known_language_is_persisted(self, monkeypatch):
        stored = {}
        monkeypatch.setattr(language_module.language_manager, "get_available_languages", lambda: ["en", "id"])

        def fake_set_user_language(user_id: str, lang: str) -> bool:
            stored["value"] = (user_id, lang)
            return True

        monkeypatch.setattr(language_module.language_manager, "set_user_language", fake_set_user_language)

        assert prefs_module.set_language("42", "id") is True
        assert stored["value"] == ("42", "id")

    def test_unknown_language_is_rejected(self, monkeypatch):
        monkeypatch.setattr(language_module.language_manager, "get_available_languages", lambda: ["en", "id"])

        assert prefs_module.set_language("42", "fr") is False


class TestRegion:
    async def test_valid_region_is_persisted(self, fake_config):
        assert await prefs_module.set_region("42", "ID") == "id"
        assert fake_config.preferences[("42", "region")] == "id"

    async def test_region_change_clears_the_cache(self, fake_config):
        await cache_module.deal_cache.aset("all_deals:us:min50", [{"title": "Hades"}])

        await prefs_module.set_region("42", "jp")

        assert cache_module.deal_cache.get("all_deals:us:min50") is None

    async def test_invalid_region_is_rejected(self, fake_config):
        assert await prefs_module.set_region("42", "mars") is None
        assert fake_config.preferences == {}


class TestBotWideSettings:
    def test_min_discount_is_persisted(self, fake_config):
        assert prefs_module.set_min_discount(75) is True
        assert fake_config.config["MIN_DISCOUNT"] == 75
        assert fake_config.min_discount == 75
        assert fake_config.saved == 1

    @pytest.mark.parametrize("value", [0, 101, -5])
    def test_min_discount_out_of_range_is_rejected(self, fake_config, value):
        assert prefs_module.set_min_discount(value) is False
        assert fake_config.config["MIN_DISCOUNT"] == 50
        assert fake_config.saved == 0

    def test_scan_limit_is_persisted(self, fake_config):
        assert prefs_module.set_scan_limit(80) is True
        assert fake_config.config["SCAN_LIMIT"] == 80

    @pytest.mark.parametrize("value", [0, 101])
    def test_scan_limit_out_of_range_is_rejected(self, fake_config, value):
        assert prefs_module.set_scan_limit(value) is False
        assert fake_config.saved == 0

    def test_theme_is_persisted(self, fake_config):
        assert prefs_module.set_theme("DARK") == "dark"
        assert fake_config.config["UI_THEME"] == "dark"

    def test_unknown_theme_is_rejected(self, fake_config):
        assert prefs_module.set_theme("neon") is None
        assert fake_config.config["UI_THEME"] == "colorful"


class TestConfigDisplay:
    def test_changes_are_described(self):
        module = importlib.import_module("src.utils.config_display")

        changes = module.describe_config_changes(
            {"MIN_DISCOUNT": 50, "OLD": 1},
            {"MIN_DISCOUNT": 75, "NEW": 2},
        )

        rendered = "\n".join(changes)
        assert "Added: `NEW`" in rendered
        assert "Removed: `OLD`" in rendered
        assert "Changed: `MIN_DISCOUNT` from `50` to `75`" in rendered

    def test_credentials_are_redacted(self):
        module = importlib.import_module("src.utils.config_display")

        changes = module.describe_config_changes({"DISCORD_TOKEN": "a"}, {"DISCORD_TOKEN": "b"})

        assert changes == ["🔄 Changed: `DISCORD_TOKEN` from `<redacted>` to `<redacted>`"]

    def test_identical_configs_produce_no_changes(self):
        module = importlib.import_module("src.utils.config_display")

        assert module.describe_config_changes({"A": 1}, {"A": 1}) == []
