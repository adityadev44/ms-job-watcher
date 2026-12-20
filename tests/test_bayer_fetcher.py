import json
from unittest.mock import Mock

import pytest

import bayer_fetcher


def _page(jobs, total):
    params = {"page_number": 1, "filter": {"country": ["India"]}}
    state = dict(params=params, jobs=jobs, totalJob=total)
    return Mock(text="window.__PRELOAD_STATE__ = " + json.dumps(dict(jobSearch=state)))


def test_bayer_reads_requisition_ids_and_skips_internal_and_foreign(monkeypatch):
    def row(req, place, internal="false"):
        return dict(requisitionID=req, originalURL=f"role/job/{req}", title="Software Engineer",
                    isInternal=internal, locations=[place])
    india = {"countryAbbr": "IN", "city": "Bangalore", "state": "Karnataka"}
    rows = [row("JR1", india), row("JR2", {"countryAbbr": "DE", "city": "Berlin"}),
            row("JR3", india, internal="true")]
    monkeypatch.setattr(bayer_fetcher, "get", Mock(return_value=_page(rows, 3)))
    job, = bayer_fetcher.BayerBoard().load(10)
    assert job == dict(id="JR1", title="Software Engineer", location="Bangalore, Karnataka, India",
                       posting_date="", application_url="https://jobs.bayer.com/role/job/JR1")


def test_bayer_rejects_postings_from_another_host(monkeypatch):
    import _paradox_india as public
    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    row = dict(requisitionID="JR9", originalURL="https://example.com/x/job/JR9", title="Engineer",
               locations=[{"countryAbbr": "IN", "city": "Bangalore"}])
    monkeypatch.setattr(bayer_fetcher, "get", Mock(return_value=_page([row], 1)))
    with pytest.raises(public.RateLimitError, match="identity"):
        bayer_fetcher.BayerBoard().load(10)


def test_bayer_description_comes_from_jobposting(monkeypatch):
    html = ('<script type="application/ld+json">' + json.dumps(
        {"@type": "JobPosting", "description": "<p>Build C# services</p>", "datePosted": "2026-12-01T00:00"})
        + "</script>")
    monkeypatch.setattr(bayer_fetcher, "get", Mock(return_value=Mock(text=html)))
    assert bayer_fetcher.fetch_job_description("https://jobs.bayer.com/role/job/JR1") == (
        "Build C# services", "2026-12-01")
