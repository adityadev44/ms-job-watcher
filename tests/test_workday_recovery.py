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


def test_detail_fallback_normalizes_public_url(monkeypatch):
    import _gcc_workday_html as wd
    seen = []
    def capture(self, url, timeout):
        seen.append(url)
        return "software", ""
    monkeypatch.setattr(wd.IndiaWorkdayHTML, "fetch_job_description", capture)
    base = "https://demo.wd103.myworkdayjobs.com"
    for link in ["/Jobs/job/IN/role_1/apply", "/en-US/Jobs/job/IN/role_1?ref=a"]:
        assert wd.published_detail(base + link, 10)[0] == "software"
    assert seen == [base + "/en-US/Jobs/job/IN/role_1"] * 2
    with pytest.raises(wd.RateLimitError):
        wd.published_detail("https://example.org/Jobs/job/IN/role_1", 10)
