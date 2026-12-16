from unittest.mock import Mock
import pytest

import allstate_fetcher as allstate
import paypal_fetcher as paypal


def response(data):
    return Mock(json=Mock(return_value=data))


def test_allstate_requires_open_matching_country_and_inline_description(monkeypatch):
    row = dict(id=12, ref="R123", url="https://www.allstate.jobs/job/12/role/",
               title="Engineer", primary_country="IN", primary_city="Bangalore",
               primary_state="KA", scout_orgid=2030, entity_status="Open",
               description="<p>Python</p>", open_date="2026-12-12")
    get = Mock(return_value=response(dict(queryResult=[row], totalHits=1)))
    monkeypatch.setattr(allstate, "get", get)
    job, = allstate.AllstateBoard().fetch_jobs("", "India")
    assert job["id"] == "R123" and job["description"] == "Python"
    assert get.call_args.kwargs["params"]["facet"] == "compliment:India"
    row["entity_status"] = "Closed"
    with pytest.raises(allstate.RateLimitError):
        allstate.AllstateBoard().fetch_jobs("", "India")


def test_paypal_requires_reconciled_inventory_and_matching_details(monkeypatch):
    row = dict(id=42, displayJobId="R123", atsJobId="R123", positionUrl="/careers/job/42",
               locations=["Delhi, India"], name="Engineer", postedTs=1797292800)
    detail = dict(id=42, display_job_id="R123", job_description="<p>Python</p>")
    page = response(dict(data=dict(positions=[row], count=1)))
    get = Mock(side_effect=[page, response(detail), response(detail)])
    monkeypatch.setattr(paypal, "get", get)
    board = paypal.PayPalBoard()
    job, = board.fetch_jobs("", "India")
    assert job["id"] == "R123"
    assert board.fetch_job_description(job["application_url"])[0] == "Python"
    detail["display_job_id"] = "R999"
    with pytest.raises(paypal.RateLimitError):
        board.fetch_job_description(job["application_url"])
    row["locations"] = ["Indianapolis"]
    monkeypatch.setattr(paypal, "get", Mock(return_value=page))
    with pytest.raises(paypal.RateLimitError):
        paypal.PayPalBoard().fetch_jobs("", "India")
