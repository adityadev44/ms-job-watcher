from unittest.mock import Mock

import pytest
import requests

import gcc_public_boards as boards
import jpmorgan_fetcher as jpm
import m2p_fetcher as m2p


def test_oracle_outage_then_valid_json(monkeypatch):
    outage = Mock(status_code=302, text="Unplanned Outage")
    valid = Mock(status_code=200)
    valid.json.return_value = {"items": [{"requisitionList": [
        {"Id": 123, "Title": "Engineer", "PrimaryLocation": "Mumbai, India"}]}]}
    monkeypatch.setattr(requests, "get", Mock(side_effect=[outage, valid]))
    monkeypatch.setattr(jpm.time, "sleep", Mock())
    assert jpm.fetch_jobs("engineer", "India")[0]["id"] == "123"


def test_oracle_persistent_outage_visible(monkeypatch):
    monkeypatch.setattr(jpm, "_outage_until", 0)
    outage = Mock(status_code=302, text="Unplanned Outage")
    monkeypatch.setattr(requests, "get", Mock(return_value=outage))
    monkeypatch.setattr(jpm.time, "sleep", Mock())
    with pytest.raises(jpm.RateLimitError, match="unplanned outage"):
        jpm.fetch_jobs("engineer", "India")


def test_m2p_500_uses_long_pause(monkeypatch):
    failed = requests.Response()
    failed.status_code = 500
    valid = Mock(status_code=200)
    valid.json.return_value = {"status": 1, "data": []}
    monkeypatch.setattr(requests, "get", Mock(side_effect=[failed, valid]))
    monkeypatch.setattr(m2p.time, "sleep", Mock())
    assert m2p._get_json("url")["status"] == 1
    m2p.time.sleep.assert_called_once_with(10)


def test_kn_repeated_ids_never_count_as_complete(monkeypatch):
    def post(url, body, timeout):
        assert body["size"] == 100 and body["sortBy"] == "Most recent"
        return {"refineSearch": {"status": 200, "totalHits": 2,
                                 "data": {"jobs": [{"jobId": "1"}] * 2}}}
    monkeypatch.setattr(boards, "post", post)
    with pytest.raises(boards.RateLimitError, match="repeated"):
        boards.Phenom().load(2)
