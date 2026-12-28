"""Tests for bounded all-company orchestration."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

import run_all


def test_selection_is_sorted_deduplicated_and_accepts_commas() -> None:
    selected = run_all._selected_companies([["optum,amazon", "optum"]])
    assert selected == ["amazon", "optum"]


def test_unknown_company_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown companies: imaginary"):
        run_all._selected_companies([["imaginary"]])


def test_bounded_runner_continues_and_returns_deterministic_statuses() -> None:
    active = 0
    peak = 0

    def fake_main(argv: list[str]) -> int:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            return 1 if argv[0] == "amazon" else 0
        finally:
            active -= 1

    with patch("run_all.run_company.main", side_effect=fake_main) as runner:
        statuses = run_all.run_companies(
            ["amazon", "optum", "siemens"], ROOT / "config.yaml", max_workers=2
        )

    assert statuses == {"amazon": "failed", "optum": "ok", "siemens": "ok"}
    assert runner.call_count == 3
    assert peak <= 2


@pytest.mark.parametrize("workers", [1, 20])
def test_last_workday_sources_wait_for_every_other_workday_source(workers) -> None:
    events = []

    def fake_main(argv: list[str]) -> int:
        events.append(("start", argv[0]))
        time.sleep(0.05 if argv[0] == "zebra" else 0.005)
        events.append(("end", argv[0]))
        if argv[0] == "adobe":
            raise RuntimeError("boom")
        return 0

    earlier = {"adobe", "abcfitness", "intel", "shell", "zebra", "zendesk"}
    last = {"alcon", "bp", "tvh"}
    with patch("run_all.run_company.main", side_effect=fake_main):
        statuses = run_all.run_companies(
            sorted(earlier | last), ROOT / "config.yaml", max_workers=workers
        )

    assert statuses == {s: "failed" if s == "adobe" else "ok" for s in earlier | last}
    first_late = min(events.index(("start", s)) for s in last)
    assert all(events.index(("end", s)) < first_late for s in earlier - {"adobe"})


def test_last_workday_sources_run_when_selected_alone() -> None:
    with patch("run_all.run_company.main", return_value=0):
        assert run_all.run_companies(["alcon", "bp"], ROOT / "config.yaml", 20) == {
            "alcon": "ok", "bp": "ok"
        }


def test_workday_groups_only_name_registered_companies() -> None:
    assert run_all._WORKDAY_LAST < run_all._WORKDAY <= run_all.COMPANY_REGISTRY.keys()
    assert len(run_all._WORKDAY_LAST) == 19


def test_playwright_backed_companies_run_in_isolated_subprocesses() -> None:
    # honeywell/virtusa are uses_playwright=True; amazon/optum are not. Two
    # in-process fixes (dedicated threads, then a shared startup lock) were
    # each verified against a real production run and still hit "Playwright
    # Sync API inside the asyncio loop" -- something about GitHub Actions'
    # runner made it fire even across supposedly-independent dedicated
    # threads. Playwright-backed companies now run each in its own
    # subprocess instead, which has no possible shared Python state at all.
    from unittest.mock import Mock

    def fake_main(argv: list[str]) -> int:
        return 1 if argv[0] == "amazon" else 0

    subprocess_calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        subprocess_calls.append(cmd)
        return Mock(returncode=1 if cmd[-3] == "virtusa" else 0)

    with (
        patch("run_all.run_company.main", side_effect=fake_main) as runner,
        patch("run_all.subprocess.run", side_effect=fake_run) as sub_run,
    ):
        statuses = run_all.run_companies(
            ["amazon", "optum", "honeywell", "virtusa"],
            ROOT / "config.yaml",
            max_workers=1,
        )

    # General (non-Playwright) companies still go through the in-process path.
    assert runner.call_count == 2
    assert {call.args[0][0] for call in runner.call_args_list} == {"amazon", "optum"}

    # Playwright-backed companies each get their own `python run_company.py <slug> ...` subprocess.
    assert sub_run.call_count == 2
    invoked_slugs = {cmd[-3] for cmd in subprocess_calls}
    assert invoked_slugs == {"honeywell", "virtusa"}
    for cmd in subprocess_calls:
        assert cmd[0] == sys.executable
        assert cmd[1].endswith("run_company.py")
        assert cmd[-2:] == ["--config", str(ROOT / "config.yaml")]

    assert statuses == {
        "amazon": "failed", "optum": "ok", "honeywell": "ok", "virtusa": "failed",
    }


def test_main_exits_nonzero_if_one_pipeline_fails(capsys) -> None:
    with patch(
        "run_all.run_companies",
        return_value={"optum": "ok", "amazon": "failed"},
    ) as execute:
        result = run_all.main(["--companies", "optum,amazon", "--workers", "3"])

    assert result == 1
    execute.assert_called_once_with(
        ["amazon", "optum"], ROOT / "config.yaml", 3
    )
    output = capsys.readouterr().out
    assert output.index("amazon: failed") < output.index("optum: ok")
    assert "Total: 2 | Succeeded: 1 | Failed: 1" in output


def test_validate_does_not_execute_pipelines(capsys) -> None:
    with (
        patch("run_all.validate_companies", return_value={}) as validate,
        patch("run_all.run_companies") as execute,
    ):
        result = run_all.main(["--companies", "optum", "--validate"])

    assert result == 0
    validate.assert_called_once_with(["optum"], ROOT / "config.yaml")
    execute.assert_not_called()
    assert "VALIDATION SUMMARY" in capsys.readouterr().out


def test_validation_failure_is_reported() -> None:
    with patch("run_all.validate_companies", return_value={"optum": "bad contract"}):
        assert run_all.main(["--companies", "optum", "--validate"]) == 1


def test_invalid_worker_count_is_rejected() -> None:
    with pytest.raises(SystemExit):
        run_all.main(["--workers", "0"])


def test_main_tolerates_isolated_source_failures(capsys) -> None:
    statuses = {f"s{i}": "ok" for i in range(9)} | {"broken": "failed"}
    with patch("run_all.run_companies", return_value=statuses):
        assert run_all.main(["--companies", "optum"]) == 0
    assert "::warning::1/10 pipelines failed" in capsys.readouterr().out


def test_main_fails_on_systemic_failures_or_strict_ratio() -> None:
    statuses = {"a": "ok", "b": "failed", "c": "failed", "d": "ok"}
    with patch("run_all.run_companies", return_value=statuses):
        assert run_all.main(["--companies", "optum"]) == 1
    mostly_ok = {f"s{i}": "ok" for i in range(9)} | {"broken": "failed"}
    with patch("run_all.run_companies", return_value=mostly_ok):
        assert run_all.main(["--companies", "optum", "--max-failure-ratio", "0"]) == 1
