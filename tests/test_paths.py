"""Tests for runtime state path resolution and legacy migration."""

import json

import pytest

from src.config import paths


@pytest.fixture(autouse=True)
def per_test_data_dir(monkeypatch):
    """These tests drive NEKO_DATA_DIR themselves."""
    monkeypatch.delenv(paths.DATA_DIR_ENV, raising=False)


def test_data_dir_defaults_to_project_data_directory():
    assert paths.data_dir() == paths.PROJECT_ROOT / "data"


def test_env_file_is_absolute_and_project_scoped():
    """The .env lookup must not depend on the working directory."""
    assert paths.ENV_FILE.is_absolute()
    assert paths.ENV_FILE == paths.PROJECT_ROOT / ".env"


def test_data_dir_honours_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path / "state"))

    assert paths.data_dir() == tmp_path / "state"
    assert paths.data_file("config.json") == tmp_path / "state" / "config.json"


def test_data_dir_expands_user(monkeypatch):
    monkeypatch.setenv(paths.DATA_DIR_ENV, "~/neko-state")

    assert paths.data_dir() == paths.Path("~/neko-state").expanduser()
    assert not str(paths.data_dir()).startswith("~")


def test_ensure_data_dir_creates_the_directory(monkeypatch, tmp_path):
    target = tmp_path / "nested" / "state"
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(target))

    assert paths.ensure_data_dir() == target
    assert target.is_dir()


def test_migrate_moves_state_and_keeps_a_backup(monkeypatch, tmp_path):
    source = tmp_path / "workdir"
    target = tmp_path / "state"
    source.mkdir()
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(target))

    payload = {"MIN_DISCOUNT": 50}
    (source / "config.json").write_text(json.dumps(payload))
    (source / "wishlists.json").write_text(json.dumps({"1": []}))

    report = paths.migrate_legacy_files(source_dir=source)

    actions = {entry["file"]: entry["action"] for entry in report}
    assert actions == {"config.json": "migrated", "wishlists.json": "migrated"}

    assert json.loads((target / "config.json").read_text()) == payload
    assert json.loads((target / "wishlists.json").read_text()) == {"1": []}

    # The working copies are gone; the originals live in a timestamped backup.
    assert not (source / "config.json").exists()
    assert not (source / "wishlists.json").exists()
    backups = list(target.glob("backup-*"))
    assert len(backups) == 1
    assert json.loads((backups[0] / "config.json").read_text()) == payload


def test_migrate_keeps_the_data_copy_when_both_exist(monkeypatch, tmp_path):
    source = tmp_path / "workdir"
    target = tmp_path / "state"
    source.mkdir()
    target.mkdir()
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(target))

    (source / "config.json").write_text(json.dumps({"MIN_DISCOUNT": 10}))
    (target / "config.json").write_text(json.dumps({"MIN_DISCOUNT": 90}))

    report = paths.migrate_legacy_files(source_dir=source)

    assert report == [{"file": "config.json", "action": "kept_existing"}]
    assert json.loads((target / "config.json").read_text()) == {"MIN_DISCOUNT": 90}
    # The stale working copy is left untouched for the operator to inspect.
    assert json.loads((source / "config.json").read_text()) == {"MIN_DISCOUNT": 10}


def test_migrate_is_a_noop_when_source_is_the_data_directory(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path))
    (tmp_path / "config.json").write_text("{}")

    assert paths.migrate_legacy_files(source_dir=tmp_path) == []
    assert (tmp_path / "config.json").exists()


def test_migrate_ignores_unknown_and_missing_files(monkeypatch, tmp_path):
    source = tmp_path / "workdir"
    source.mkdir()
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path / "state"))
    (source / "notes.txt").write_text("hello")

    assert paths.migrate_legacy_files(source_dir=source) == []
    assert not list((tmp_path / "state").glob("backup-*"))
