from unittest.mock import Mock

import pytest

import aon_fetcher as aon
import zsassociates_fetcher as zs


def test_redirect_pauses_later_keywords(monkeypatch):
    monkeypatch.setattr(aon, "_redirect_until", 0)
    get = Mock(return_value=Mock(url="https://www.aon.com/en/about/careers?location=India"))
    monkeypatch.setattr(aon.requests, "get", get)
    for word in ("Python", "Engineer"):
        with pytest.raises(aon.RateLimitError, match="redirected"):
            aon.fetch_jobs(word, "India")
    get.assert_called_once()


def test_zs_maintenance(monkeypatch):
    page = Mock(text="<title>Application Maintenance | ZS</title>")
    page.json.side_effect = ValueError()
    monkeypatch.setattr(zs.requests, "get", Mock(return_value=page))
    with pytest.raises(zs.RateLimitError, match="maintenance"):
        zs._fetch_india_pool(10)


@pytest.mark.parametrize("board", [zs, aon])
def test_missing_jobs_is_not_zero(monkeypatch, board):
    page = Mock(url=board._SEARCH_URL)
    page.json.return_value = {}
    monkeypatch.setattr(board.requests, "get", Mock(return_value=page))
    with pytest.raises(board.RateLimitError, match="array missing"):
        board.fetch_jobs("Engineer", "India")
