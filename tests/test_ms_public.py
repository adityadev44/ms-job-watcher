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
