import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import requests
import pytest

import gcc_public_boards as boards
import jll_fetcher as jll


def test_jll_country_facet(monkeypatch):
    def check(url, body, timeout):
        assert body["appliedFacets"] == {"locationCountry": [jll._INDIA_COUNTRY_WID]}
        return type("Page", (), {"json": lambda self: {"jobPostings": []}})()

    monkeypatch.setattr(jll, "_post_with_retries", check)
    monkeypatch.setattr(jll, "_FIRST_PAGE_IDS", None)
    assert jll.fetch_jobs("software engineer", "India") == []


@pytest.mark.parametrize("hint,delays", [("", [10, 20]), ("30", [30, 30]), ("120", [])])
def test_public_ats_throttle(monkeypatch, hint, delays):
    response = requests.Response()
    response.status_code = 429
    response.headers["Retry-After"] = hint
    sleeps = []
    monkeypatch.setattr(boards.requests, "post", lambda *args, **kwargs: response)
    monkeypatch.setattr(boards.time, "sleep", sleeps.append)
    with pytest.raises(boards.RateLimitError):
        boards.post("https://example.org/jobs", {}, 10)
    assert sleeps == delays
