from unittest.mock import Mock

import pytest
import requests

import _talent500_full as talent
import cyient_fetcher
import tigeranalytics_fetcher
from closed_posting import ClosedPosting


@pytest.mark.parametrize("fetcher", [cyient_fetcher, tigeranalytics_fetcher])
def test_zwayam_only_confirms_explicit_closure(monkeypatch, fetcher):
    response = Mock(status_code=404)
    response.json.return_value = {"message": "This job is no longer accepting applications."}
    response.raise_for_status.side_effect = requests.HTTPError("404")
    post = Mock(return_value=response)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
    with pytest.raises(ClosedPosting):
        fetcher.fetch_job_description("https://example.org/job-view/test")
    assert post.call_count == 1
    response.json.return_value = {"message": "Not found"}
    with pytest.raises(fetcher.RateLimitError):
        fetcher.fetch_job_description("https://example.org/job-view/test")


def test_talent500_skips_only_explicitly_inactive_rows(monkeypatch):
    base = {"company": {"slug": "example"}, "country": {"country_code": "IN"},
            "title": "Engineer", "slug": "engineer"}
    rows = [dict(base, job_code="inactive", is_active=False),
            dict(base, job_code="active", is_active=True), dict(base, job_code="unknown")]
    response = Mock()
    response.json.return_value = {"total": 3, "data": rows}
    monkeypatch.setattr(talent, "_get", lambda *_: response)
    jobs = talent.fetch_company_jobs("example", num=5, start=0, timeout=1)
    assert [job["id"] for job in jobs] == ["active", "unknown"]
