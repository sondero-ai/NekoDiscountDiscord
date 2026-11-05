"""Unit tests for ``tools/free_giveaway_watch.py``: no network, no Discord."""

import datetime
import importlib
import json

import pytest

watch = importlib.import_module("tools.free_giveaway_watch")

VALID_WEBHOOK = "https://discord.com/api/webhooks/123456789/abcdefghijklmnopqrstuvwxyz"


def make_deal(app_id="4693960", title="Hunting Simulator 3", region="id"):
    return {
        "app_id": app_id,
        "title": title,
        "region": region,
        "store_link": f"https://store.steampowered.com/app/{app_id}/{title.replace(' ', '_')}/",
    }


def install_deals(monkeypatch, deals):
    """Replace the live fetch with a fixed result and record the regions asked for."""

    class Recorder:
        def __init__(self, rows):
            self.deals = list(rows)
            self.regions: tuple[str, ...] = ()

        async def __call__(self, regions):
            self.regions = regions
            return list(self.deals)

    recorder = Recorder(deals)
    monkeypatch.setattr(watch, "collect", recorder)
    return recorder


class TestLoadAndPruneState:
    def test_missing_file_is_empty(self, tmp_path):
        assert watch.load_state(tmp_path / "absent.json") == {"announced": {}}

    def test_corrupt_file_is_empty(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text("{not json")

        assert watch.load_state(path) == {"announced": {}}

    def test_wrong_shape_is_empty(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text(json.dumps({"announced": ["4693960"]}))

        assert watch.load_state(path) == {"announced": {}}

    def test_prune_drops_only_expired_entries(self):
        now = datetime.datetime(2026, 11, 5, tzinfo=datetime.UTC)
        state = {
            "announced": {
                "1": {"announced_at": "2026-11-04T10:00:00+00:00"},  # yesterday
                "2": {"announced_at": "2025-01-01T10:00:00+00:00"},  # expired
                "3": {"title": "no stamp"},  # unparsable: keep, never re-announce
            }
        }

        kept = watch.prune_state(state, now=now, retention_days=120)["announced"]

        assert sorted(kept) == ["1", "3"]

    def test_save_is_atomic_and_leaves_no_scratch_file(self, tmp_path):
        path = tmp_path / "nested" / "state.json"

        watch.save_state(path, {"announced": {"1": {"announced_at": "2026-11-05T00:00:00+00:00"}}})

        assert json.loads(path.read_text())["announced"]["1"]["announced_at"].startswith("2026-11-05")
        assert list(path.parent.iterdir()) == [path]


class TestSelectNew:
    def test_filters_already_announced_ids(self):
        state = {"announced": {"123": {"announced_at": "2026-11-01T00:00:00+00:00"}}}

        fresh = watch.select_new(state, [make_deal(app_id="123"), make_deal(app_id="456")])

        assert [deal["app_id"] for deal in fresh] == ["456"]

    def test_missing_app_id_is_not_announced(self):
        """A row without an app id cannot be deduped, so it must never be selected."""
        assert watch.select_new({"announced": {}}, [make_deal(app_id="")]) == []


class TestRender:
    def test_contains_title_region_and_link(self):
        text = watch.render(make_deal(app_id="4693960", title="Hunting Simulator 3", region="us"))

        assert "🎁 **Hunting Simulator 3**" in text
        assert "Region US" in text
        assert "store.steampowered.com/app/4693960" in text

    def test_falls_back_to_an_app_id_link(self):
        text = watch.render({"app_id": "42", "title": "Game", "region": "id"})

        assert "https://store.steampowered.com/app/42" in text


class TestCollect:
    async def test_dedupes_the_same_app_id_across_regions(self, monkeypatch):
        async def fake_fetch(region):
            return [make_deal(app_id="4693960", region=region)]

        monkeypatch.setattr(watch, "fetch_steam_free_specials", fake_fetch)

        deals = await watch.collect(("id", "us"))

        assert [(deal["app_id"], deal["region"]) for deal in deals] == [("4693960", "id")]

    async def test_skips_rows_without_an_app_id(self, monkeypatch):
        async def fake_fetch(region):
            return [{"title": "no app id"}]

        monkeypatch.setattr(watch, "fetch_steam_free_specials", fake_fetch)

        assert await watch.collect(("id",)) == []


class TestRun:
    def test_dry_run_posts_nothing_and_writes_no_state(self, tmp_path, monkeypatch, capsys):
        install_deals(monkeypatch, [make_deal()])
        state_path = tmp_path / "state.json"
        calls = []
        monkeypatch.setattr(watch, "post", lambda *args: calls.append(args))

        code = watch.run(["--state", str(state_path)])

        assert code == watch.EXIT_OK
        assert calls == []
        assert not state_path.exists()
        assert "Hunting Simulator 3" in capsys.readouterr().out

    def test_dry_run_json_reports_the_new_deal(self, tmp_path, monkeypatch, capsys):
        install_deals(monkeypatch, [make_deal()])

        code = watch.run(["--json", "--state", str(tmp_path / "state.json")])

        assert code == watch.EXIT_OK
        assert json.loads(capsys.readouterr().out)["new"][0]["app_id"] == "4693960"

    def test_live_posts_once_and_the_second_run_stays_silent(self, tmp_path, monkeypatch):
        install_deals(monkeypatch, [make_deal()])
        state_path = tmp_path / "state.json"
        sent = []
        monkeypatch.setattr(watch, "post", lambda url, text: sent.append((url, text)))

        first = watch.run(["--live", "--state", str(state_path), "--webhook", VALID_WEBHOOK])
        second = watch.run(["--live", "--state", str(state_path), "--webhook", VALID_WEBHOOK])

        assert (first, second) == (watch.EXIT_OK, watch.EXIT_OK)
        assert len(sent) == 1
        assert sent[0][0] == VALID_WEBHOOK
        assert list(json.loads(state_path.read_text())["announced"]) == ["4693960"]

    def test_live_posts_every_distinct_app_id(self, tmp_path, monkeypatch):
        install_deals(monkeypatch, [make_deal(app_id="1"), make_deal(app_id="2")])
        sent = []
        monkeypatch.setattr(watch, "post", lambda url, text: sent.append(text))

        watch.run(["--live", "--state", str(tmp_path / "state.json"), "--webhook", VALID_WEBHOOK])

        assert len(sent) == 2

    def test_live_without_a_valid_webhook_refuses_to_post(self, tmp_path, monkeypatch):
        install_deals(monkeypatch, [make_deal()])
        sent = []
        monkeypatch.setattr(watch, "post", lambda *args: sent.append(args))

        code = watch.run(["--live", "--state", str(tmp_path / "state.json"), "--webhook", "https://example.com/hook"])

        assert code == watch.EXIT_CONFIG
        assert sent == []

    def test_live_failure_keeps_the_deal_for_the_next_tick(self, tmp_path, monkeypatch):
        install_deals(monkeypatch, [make_deal()])
        state_path = tmp_path / "state.json"

        def boom(url, text):
            raise RuntimeError("HTTP 500")

        monkeypatch.setattr(watch, "post", boom)

        code = watch.run(["--live", "--state", str(state_path), "--webhook", VALID_WEBHOOK])

        assert code == watch.EXIT_SEND_FAILED
        assert json.loads(state_path.read_text())["announced"] == {}

    def test_live_writes_state_even_with_nothing_new(self, tmp_path, monkeypatch):
        install_deals(monkeypatch, [])

        code = watch.run(["--live", "--state", str(tmp_path / "state.json"), "--webhook", VALID_WEBHOOK])

        assert code == watch.EXIT_OK
        assert json.loads((tmp_path / "state.json").read_text()) == {"announced": {}}

    def test_regions_default_and_override(self, tmp_path, monkeypatch):
        fake = install_deals(monkeypatch, [])

        watch.run(["--state", str(tmp_path / "a.json")])
        assert fake.regions == ("id", "us")

        watch.run(["--region", "us", "--state", str(tmp_path / "b.json")])
        assert fake.regions == ("us",)

    def test_fetch_failure_is_not_swallowed_as_a_giveaway(self, tmp_path, monkeypatch):
        async def failing(regions):
            raise RuntimeError("steam down")

        monkeypatch.setattr(watch, "collect", failing)

        with pytest.raises(RuntimeError):
            watch.run(["--state", str(tmp_path / "state.json")])
