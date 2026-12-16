import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest
import virtusa_fetcher as board


def test_overlapping_cards_preserve_unique_offsets(monkeypatch):
    monkeypatch.setattr(board, "_list_page", lambda pos, timeout: [
        {"id": str(i)} for i in range(pos, pos + 11)
    ])
    jobs = board.fetch_jobs("", "India") + board.fetch_jobs("", "India", start=20)
    assert [job["id"] for job in jobs] == [str(i) for i in range(40)]


def test_replayed_page_fails(monkeypatch):
    monkeypatch.setattr(board, "_list_page", lambda *a: [{"id": "old"}])
    with pytest.raises(board.RateLimitError):
        board.fetch_jobs("", "India")
