"""Unit tests for :class:`src.utils.config_manager.ConfigManager`."""

import importlib
import json

import pytest

config_module = importlib.import_module("src.utils.config_manager")


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DISCORD_TOKEN", "unit-test-token")
    monkeypatch.delenv("SCAN_LIMIT", raising=False)
    monkeypatch.delenv("MIN_DISCOUNT", raising=False)
    return config_module.ConfigManager()


class TestBootstrap:
    def test_missing_token_raises(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)

        with pytest.raises(ValueError):
            config_module.ConfigManager()

    def test_creates_default_files(self, tmp_path, manager):
        assert json.loads((tmp_path / "config.json").read_text())["MIN_DISCOUNT"] == manager.config["MIN_DISCOUNT"]
        assert json.loads((tmp_path / "user_settings.json").read_text()) == {}
        assert json.loads((tmp_path / "global_settings.json").read_text()) == {}

    def test_reads_existing_files(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "token")
        (tmp_path / "config.json").write_text(json.dumps({"MIN_DISCOUNT": 33}))
        (tmp_path / "user_settings.json").write_text(json.dumps({"1": {"region": "id"}}))
        (tmp_path / "global_settings.json").write_text(json.dumps({"language": "id"}))

        manager = config_module.ConfigManager()

        assert manager.config["MIN_DISCOUNT"] == 33
        assert manager.get_user_preference("1", "region") == "id"
        assert manager.get_global("language") == "id"

    def test_env_overrides_limits(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("DISCORD_TOKEN", "token")
        monkeypatch.setenv("SCAN_LIMIT", "7")
        monkeypatch.setenv("MIN_DISCOUNT", "42")

        manager = config_module.ConfigManager()

        assert manager.scan_limit == 7
        assert manager.min_discount == 42


class TestUserPreferences:
    def test_default_mapping_is_used(self, manager):
        assert manager.get_user_preference("1", "region") == config_module.DEFAULTS.REGION
        assert manager.get_user_preference("1", "items_per_page") == config_module.DEFAULTS.ITEMS_PER_PAGE

    def test_explicit_default_wins(self, manager):
        assert manager.get_user_preference("1", "region", "jp") == "jp"
        assert manager.get_user_preference("1", "unknown-key", "fallback") == "fallback"

    def test_set_and_get_preference(self, manager, tmp_path):
        assert manager.set_user_preference(1, "region", "id") is True
        assert manager.get_user_preference("1", "region") == "id"
        assert json.loads((tmp_path / "user_settings.json").read_text())["1"]["region"] == "id"

    def test_missing_user_returns_default(self, manager):
        manager.user_settings = {"1": {}}

        assert manager.get_user_preference("1", "region") == config_module.DEFAULTS.REGION
        assert manager.get_user_preference("2", "region") == config_module.DEFAULTS.REGION


class TestGlobalSettings:
    def test_default_mapping(self, manager):
        assert manager.get_global("cache_ttl") == config_module.DEFAULTS.CACHE_TTL_SECONDS
        assert manager.get_global("notification_check_interval") == (
            config_module.DEFAULTS.NOTIFICATION_CHECK_INTERVAL_HOURS
        )

    def test_explicit_default(self, manager):
        assert manager.get_global("missing", "x") == "x"

    def test_set_global_persists(self, manager, tmp_path):
        assert manager.set_global("language", "id") is True
        assert manager.get_global("language") == "id"
        assert json.loads((tmp_path / "global_settings.json").read_text())["language"] == "id"


class TestSaving:
    def test_update_config_writes_file(self, manager, tmp_path):
        manager.update_config("VERSION", "9.9")

        assert manager.config["VERSION"] == "9.9"
        assert json.loads((tmp_path / "config.json").read_text())["VERSION"] == "9.9"

    def test_save_methods_write_current_state(self, manager, tmp_path):
        manager.config = {"a": 1}
        manager.user_settings = {"u": {"b": 2}}
        manager.global_settings = {"c": 3}

        manager.save_config()
        manager.save_user_settings()
        manager.save_global_settings()

        assert json.loads((tmp_path / "config.json").read_text()) == {"a": 1}
        assert json.loads((tmp_path / "user_settings.json").read_text()) == {"u": {"b": 2}}
        assert json.loads((tmp_path / "global_settings.json").read_text()) == {"c": 3}
