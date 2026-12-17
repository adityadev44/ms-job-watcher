from unittest.mock import Mock

import pytest

import spglobal_fetcher as sp


@pytest.mark.parametrize("changes", [{}, {"country_code": "MY"}, {"req_id": "42"},
                                      {"client_code": "other"}, {"description": ""}])
def test_only_matching_india_posting_can_supply_missing_detail(monkeypatch, changes):
    path = "/job/Hyderabad/Engineering_330899-2"
    row = dict(client_code="spglobal", country_code="IN", req_id="330899",
               description="<p>Python</p>", posted_date="2026-12-17T00:00:00",
               apply_url=f"{sp._BASE_URL}/en-us/{sp._SITE}{path}/apply")
    row.update(changes)
    response = Mock()
    response.json.return_value = {"jobs": [{"data": row}]}
    monkeypatch.setattr(sp.requests, "get", Mock(return_value=response))
    monkeypatch.setattr(sp, "_workday_description", Mock(side_effect=sp.RateLimitError("429")))
    sp._published_india_details.cache_clear()
    try:
        url = sp._JOB_BASE + path
        if changes:
            with pytest.raises(sp.RateLimitError, match="429"):
                sp.fetch_job_description(url)
        else:
            assert sp.fetch_job_description(url) == ("Python", "2026-12-17")
            with pytest.raises(sp.RateLimitError):
                sp.fetch_job_description(url + "-1")
            sp.requests.get.assert_called_once()
    finally:
        sp._published_india_details.cache_clear()
