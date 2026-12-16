from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from closed_posting import ClosedPosting
from matcher import find_matching_jobs
from workday_inventory import WorkdayPage, complete_inventory


def page(ids, total):
    rows = [dict(id=i, location="Delhi, India", title="Software Engineer",
                 posting_date="", application_url="https://example.com/job") for i in ids]
    return WorkdayPage(rows, {"jobPostings": rows, "total": total})


@pytest.mark.parametrize("pages", [
    [page([1], 201)], [page([], 0)], [page([1], None)],
    [page([1], 2), page([], 0)], [page([1], 2), page([1], 0)],
])
def test_unproven_inventory_requires_keyword_search(pages):
    assert complete_inventory(Mock(side_effect=pages), "India", 500, 0) is None


def test_verified_inventory_and_explicit_closure(capsys):
    search = Mock(side_effect=[page([1], 2), page([2], 0)])
    details = Mock(side_effect=ClosedPosting())
    fetcher = SimpleNamespace(fetch_jobs=search, fetch_job_description=details,
                              INDIA_INVENTORY=True, RateLimitError=RuntimeError)
    config = {"search": {"keywords": ["python", "ai"], "locations": ["India"],
                         "inter_page_delay": 0}, "matching": {"title_family": ["engineer"]}}
    assert find_matching_jobs(config, fetcher) == (2, [])
    assert [c.args[0] for c in search.call_args_list] == ["", ""]
    assert details.call_count == 2
    assert "unverified" not in capsys.readouterr().out


def test_failed_inventory_restores_all_keywords():
    search = Mock(side_effect=[ValueError("no data"), [], []])
    fetcher = SimpleNamespace(fetch_jobs=search, fetch_job_description=Mock(),
                              INDIA_INVENTORY=True, RateLimitError=RuntimeError)
    config = {"search": {"keywords": ["python", "ai"], "locations": ["India"]}}
    assert find_matching_jobs(config, fetcher) == (0, [])
    assert [c.args[0] for c in search.call_args_list] == ["", "python", "ai"]
