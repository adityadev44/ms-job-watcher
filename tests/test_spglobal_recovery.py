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
    sp._careers_response.cache_clear()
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
    sp._careers_response.cache_clear()


def test_syndicated_country_subset_keeps_gap_and_india_only(monkeypatch):
    row = dict(req_id="123", client_code="spglobal", title="Engineer",
               full_location="Penang, Malaysia; Bengaluru, India", description="Python",
               apply_url=f"{sp._BASE_URL}/en-us/{sp._SITE}/job/Penang/Engineer_123/apply")
    monkeypatch.setattr(sp, "_recovery", None)
    monkeypatch.setattr(sp, "_workday_jobs", Mock(side_effect=sp.RateLimitError("429")))
    monkeypatch.setattr(sp, "_careers_response", lambda timeout: {"jobs": [{"data": row}]})
    job, = sp.fetch_jobs("python", "India")
    assert (job["id"], job["location"], job["description"]) == ("123", "Bengaluru, India", "Python")
    with pytest.raises(sp.RateLimitError, match="429"):
        sp.fetch_jobs("python", "India", start=1)


def test_peer_delivery_history(monkeypatch, tmp_path):
    import run_company as runner
    monkeypatch.setattr(runner, "_ROOT", tmp_path)
    runner.save_seen_ids(tmp_path / runner.get_company("spglobal_careers").seen_file, {"123"})
    matcher = Mock(return_value=(1, []))
    monkeypatch.setattr(runner, "find_matching_jobs", matcher)
    runner.run_company_pipeline("spglobal")
    assert "123" in matcher.call_args.kwargs["known_ids"]
