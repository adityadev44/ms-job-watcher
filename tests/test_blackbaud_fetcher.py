"""Regression checks for the employer careers feed used in place of Workday."""
import pytest

from blackbaud_fetcher import _BASE
from _phenom_india import IndiaCareers, RateLimitError


def test_indianapolis_and_unconfirmed_locations_excluded(monkeypatch):
    board = IndiaCareers(_BASE + "/search-results")
    rows = [{"country": "United States", "city": "Indianapolis", "jobSeqNo": "US1"},
            {"jobSeqNo": "unknown"},
            {"country": "India", "location": "Hyderabad", "jobSeqNo": "IN1",
             "jobId": "R001", "title": "Software Engineer"}]
    monkeypatch.setattr(board, "page", lambda *_: (rows, len(rows)))
    result = board.fetch_jobs("", "India")
    assert len(result) == 1
    assert result[0]["id"] == "R001"
    assert result[0]["location"] == "Hyderabad, India"


def test_missing_inventory_is_not_empty_success(monkeypatch):
    board = IndiaCareers(_BASE + "/search-results")

    def failed(*args):
        raise RateLimitError("unavailable")

    monkeypatch.setattr(board, "page", failed)
    with pytest.raises(RateLimitError, match="unavailable"):
        board.fetch_jobs("", "India")
