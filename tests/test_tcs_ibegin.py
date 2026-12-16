from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import tcs_fetcher as tcs


def _data(n, job):
    return {"number": n, "totalElements": 2, "last": n == 1,
            "content": [{"id": job, "title": "Engineer", "location": "Pune", "walkIn": False}]}


def test_ibegin_pages(monkeypatch):
    pages = iter([_data(0, "1J"), _data(1, "2J")])
    monkeypatch.setattr(tcs, "_read", lambda *args: next(pages))
    rows = tcs._collect(None, 20)
    assert [row["id"] for row in rows] == ["1J", "2J"]
    assert rows[0]["location"] == "Pune, India"
    assert rows[1]["application_url"].endswith("/next/en-IN/jobs/2J")


@pytest.mark.parametrize("second", [_data(0, "2J"), _data(1, "1J"), _data(1, "2W")])
def test_ibegin_invalid_pages(monkeypatch, second):
    pages = iter([_data(0, "1J"), second])
    monkeypatch.setattr(tcs, "_read", lambda *args: next(pages))
    with pytest.raises(tcs.RateLimitError):
        tcs._collect(None, 20)
