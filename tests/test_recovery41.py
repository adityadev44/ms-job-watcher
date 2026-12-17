from unittest.mock import Mock
import pytest

import insightsoftware_fetcher as insight
import m2p_fetcher as m2p


def test_preserve_verified_roles_during_location_throttle(monkeypatch):
    def card(place, identifier):
        return f'''<article data-careers-job data-job-location="{place}">
            <h2><a href="{insight._BASE_URL}/en-US/External/job/test_{identifier}">Engineer</a></h2>
            </article>'''
    html = '<div data-careers-listings>' + card("2 locations","REQ1") + card("India","REQ2-1") + card("Indiana","REQ3") + '</div>'
    monkeypatch.setattr(insight, "get", Mock(return_value=Mock(content=html)))
    monkeypatch.setattr(insight, "_info", Mock(side_effect=insight.RateLimitError("429")))
    insight._inventory.cache_clear()
    try:
        job, = insight.fetch_jobs("", "")
        assert job["id"] == "REQ2"
        with pytest.raises(insight.RateLimitError, match="Unresolved"):
            insight.fetch_jobs("", "", start=1)
    finally:
        insight._inventory.cache_clear()


def test_m2p_invalid_board_never_becomes_empty_success(monkeypatch):
    monkeypatch.setattr(m2p, "_cache_filled", False)
    monkeypatch.setattr(m2p, "_get_json", Mock(return_value={"status": 0}))
    for _ in range(2):
        with pytest.raises(m2p.RateLimitError):
            m2p.fetch_jobs("", "")


def test_paradox_overlap_recovery(monkeypatch):
    import _paradox_india as public
    from gevernova_fetcher import GEVernovaBoard

    def page(ids):
        return {"totalJob": 11, "jobs": [
            dict(requisitionID=str(i), title="Engineer", originalURL=f"eng/job/{i}",
                 locations=[{"countryAbbr": "IN", "city": "Delhi"}]) for i in ids
        ]}

    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    board = GEVernovaBoard()
    first = page(range(10))
    board.read_page = Mock(side_effect=[first, page([9]), first, page([10])])
    assert len(board.fetch_jobs("", "")) == 11
    assert board.read_page.call_args.kwargs["alternate"]
    assert board.fetch_jobs("", "", start=11) == []
    board = GEVernovaBoard()
    board.read_page = Mock(side_effect=[first, page([9]), first, page([9])])
    assert len(board.fetch_jobs("", "")) == 10
    with pytest.raises(public.RateLimitError, match="10 unique postings of 11"):
        board.fetch_jobs("", "", start=10)


def test_unfiltered_paradox_default_cannot_count_as_zero(monkeypatch):
    import _paradox_india as public
    from stryker_fetcher import StrykerBoard
    import json
    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    board = StrykerBoard()
    def response(params):
        state = dict(params=params, jobs=[], totalJob=0)
        return Mock(text="window.__PRELOAD_STATE__ = "+json.dumps(dict(jobSearch=state)))
    board.get_page = Mock(side_effect=[response({}), response({"page_number":1,"location_name":"India"})])
    with pytest.raises(public.RateLimitError):
        board.load(10)
    assert board.get_page.call_count == 2
    board.get_page = Mock(return_value=response({}))
    with pytest.raises(public.RateLimitError):
        board.load(10)


def test_guidewire_cache_is_scoped(monkeypatch, tmp_path):
    import workday_cache
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    job = dict(id="x", title="Engineer", posting_date="", location="India",
               application_url="https://wd5.myworkdaysite.com/recruiting/guidewire/external/job/x")
    assert workday_cache.cache_file("Guidewire", job)
    job["application_url"] = job["application_url"].replace("guidewire", "another")
    assert workday_cache.cache_file("Guidewire", job) is None

def test_stryker_scoped_zero_retries_country_search(monkeypatch):
    import json
    import stryker_fetcher
    import _paradox_india as public
    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    def response(jobs):
        params = {"page_number": 1, "filter": {"country": ["India"]}}
        state = dict(params=params, jobs=jobs, totalJob=len(jobs))
        return Mock(text="window.__PRELOAD_STATE__ = " + json.dumps(dict(jobSearch=state)))
    row = dict(uniqueID="42", originalURL="eng/job/42", title="Engineer",
               locations=[{"countryAbbr": "IN", "city": "Delhi"}])
    get = Mock(side_effect=[response([]), response([row]), response([]), response([])])
    monkeypatch.setattr(stryker_fetcher, "get", get)
    assert stryker_fetcher.StrykerBoard().load(10)[0]["id"] == "42"
    assert all(call.kwargs["params"]["filter[country][0]"] == "India"
               for call in get.call_args_list)
    with pytest.raises(public.RateLimitError):
        stryker_fetcher.StrykerBoard().fetch_jobs("", "")


def test_interrupted_country_page_retries_without_ignoring_throttle(monkeypatch):
    import _paradox_india as public
    from stryker_fetcher import StrykerBoard
    import json
    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    board = StrykerBoard()
    state = dict(params=dict(page_number=7, filter={"country": ["India"]}), jobs=[{}], totalJob=84)
    ok = Mock(text="window.__PRELOAD_STATE__ = " + json.dumps(dict(jobSearch=state)))
    for first in (public.RateLimitError("Read timed out"), Mock(text="window.__PRELOAD_STATE__ = {")):
        board.get_page = Mock(side_effect=[first, ok])
        assert board.read_page(7, 10) == state
        board.get_page.assert_called_with(7, 10, 1)
    board.get_page = Mock(side_effect=public.RateLimitError("429"))
    with pytest.raises(public.RateLimitError, match="429"):
        board.read_page(7, 10)
    assert board.get_page.call_count == 1
