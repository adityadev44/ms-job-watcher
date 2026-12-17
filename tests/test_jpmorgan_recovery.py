from unittest.mock import Mock

import pytest

import jpmorgan_fetcher as jpm


def test_outage_does_not_repeat_for_every_keyword(monkeypatch):
    monkeypatch.setattr(jpm, "_outage_until", 0)
    monkeypatch.setattr(jpm.time, "sleep", Mock())
    get = Mock(return_value=Mock(status_code=302, text="Unplanned Outage"))
    monkeypatch.setattr(jpm.requests, "get", get)
    for term in ("engineer", "python"):
        with pytest.raises(jpm.RateLimitError, match="unplanned outage"):
            jpm.fetch_jobs(term, "")
    assert get.call_count == 3


def test_secondary_india_location_and_raw_offsets(monkeypatch):
    monkeypatch.setattr(jpm, "_outage_until", 0)
    response = Mock(status_code=200)
    response.json.return_value = {"items": [{"TotalJobsCount": 2, "requisitionList": [
        {"Id": 123, "PrimaryLocation": "Indiana, US"},
        {"Id": 124, "PrimaryLocation": "London", "secondaryLocations": [
            {"LocationName": "Mumbai", "Country": "IN"}]},
    ]}]}
    monkeypatch.setattr(jpm.requests, "get", Mock(return_value=response))
    page = jpm.fetch_jobs("engineer", "")
    assert page.raw_count == 2 and page.total == 2
    assert len(page) == 1 and page[0]["location"] == "Mumbai, India"
