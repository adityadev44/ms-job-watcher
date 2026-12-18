from unittest.mock import Mock

import pytest

import amd_fetcher as amd
import aon_fetcher as aon


@pytest.mark.parametrize("has_page", [True, False])
def test_amd_keeps_confirmed_jobs_and_never_hides_failure(monkeypatch, has_page):
    monkeypatch.setattr(amd, "_cache_error", None)
    monkeypatch.setattr(amd, "_cache_filled", False)
    monkeypatch.setattr(amd, "_cache", [])
    monkeypatch.setattr(amd, "_desc_cache", {})
    monkeypatch.setattr(amd, "_MAX_PAGE_SIZE", 1)
    first, broken = Mock(), Mock()
    first.json.return_value = {"jobs": [{"data": {"req_id": "124", "title": "Engineer", "country": "India"}}]}
    broken.json.return_value = {}
    get = Mock(side_effect=[first, broken] if has_page else [broken])
    monkeypatch.setattr(amd.requests, "get", get)
    if has_page:
        assert amd.fetch_jobs("", "")[0]["id"] == "124"
    for word in ("python", "engineer"):
        with pytest.raises(amd.RateLimitError, match="array missing"):
            amd.fetch_jobs(word, "", start=int(has_page))
    assert get.call_count == 1 + int(has_page)


def test_aon_outage_notice(monkeypatch):
    monkeypatch.setattr(aon, "_redirect_until", 0)
    response = Mock(url="https://www.aon.com/en/about/careers",
                    text="Our Careers Site is Temporarily Unavailable")
    monkeypatch.setattr(aon.requests, "get", Mock(return_value=response))
    with pytest.raises(aon.RateLimitError, match="temporarily unavailable"):
        aon.fetch_jobs("engineer", "India")
