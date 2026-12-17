from unittest.mock import Mock
import pytest

import _workday_search_pause as pause
import equifax_fetcher
import prudential_fetcher
import sunlife_fetcher
import wolterskluwer_fetcher


@pytest.mark.parametrize("board", [equifax_fetcher, prudential_fetcher, sunlife_fetcher, wolterskluwer_fetcher])
def test_detail_throttle_reaches_matcher(monkeypatch, board):
    request = Mock(return_value=Mock(status_code=429, headers={}))
    monkeypatch.setattr(board.requests, "request", request)
    with pytest.raises(board.RateLimitError, match="HTTP 429"):
        board._request("GET", "test", timeout=10)
    request.assert_called_once()


def test_search_obeys_hint_and_stops_after_second_throttle(monkeypatch):
    exc = RuntimeError("HTTP 429")
    exc.retry_after = "35"
    sleep = Mock()
    monkeypatch.setattr(pause.time, "sleep", sleep)
    request = Mock(side_effect=exc)
    search = pause.pause_search(request, RuntimeError)
    for _ in range(3):
        with pytest.raises(RuntimeError, match="429"):
            search("POST", "test", timeout=10)
    sleep.assert_called_once_with(35)
    assert request.call_count == 2
