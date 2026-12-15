"""CIBC's Talent500 inventory must advance by cursor and surface hard failures."""

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cibc_fetcher


def test_cursor_walk_and_country_filter(monkeypatch):
    def row(job_id, country):
        return {
            "id": job_id, "company": {"slug": "cibcindia"},
            "country": {"country_code": country}, "location": "Hyderabad",
            "title": "Software Engineer", "slug": job_id,
        }

    def get(url, timeout, params):
        if "search_after" not in params:
            return Mock(json=lambda: {"data": [row("xyz", "US")], "total": 2, "search_after": ["xyz"]})
        assert params["search_after"] == '["xyz"]'
        return Mock(json=lambda: {"data": [row("abc", "IN")], "total": 2})

    monkeypatch.setattr(cibc_fetcher, "get", get)
    assert [job["id"] for job in cibc_fetcher._load(5)] == ["abc"]


def test_broken_inventory_fails_once_per_scan(monkeypatch):
    load = Mock(side_effect=ValueError("broken cursor"))
    monkeypatch.setattr(cibc_fetcher, "_cache", None)
    monkeypatch.setattr(cibc_fetcher, "_error", None)
    monkeypatch.setattr(cibc_fetcher, "_load", load)
    for keyword in ("engineer", "developer"):
        with pytest.raises(cibc_fetcher.RateLimitError, match="broken cursor"):
            cibc_fetcher.fetch_jobs(keyword, "India")
    load.assert_called_once()
