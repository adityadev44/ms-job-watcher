from unittest.mock import Mock

import pytest
import requests

import _jibe_outage
import gallagher_fetcher
import healthedge_fetcher
import pepsico_fetcher
import schneiderelectric_fetcher
import spglobal_careers_fetcher


@pytest.mark.parametrize("board", [gallagher_fetcher, healthedge_fetcher, pepsico_fetcher,
                                  schneiderelectric_fetcher, spglobal_careers_fetcher])
def test_jibe_transport_pause_is_bounded(board, monkeypatch):
    get = Mock(side_effect=requests.Timeout("timed out"))
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(board.time, "sleep", lambda _: None)
    monkeypatch.setattr(_jibe_outage, "monotonic", lambda: 5)
    fetch = _jibe_outage.pause_after_outage(board.RateLimitError)(board.fetch_jobs.__wrapped__)
    with pytest.raises(board.RateLimitError, match="timed out"):
        fetch("software engineer", "India")
    with pytest.raises(board.RateLimitError, match="paused"):
        fetch("python", "India")
    assert get.call_count == 3
    monkeypatch.setattr(_jibe_outage, "monotonic", lambda: 126)
    with pytest.raises(board.RateLimitError, match="timed out"):
        fetch("python", "India")
    assert get.call_count == 6


def test_jibe_does_not_pause_on_keyword_specific_errors():
    fetch = Mock(side_effect=ValueError("malformed response"))
    guarded = _jibe_outage.pause_after_outage(ValueError)(fetch)
    for keyword in ("abc", "def"):
        with pytest.raises(ValueError):
            guarded(keyword)
    assert fetch.call_count == 2
