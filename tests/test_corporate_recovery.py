from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import accenture_fetcher as acc
import novartis_fetcher as nov


def test_accenture_keyword_and_inline(monkeypatch):
    row = dict(country="India", location=["Delhi"], guid="ATCI-123_en", requisitionId="ATCI-123",
               title="Engineer", jobDescriptionClean="Required Python", qualificationClean="BE")
    resp = Mock()
    resp.json.return_value = {"totalHits": {"total": 21}, "data": [row]}
    post = Mock(return_value=resp)
    monkeypatch.setattr(acc.requests, "post", post)
    job, = acc.fetch_jobs("Python", "India", start=20)
    form = post.call_args.kwargs["files"]
    assert form["jobKeyword"] == (None, "Python")
    assert form["startIndex"] == (None, "20")
    assert job["description"] == "Required Python\nBE"
    assert acc.fetch_job_description(job["application_url"])[0] == job["description"]
    row["country"] = "United States"
    with pytest.raises(acc.RateLimitError):
        acc.fetch_jobs("Python", "India")


def test_novartis_reconciles_reverse_order(monkeypatch):
    def get(url, timeout, params):
        key = 1 if params["sort"] == "asc" else 2
        html = f'''<div class="query-attribute">India</div> Showing 2 results
          <table><tbody><tr><td class="views-field-field-job-title">
          <a href="/careers/career-search/job/details/req-{key}-dev">Developer</a></td>
          <td class="views-field-field-job-country">India</td>
          <td class="views-field-field-job-work-location">Delhi</td>
          <td class="views-field-field-job-posted-date">Dec 12, 2026</td></tr></tbody></table>'''
        return SimpleNamespace(content=html)
    monkeypatch.setattr(nov, "get", get)
    assert [r["id"] for r in nov.Novartis().load(5)] == ["REQ-1", "REQ-2"]
