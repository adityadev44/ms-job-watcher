from unittest.mock import Mock
import pytest
import rippling_fetcher as r
import workday_cache


@pytest.mark.parametrize("response", [r.RateLimitError("timeout"), {"hits": [], "nbHits": 5}])
def test_unavailable_board_cannot_turn_into_zero(monkeypatch, response):
    monkeypatch.setattr(r, "_cache_filled", False)
    monkeypatch.setattr(r, "_cache_error", None)
    mock = Mock(side_effect=[response])
    monkeypatch.setattr(r, "_algolia_query", mock)
    for keyword in ("python", "software"):
        with pytest.raises(r.RateLimitError):
            r.fetch_jobs(keyword, "India")
    mock.assert_called_once()


def test_rippling_cache_identity(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    row = dict(id="123", title="Developer", posting_date="", location="India",
               application_url="https://ats.rippling.com/rippling/jobs/123")
    assert workday_cache.cache_file("Rippling", row)
    assert not workday_cache.cache_file("Rippling", dict(row, id="321"))


@pytest.mark.parametrize("wrong", [False, True])
def test_official_board_matches_identity(monkeypatch, wrong):
    key = "94ece243-cd06-4b02-b10d-ed52e64172ec"
    url = "https://ats.rippling.com/rippling/jobs/" + key
    api = Mock(status_code=200)
    api.json.return_value = dict(uuid="other" if wrong else key, companyName="Rippling",
                                  url=url, description={"role": "<p>Python</p>"})
    get = Mock(side_effect=[api, Mock(status_code=200, text="")])
    monkeypatch.setattr(r.requests, "get", get)
    monkeypatch.setattr(r, "_desc_cache", {})
    body, _ = r.fetch_job_description(url)
    assert body == ("" if wrong else "Python")
    assert get.call_count == (2 if wrong else 1)
