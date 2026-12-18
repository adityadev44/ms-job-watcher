from unittest.mock import Mock

import pytest
import bookingcom_fetcher
import sita_fetcher
import ice_fetcher


@pytest.fixture(params=[ice_fetcher, bookingcom_fetcher, sita_fetcher])
def board(request, monkeypatch):
    b = request.param
    monkeypatch.setattr(b, "_shortfall", None)
    monkeypatch.setattr(b, "_desc_cache", {})
    if b is ice_fetcher:
        monkeypatch.setattr(b, "_cache_filled", False)
        monkeypatch.setattr(b, "_cache_error", None)
        monkeypatch.setattr(b, "_job_cache", [])
    else:
        monkeypatch.setattr(b, "_india_jobs_cache", None)
    response = Mock(status_code=200)
    monkeypatch.setattr(b.requests, "get", Mock(return_value=response))
    return b, response


def test_missing_array_never_becomes_successful_zero(board):
    b, response = board
    response.json.return_value = {"error": "unavailable"}
    for _ in range(2):
        with pytest.raises(b.RateLimitError):
            b.fetch_jobs("", "India")


def test_partial_search_keeps_rows_but_marks_gap(board):
    b, response = board
    row = dict(req_id="123", title="Engineer", country="India", city="Bangalore")
    response.json.return_value = dict(totalCount=2, jobs=[dict(data=row)])
    assert b.fetch_jobs("", "India")[0]["id"] == "123"
    with pytest.raises(b.RateLimitError, match="1 rows of 2"):
        b.fetch_jobs("", "India", start=1)
