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
