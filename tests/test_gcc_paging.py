"""Overlapping pages should recover only if the advertised inventory is complete."""
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import eaton_fetcher as eaton


def page(*ids):
    return Mock(json=lambda: {"data": {"count": 3, "positions": [
        dict(id=i, name="Developer", positionUrl=f"/careers/job/{i}", standardizedLocations=["Pune, IN"])
        for i in ids
    ]}})


def test_overlap(monkeypatch):
    get = Mock(side_effect=[page(1, 2), page(2), page(2, 3)])
    monkeypatch.setattr(eaton, "get", get)
    assert [x["id"] for x in eaton.EatonBoard().load(10)] == ["1", "2", "3"]
    assert [call.kwargs["params"]["start"] for call in get.call_args_list] == [0, 2, 1]


def test_replayed_inventory(monkeypatch):
    monkeypatch.setattr(eaton, "get", Mock(return_value=page(1, 2)))
    with pytest.raises(eaton.RateLimitError, match="2 unique jobs of 3"):
        eaton.EatonBoard().load(10)


def test_hitachi_retains_verified_rows_and_reports_shortfall(monkeypatch):
    import hitachienergy_fetcher as hitachi
    items = [{"url": f"https://www.hitachienergy.com/jobs/{n}", "title": "Developer", "location": "India"}
             for n in range(19)]
    response = Mock(json=lambda: {"items": items, "totalNumber": 20})
    monkeypatch.setattr(hitachi, "get", Mock(return_value=response))
    board = hitachi.HitachiEnergyBoard()
    assert len(board.fetch_jobs("", "India")) == 19
    with pytest.raises(hitachi.RateLimitError, match="19 unique jobs of 20"):
        board.fetch_jobs("", "India", start=19)


def test_phenom_preserves_jobs_but_reports_gap_at_end(monkeypatch):
    from _phenom_india import IndiaCareers
    board = IndiaCareers("https://example.org/jobs")
    rows = [dict(jobSeqNo=str(i), title="Engineer", country="India") for i in range(19)]
    monkeypatch.setattr(board, "page", lambda *args: (rows, 20))
    assert len(board.fetch_jobs("", "India")) == 19
    with pytest.raises(eaton.RateLimitError, match="19 unique"):
        board.fetch_jobs("", "India", start=19)
