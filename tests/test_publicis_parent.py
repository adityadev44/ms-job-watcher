from unittest.mock import Mock
import pytest
import publicissapient_fetcher as p
from matcher import find_matching_jobs


@pytest.fixture
def get(monkeypatch):
    p._page.cache_clear()
    client = Mock()
    monkeypatch.setattr(p.requests, "get", client)
    yield client
    p._page.cache_clear()


def page(payload):
    response = Mock()
    response.json.return_value = payload
    return response


def test_empty_brand_page_keeps_parent_offset(get):
    cfg = dict(search=dict(keywords=["engineer", "cloud"], locations=["India"], inter_page_delay=0))
    job = dict(req_id="2", title="Engineer", tags2=["Sapient"], full_location="Delhi, India",
               apply_url="https://example.org/2", description="Python")
    get.side_effect = [page(dict(totalCount=2, jobs=[dict(data=dict(req_id="1", title="Other"))])),
                       page(dict(totalCount=2, jobs=[dict(data=job)]))]
    assert find_matching_jobs(cfg, p)[0] == 1
    assert [c.kwargs["params"]["offset"] for c in get.call_args_list] == [0, 1]


def test_error_payload_is_not_zero(get):
    get.return_value = page({})
    with pytest.raises(p.RateLimitError):
        p.fetch_jobs("", "India")
