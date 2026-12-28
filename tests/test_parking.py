"""Sources that stay broken are paused, probed later and restored on success."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

import notifier
import run_all


@pytest.fixture
def state(tmp_path, monkeypatch):
    path = tmp_path / "failures.json"
    monkeypatch.setattr(notifier, "_FAILURES_PATH", path)
    monkeypatch.setattr(notifier, "send_email", lambda *a, **k: None)
    clock = [1_800_000_000]
    monkeypatch.setattr(notifier.time, "time", lambda: clock[0])
    return path, clock


def fail(times, source="Optum"):
    for _ in range(times):
        notifier.notify_pipeline_error(source, RuntimeError("down"))


def test_brief_outages_are_not_parked(state):
    fail(5)
    assert notifier.parked_sources() == {}


def test_pause_grows_and_always_expires(state):
    _, clock = state
    fail(6)
    first = notifier.parked_sources()["Optum"] - clock[0]
    fail(18)
    later = notifier.parked_sources()["Optum"] - clock[0]
    assert 2 * 3600 <= first <= 2.5 * 3600 and 6 * 3600 <= later <= 6.5 * 3600
    clock[0] += later
    assert notifier.parked_sources() == {}


def test_success_restores_the_source(state):
    fail(30)
    notifier.reset_failure_count("Optum")
    assert notifier.parked_sources() == {}
    assert json.loads(state[0].read_text())["Optum"] == 0


@pytest.mark.parametrize("retries", ["bad", {"Optum": "soon"}, {"Optum": 9_999_999_999}])
def test_corrupt_retry_state_never_parks(state, retries):
    state[0].write_text(json.dumps({"_retry_at": retries}))
    assert notifier.parked_sources() == {}


def test_full_scan_skips_parked_but_explicit_selection_runs(state, capsys):
    fail(30)
    with patch("run_all.run_companies", return_value={"amazon": "ok"}) as run, \
            patch("run_all._selected_companies", return_value=["amazon", "optum"]), \
            patch("run_all._workday_gate.install"):
        assert run_all.main([]) == 0
        assert run.call_args.args[0] == ["amazon"]
        assert "retried later: optum" in capsys.readouterr().out
        run_all.main(["--companies", "optum"])
        assert run.call_args.args[0] == ["amazon", "optum"]
