"""Tests for the readiness probe and the gateway heartbeat."""

import json
from datetime import UTC, datetime, timedelta

import pytest

import src.healthcheck as healthcheck
from src.api.errors import StoreError, StoreSchemaChanged
from src.utils import heartbeat


def _write_heartbeat(age_seconds: float = 5) -> None:
    written_at = datetime.now(UTC) - timedelta(seconds=age_seconds)
    heartbeat.heartbeat_file().write_text(json.dumps({"pid": 1, "at": written_at.isoformat(), "user": "Neko#1"}))


class TestHeartbeat:
    def test_write_then_read_round_trip(self):
        payload = heartbeat.write_heartbeat(user="Neko#1", guilds=2)

        stored = heartbeat.read_heartbeat()
        assert stored["user"] == "Neko#1"
        assert stored["pid"] == payload["pid"]
        assert heartbeat.heartbeat_age_seconds(stored) < 5

    def test_missing_heartbeat_is_none(self):
        assert heartbeat.read_heartbeat() is None
        assert heartbeat.heartbeat_age_seconds() is None

    def test_unparsable_heartbeat_is_none(self):
        heartbeat.heartbeat_file().write_text("not json")

        assert heartbeat.read_heartbeat() is None

    def test_age_handles_naive_timestamps(self):
        heartbeat.heartbeat_file().write_text(json.dumps({"at": "2020-01-01T00:00:00"}))

        age = heartbeat.heartbeat_age_seconds()
        assert age is not None and age > 0


class TestChecks:
    def test_token_check_reads_the_environment(self, monkeypatch):
        monkeypatch.setenv("DISCORD_TOKEN", "test-token")

        assert healthcheck.check_token()["ok"] is True

    def test_token_check_fails_without_a_token(self, monkeypatch):
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)
        monkeypatch.setattr(healthcheck, "ENV_FILE", healthcheck.data_file("missing.env"))

        result = healthcheck.check_token()

        assert result["ok"] is False
        assert "no DISCORD_TOKEN" in result["detail"]

    def test_data_dir_check_probes_a_write(self, tmp_path, monkeypatch):
        monkeypatch.setenv("NEKO_DATA_DIR", str(tmp_path / "state"))

        result = healthcheck.check_data_dir()

        assert result["ok"] is True
        assert (tmp_path / "state").is_dir()
        assert not (tmp_path / "state" / ".healthcheck-probe").exists()

    def test_data_dir_check_reports_an_unwritable_directory(self, tmp_path, monkeypatch):
        blocker = tmp_path / "blocked"
        blocker.write_text("this is a file, not a directory")
        monkeypatch.setenv("NEKO_DATA_DIR", str(blocker))

        result = healthcheck.check_data_dir()

        assert result["ok"] is False
        assert "not writable" in result["detail"]

    def test_cache_check_passes_on_an_empty_cache(self):
        assert healthcheck.check_cache()["ok"] is True

    def test_cache_check_reports_a_corrupt_database(self, tmp_path, monkeypatch):
        import src.services.cache as cache_module

        broken = tmp_path / "deals_cache.sqlite3"
        broken.write_bytes(b"this is definitely not a sqlite database" * 50)
        monkeypatch.setattr(cache_module.deal_cache, "db_file", str(broken))

        result = healthcheck.check_cache()

        assert result["ok"] is False
        assert "unusable" in result["detail"]

    def test_cache_check_reports_stats(self):
        result = healthcheck.check_cache()

        assert result["ok"] is True
        assert "hits=" in result["detail"] and "misses=" in result["detail"]

    def test_heartbeat_check_fails_without_a_file(self):
        result = healthcheck.check_heartbeat()

        assert result["ok"] is False
        assert "no heartbeat file" in result["detail"]

    def test_heartbeat_check_passes_when_fresh(self):
        _write_heartbeat(age_seconds=5)

        assert healthcheck.check_heartbeat()["ok"] is True

    def test_heartbeat_check_flags_a_stale_session(self):
        _write_heartbeat(age_seconds=3600)

        result = healthcheck.check_heartbeat(max_age_seconds=900)

        assert result["ok"] is False
        assert "stale" in result["detail"]


class TestStoreProbes:
    async def test_store_probe_reports_a_store_error(self, monkeypatch):
        async def boom():
            raise StoreError(store="steam", detail="request rejected", status=403)

        result = await healthcheck._probe_store("steam", boom)

        assert result == {
            "name": "steam_store",
            "ok": False,
            "detail": "StoreError: request rejected (status=403)",
        }

    async def test_store_probe_reports_a_schema_change(self):
        async def boom():
            raise StoreSchemaChanged(store="gog", detail="no products list", payload={})

        result = await healthcheck._probe_store("gog", boom)

        assert result["ok"] is False
        assert "no products list" in result["detail"]

    async def test_store_probe_reports_success(self):
        async def fine():
            return [{"title": "A"}]

        result = await healthcheck._probe_store("epic", fine)

        assert result["ok"] is True
        assert "1 deal" in result["detail"]


class TestReportAndExitCode:
    async def test_offline_report_covers_the_local_checks(self):
        report = await healthcheck.run_checks(include_network=False)

        assert [check["name"] for check in report["checks"]] == [
            "token",
            "data_dir",
            "cache",
            "gateway_heartbeat",
        ]
        assert isinstance(report["ok"], bool)
        assert report["checked_at"]

    async def test_network_report_includes_every_store(self, monkeypatch):
        async def deals(self, **kwargs):
            return []

        monkeypatch.setattr("src.api.steam_client.SteamClient.fetch_deals", deals)
        monkeypatch.setattr("src.api.epic_client.EpicClient.fetch_deals", deals)
        monkeypatch.setattr("src.api.gog_client.GogClient.fetch_deals", deals)

        report = await healthcheck.run_checks(include_network=True)

        names = [check["name"] for check in report["checks"]]
        assert names[-3:] == ["steam_store", "epic_store", "gog_store"]

    def test_json_report_has_a_sentinel_and_is_one_line(self):
        line = healthcheck.format_json({"ok": True, "checks": []})

        assert line.startswith("HEALTHCHECK_JSON ")
        assert "\n" not in line

    def test_parse_json_report_ignores_startup_log_lines(self):
        stdout = (
            f'2026-01-01 00:00:00 [INFO] startup noise\n{healthcheck.JSON_SENTINEL} {{"ok": false, "checks": []}}\n'
        )

        assert healthcheck.parse_json_report(stdout) == {"ok": False, "checks": []}

    def test_parse_json_report_rejects_output_without_the_sentinel(self):
        with pytest.raises(ValueError):
            healthcheck.parse_json_report("just log lines")

    def test_human_output_is_greppable(self):
        report = {
            "ok": False,
            "checked_at": "2026-01-01T00:00:00+00:00",
            "checks": [{"name": "cache", "ok": False, "detail": "unreadable"}],
        }

        text = healthcheck.format_human(report)

        assert "healthcheck ok=False" in text
        assert "FAIL cache: unreadable" in text

    def test_main_exits_non_zero_when_a_check_fails(self, monkeypatch, capsys):
        async def fake_run_checks(**kwargs):
            return {"ok": False, "checked_at": "now", "checks": []}

        monkeypatch.setattr(healthcheck, "run_checks", fake_run_checks)

        assert healthcheck.main(["--no-network"]) == 1
        assert "ok=False" in capsys.readouterr().out

    def test_main_exits_zero_when_everything_passes(self, monkeypatch, capsys):
        async def fake_run_checks(**kwargs):
            return {"ok": True, "checked_at": "now", "checks": []}

        monkeypatch.setattr(healthcheck, "run_checks", fake_run_checks)

        assert healthcheck.main(["--json"]) == 0
        assert healthcheck.parse_json_report(capsys.readouterr().out)["ok"] is True
