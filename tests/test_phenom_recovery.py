import importlib
import json
from types import SimpleNamespace

import pytest

import _phenom_india as phenom


@pytest.mark.parametrize("slug", ["roche", "fiserv", "blackbaud", "philips", "geaerospace", "mastercard", "marshmclennan", "abb", "abbott", "adobe", "ebay", "evernorth", "fis", "gehealthcare", "statestreet"])
def test_phenom_official_search_and_detail(monkeypatch, slug):
    fetcher = importlib.import_module(slug + "_fetcher")
    board = fetcher._board
    term = "Evernorth" if slug == "evernorth" else "India"
    detail_url = board.url.removesuffix("/search-results") + "/job/IN001"

    def get(url, timeout, params=None):
        if params:
            assert params["keywords"] == term
            rows = [
                {"jobSeqNo": "US001", "country": "United States"},
                {"jobSeqNo": "IN001", "country": "India", "jobId": "R1", "title": "Software Engineer"},
            ]
            payload = {"eagerLoadRefineSearch": {"totalHits": 2, "data": {"jobs": rows}}}
        else:
            assert url == detail_url
            payload = {"jobDetail": {"data": {"job": {"jobSeqNo": "IN001", "description": "<p>ASP.NET</p>"}}}}
        return SimpleNamespace(text="phApp.ddo = " + json.dumps(payload) + ";")

    monkeypatch.setattr(phenom, "get", get)
    jobs = fetcher.fetch_jobs("C#", "India", timeout=7)
    assert [job["id"] for job in jobs] == ["R1"]
    assert fetcher.fetch_job_description(jobs[0]["application_url"])[0] == "ASP.NET"
