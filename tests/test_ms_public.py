import json
from unittest.mock import Mock

import requests
import pytest

import fetcher
import workday_cache

URL = "https://apply.careers.microsoft.com/careers/job/123?domain=microsoft.com"


@pytest.mark.parametrize("url, employer", [(URL, "Microsoft"), (URL+"0", "Microsoft"), (URL, "Other")])
def test_public_fallback(monkeypatch, url, employer):
    api = Mock(status_code=429)
    api.raise_for_status.side_effect = requests.HTTPError("429")
    data = {"@type": "JobPosting", "url": url, "hiringOrganization": {"name": employer},
            "description": "<p>Python &amp; SQL</p>"}
    page = Mock(text='<script type="application/ld+json">'+json.dumps(data)+'</script>')
    get = Mock(side_effect=[api, page])
    monkeypatch.setattr(fetcher.requests, "get", get)
    if url == URL and employer == "Microsoft":
        assert fetcher.fetch_job_description(URL) == "Python & SQL"
    else:
        with pytest.raises(fetcher.RateLimitError, match="429"):
            fetcher.fetch_job_description(URL)
    assert get.call_args.args == (URL,)


def test_ms_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    job = dict(id="1", application_url=URL, title="Engineer", location="India", posting_date="")
    assert workday_cache.cache_file("Microsoft", job)
    assert not workday_cache.cache_file("Other", job)


def test_interrupted_inventory_retains_rows_without_keyword_storm(monkeypatch, capsys):
    from matcher import find_matching_jobs
    page = Mock(status_code=200)
    page.json.return_value = {"data": {"count": 2, "positions": [
        dict(displayJobId="1", name="Manager", locations=["Delhi, India"],
             positionUrl="/careers/job/123")]}}
    busy = Mock(status_code=429, headers={})
    get = Mock(side_effect=[page] + [busy] * 5)
    monkeypatch.setattr(fetcher.requests.Session, "get", get)
    monkeypatch.setattr(fetcher.time, "sleep", Mock())
    fallback = Mock()
    monkeypatch.setattr(fetcher, "fetch_jobs", fallback)
    cfg = {"search": {"keywords": ["a", "b"]}, "matching": {"title_family": ["Engineer"]}}
    assert find_matching_jobs(cfg, fetcher, source_label="Microsoft") == (1, [])
    assert "Search coverage incomplete: Microsoft HTTP 429 after 1 of 2" in capsys.readouterr().out
    fallback.assert_not_called()
    assert [c.kwargs["params"]["start"] for c in get.call_args_list] == [0] + [1] * 5


def test_microsoft_long_pause_does_not_trigger_keyword_search(monkeypatch):
    busy = Mock(status_code=429, headers={"Retry-After": "120"})
    get = Mock(return_value=busy)
    monkeypatch.setattr(fetcher.requests.Session, "get", get)
    with pytest.raises(fetcher.RateLimitError, match="429"):
        fetcher.microsoft_india_inventory(350, 1)
    get.assert_called_once()
