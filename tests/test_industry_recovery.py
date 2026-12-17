import json
from unittest.mock import Mock

import pytest

import _semiconductor_india as alternate
import gevernova_fetcher as ge


@pytest.mark.parametrize("host", ["careers.micron.com", "jobs.nvidia.com"])
@pytest.mark.parametrize("country,req,accepted", [
    ("IN", "JR900", True), ("US", "JR900", False), ("IN", "JR901", False),
])
def test_require_india_and_matching_requisition(monkeypatch, host, country, req, accepted):
    search = Mock()
    search.json.return_value = {"data": {"positions": [{
        "id": 345, "displayJobId": "JR900", "standardizedLocations": [country],
    }]}}
    detail = Mock()
    detail.json.return_value = {"id": 345, "display_job_id": req, "job_description": "<p>ML engineer</p>"}
    get = Mock(side_effect=[search, detail])
    monkeypatch.setattr(alternate, "get", get)
    result = alternate.alternative_detail(host, "https://example.org/job/test_JR900-1", 5)
    assert result == (("ML engineer", "") if accepted else None)
    assert get.call_args_list[0].kwargs["params"]["query"] == "JR900"


def test_vernovas_requisition_id_survives_migration(monkeypatch):
    job = {"requisitionID": "R1234", "uniqueID": "foreign", "title": "Engineer",
           "originalURL": "engineer/job/R1234", "locations": [{"city": "Noida", "countryAbbr": "IN"}]}
    data = {"jobSearch": {"params": {"page_number": 1, "filter": {"country": ["India"]}}, "jobs": [job], "totalJob": 1}}
    response = Mock(text="window.__PRELOAD_STATE__ = " + json.dumps(data))
    monkeypatch.setattr(ge, "get", Mock(return_value=response))
    board = ge.GEVernovaBoard()
    assert board.load(5)[0]["id"] == "R1234"
    job["originalURL"] = "https://example.org/engineer/job/R1234"
    response.text = "window.__PRELOAD_STATE__ = " + json.dumps(data)
    with pytest.raises(ge.RateLimitError):
        board.load(5)


def test_dxc_reconciles_india_requisitions_with_inline_descriptions(monkeypatch):
    import dxc_fetcher as dxc

    job = {"ref": "51585495", "id": 123, "scout_orgid": 2492, "entity_status": "Open",
           "url": "https://careers.dxc.com/job/123/engineer", "title": "Engineer",
           "primary_city": "Bengaluru", "primary_state": "Karnataka", "primary_country": "IN",
           "description": "<p>C#</p>", "open_date": "2026-10-01T00:00:00Z"}
    response = Mock()
    response.json.return_value = {"queryResult": [job], "totalHits": 1}
    get = Mock(return_value=response)
    monkeypatch.setattr(dxc, "get", get)
    result = dxc.DXCBoard().load(5)
    assert get.call_args.kwargs["params"]["facet"] == "compliment:India"
    assert result[0]["id"] == "51585495"
    assert result[0]["description"] == "C#"
    job["primary_country"] = "US"
    with pytest.raises(dxc.RateLimitError):
        dxc.DXCBoard().load(5)
