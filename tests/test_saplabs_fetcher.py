from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import saplabs_fetcher as sap


def test_sap_board_uses_application_tenant_and_checks_country(monkeypatch):
    job = {"name": "Developer", "id": "123", "location": {"country": "in", "city": "Bangalore"}}
    response = Mock()
    response.json.return_value = {"totalFound": 1, "content": [job]}
    request = Mock(return_value=response)
    monkeypatch.setattr(sap, "get", request)
    entry = sap.SapLabsBoard().fetch_jobs("", "India")[0]
    assert "SAPITBusinessSysteme" in request.call_args.args[0]
    assert entry["location"] == "Bangalore, India"
    job["location"]["country"] = "us"
    with pytest.raises(sap.RateLimitError):
        sap.SapLabsBoard().fetch_jobs("", "India")
