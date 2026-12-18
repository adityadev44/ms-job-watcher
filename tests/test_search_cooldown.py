from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import matcher

CFG = {"search": {"keywords": ["a", "b", "c"], "locations": ["India", "IN"], "inter_page_delay": 0},
       "matching": {"title_family": ["Engineer"], "skills": ["python"]}}
ROW = dict(id="123", title="Engineer", location="Delhi, India", posting_date="",
           application_url="https://example.org/123", description="Python")


def board(monkeypatch, responses):
    monkeypatch.setattr(matcher.time, "sleep", Mock())
    return SimpleNamespace(fetch_jobs=Mock(side_effect=responses),
                           RateLimitError=RuntimeError, fetch_job_description=Mock())


def throttle():
    return RuntimeError("AIG Workday: 429 rate-limited")


def test_throttle_retries_same_offset_and_preserves_partial(monkeypatch, capsys):
    f = board(monkeypatch, [[ROW], throttle(), throttle(), [dict(ROW, id="456")]] + [[]] * 5)
    assert matcher.find_matching_jobs(CFG, f)[0] == 2
    assert [c.kwargs["start"] for c in f.fetch_jobs.call_args_list[:4]] == [0, 1, 1, 0]
    matcher.time.sleep.assert_any_call(30)
    assert "Search coverage incomplete" in capsys.readouterr().out


def test_recovery_resumes_keywords(monkeypatch, capsys):
    f = board(monkeypatch, [throttle(), [ROW]] + [[]] * 6)
    assert matcher.find_matching_jobs(CFG, f)[0] == 1
    assert f.fetch_jobs.call_count == 8
    assert "Search coverage incomplete" not in capsys.readouterr().out


def test_persistent_throttle_remains_failure(monkeypatch):
    f = board(monkeypatch, [throttle()] * 7)
    with pytest.raises(RuntimeError, match="Every job search failed"):
        matcher.find_matching_jobs(CFG, f)
    assert f.fetch_jobs.call_count == 7
