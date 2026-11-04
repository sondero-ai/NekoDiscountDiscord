"""Behaviour of scripts/ci-watch.sh.

The watcher is a shell script, so these tests drive it with a stub ``gh`` and an
overridden platform status: no network, no real workflow runs.
"""

import json
import os
import pathlib
import subprocess

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "ci-watch.sh"
HEAD_SHA = "abc1234def5678901234567890abcdef12345678"

FAKE_GH = """#!/usr/bin/env bash
# Records every call and answers the two read paths the watcher uses.
printf '%s\\n' "$*" >>"$CALLS_FILE"
case "$1" in
  api) printf '%s\\n' "$HEAD_SHA" ;;
  run) printf '%s\\n' "$RUNS_JSON" ;;
  workflow) exit 0 ;;
  *) exit 0 ;;
esac
"""


def make_env(tmp_path, *, status="operational", conclusion="startup_failure", runs=None, attempts=None):
    fake_gh = tmp_path / "gh"
    fake_gh.write_text(FAKE_GH)
    fake_gh.chmod(0o755)

    calls = tmp_path / "calls.log"
    calls.write_text("")

    if runs is None:
        runs = [
            {
                "databaseId": 42,
                "headSha": HEAD_SHA,
                "status": "completed",
                "conclusion": conclusion,
                "attempt": 1,
            }
        ]

    state = tmp_path / "state.json"
    if attempts is not None:
        state.write_text(json.dumps({f"attempts:{HEAD_SHA}": attempts}))

    env = {
        **os.environ,
        "CI_WATCH_GH": str(fake_gh),
        "CI_WATCH_STATUS": status,
        "CI_WATCH_STATE": str(state),
        "CI_WATCH_NO_NOTIFY": "1",
        "CALLS_FILE": str(calls),
        "RUNS_JSON": json.dumps(runs),
        "HEAD_SHA": HEAD_SHA,
        "HOME": str(tmp_path),
    }
    env.pop("ALERT_WEBHOOK_URL", None)
    return env, calls, state


def run_watch(env):
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)


def calls_of(calls: pathlib.Path) -> list[str]:
    """Writes only: reads (api / run list) are not actions."""
    return [line for line in calls.read_text().splitlines() if line.startswith(("workflow", "run rerun"))]


class TestPlatformState:
    def test_waits_while_actions_is_degraded(self, tmp_path):
        env, calls, _ = make_env(tmp_path, status="partial_outage")

        result = run_watch(env)

        assert result.returncode == 0
        assert "waiting for the platform" in result.stdout
        assert calls.read_text() == ""  # nothing is even read while the platform is down


class TestRetries:
    def test_dispatches_when_the_run_has_no_jobs(self, tmp_path):
        env, calls, state = make_env(tmp_path, conclusion="startup_failure")

        run_watch(env)

        called = calls_of(calls)
        assert not any("run rerun" in c for c in called), "a startup_failure run has nothing to rerun"
        assert any("workflow run" in c for c in called)
        assert json.loads(state.read_text())[f"attempts:{HEAD_SHA}"] == "1"

    def test_reruns_a_run_that_has_jobs(self, tmp_path):
        env, calls, _ = make_env(tmp_path, conclusion="failure")

        run_watch(env)

        assert any("run rerun 42" in c for c in calls_of(calls))

    def test_second_tick_respects_the_cooldown(self, tmp_path):
        env, calls, _ = make_env(tmp_path, conclusion="startup_failure")
        run_watch(env)
        calls.write_text("")

        result = run_watch(env)

        assert "cooldown active" in result.stdout
        assert calls_of(calls) == []

    def test_gives_up_after_the_attempt_budget(self, tmp_path):
        env, calls, _ = make_env(tmp_path, conclusion="startup_failure", attempts=3)

        exhausted = run_watch(env)
        repeated = run_watch(env)

        assert calls_of(calls) == []
        assert "after 3 retries" in exhausted.stdout
        assert "staying quiet" in repeated.stdout

    def test_pending_run_is_left_alone(self, tmp_path):
        env, calls, _ = make_env(
            tmp_path,
            runs=[{"databaseId": 42, "headSha": HEAD_SHA, "status": "in_progress", "conclusion": None}],
        )

        result = run_watch(env)

        assert "nothing to do" in result.stdout
        assert calls_of(calls) == []


class TestGreenRun:
    def test_success_is_reported_once(self, tmp_path):
        env, _, _ = make_env(tmp_path, conclusion="success")

        first = run_watch(env)
        second = run_watch(env)

        assert "CI green" in first.stdout
        assert "already reported green" in second.stdout

    def test_missing_run_is_dispatched(self, tmp_path):
        env, calls, _ = make_env(tmp_path, runs=[])

        run_watch(env)

        assert any("workflow run" in c for c in calls_of(calls))
