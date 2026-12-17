import json
from unittest.mock import Mock

import pytest
import target_fetcher as target


@pytest.fixture
def rows(monkeypatch):
    target._directory.cache_clear()
    job = dict(country="India", city="Bangalore", requisitionid="R123", url="/jobs/test",
               title="Engineer", dateposted="2026-12-01", applyurl="https://example.org/job/R123")
    data = dict(count=2, results=[dict(document=job),
                dict(document=dict(job, requisitionid="R123-560045", url="/jobs/alias"))])
    post = Mock()
    post.return_value.json.return_value = data
    monkeypatch.setattr(target.requests, "post", post)
    yield data
    target._directory.cache_clear()


def test_target_alias_and_description(rows, monkeypatch):
    jobs = target.fetch_jobs("", "India")
    assert jobs.total == 1 and jobs[0]["id"] == "R123"
    info = {"@type": "JobPosting", "identifier": "R123-560045",
            "jobLocation": {"address": {"addressCountry": "IN"}},
            "description": "&lt;p&gt;Python&lt;/p&gt;"}
    get = Mock()
    monkeypatch.setattr(target.requests, "get", get)
    for identifier in ("R123-560045", "R456"):
        info["identifier"] = identifier
        get.return_value.content = f'<script type="application/ld+json">{json.dumps(info)}</script>'.encode()
        url = jobs[0]["application_url"]
        if identifier == "R456":
            with pytest.raises(target.RateLimitError):
                target.fetch_job_description(url)
        else:
            assert target.fetch_job_description(url) == ("Python", "2026-12-01")


def test_target_conflicting_alias_or_truncated_inventory(rows):
    rows["count"] = 3
    assert not target._directory()
    target._directory.cache_clear()
    rows["count"] = 2
    rows["results"][1]["document"]["applyurl"] += "other"
    assert not target._directory()
