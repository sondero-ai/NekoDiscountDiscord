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


def _stub_local_checks(monkeypatch) -> None:
    """Isolate a report test from the local checks, which depend on the test's environment."""
    for name in ("check_token", "check_data_dir", "check_cache", "check_heartbeat"):
        monkeypatch.setattr(healthcheck, name, lambda name=name: healthcheck._check(name, True, "stubbed"))


class TestStoreProbes:
    async def test_store_probe_reports_a_store_error(self, monkeypatch):
        async def boom():
            raise StoreError(store="steam", detail="request rejected", status=403)

        result = await healthcheck._probe_store("steam", boom)

        assert result == {
            "name": "steam_store",
            "ok": False,
            "detail": "StoreError: request rejected (status=403)",
            "transient": False,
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

    async def test_network_trouble_alone_is_flagged_in_the_report(self, monkeypatch):
        """The watchdog re-checks a pure network failure instead of paging on the first blip."""

        async def flaky_stores(region="us"):
            return [healthcheck._check("gog_store", False, "StoreError: no answer (status=None)", transient=True)]

        monkeypatch.setattr(healthcheck, "check_stores", flaky_stores)
        _stub_local_checks(monkeypatch)
        report = await healthcheck.run_checks()

        assert report["ok"] is False
        assert report["network_trouble_only"] is True

    async def test_a_broken_bot_is_not_just_network_trouble(self, monkeypatch):
        async def refuse(region="us"):
            return [healthcheck._check("steam_store", False, "StoreError: rejected (status=403)")]

        monkeypatch.setattr(healthcheck, "check_stores", refuse)
        _stub_local_checks(monkeypatch)
        report = await healthcheck.run_checks()

        assert report["ok"] is False
        assert report["network_trouble_only"] is False

    async def test_a_dropped_connection_is_retried(self):
        """A connection that dies before an answer is retried; the host's egress drops bursts."""
        calls = []

        async def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise StoreError(store="steam", detail="no usable answer after 3 attempts", status=None)
            return [{"title": "A"}]

        result = await healthcheck._probe_store("steam", flaky, retry_delay=0)

        assert len(calls) == 2
        assert result["ok"] is True
        assert "after a retry" in result["detail"]

    async def test_a_persistent_network_failure_is_marked_transient(self):
        """A store that never answers is a host-level problem, so the watchdog must know."""
        calls = []

        async def dead():
            calls.append(1)
            raise StoreError(store="gog", detail="no usable answer after 4 attempts", status=None)

        result = await healthcheck._probe_store("gog", dead, retry_delay=0, attempts=3)

        assert len(calls) == 3
        assert result["ok"] is False
        assert result["transient"] is True
        assert result["detail"] == "StoreError: no usable answer after 4 attempts (status=None) (retried 2x)"

    async def test_a_store_that_refuses_is_not_transient(self):
        calls = []

        async def refused():
            calls.append(1)
            raise StoreError(store="steam", detail="request rejected", status=403)

        result = await healthcheck._probe_store("steam", refused, retry_delay=0)

        assert len(calls) == 1
        assert result["transient"] is False

    async def test_a_schema_change_is_not_retried(self):
        calls = []

        async def changed():
            calls.append(1)
            raise StoreSchemaChanged(store="epic", detail="no catalog", payload={})

        result = await healthcheck._probe_store("epic", changed, retry_delay=0)

        assert len(calls) == 1
        assert result["ok"] is False
        assert result["transient"] is False
        assert result["detail"] == "StoreSchemaChanged: no catalog (status=200)"

    async def test_an_error_with_a_status_is_not_retried(self):
        calls = []

        async def refused():
            calls.append(1)
            raise StoreError(store="steam", detail="request rejected", status=403)

        result = await healthcheck._probe_store("steam", refused, retry_delay=0)

        assert len(calls) == 1
        assert result["ok"] is False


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
