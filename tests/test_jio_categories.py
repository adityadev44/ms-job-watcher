from unittest.mock import Mock

import pytest

import jioplatforms_fetcher as jio


@pytest.mark.parametrize("success", [True, False])
def test_category_failure_persists_after_partial_results(monkeypatch, success):
    monkeypatch.setattr(jio, "_jobs_cache", [])
    monkeypatch.setattr(jio, "_category_errors", [])
    monkeypatch.setattr(jio, "_cache_filled", False)
    row = {"id": "123"}
    error = jio.RateLimitError("incomplete")
    scrape = Mock(side_effect=[error, [row] if success else error])
    monkeypatch.setattr(jio, "_scrape_category", scrape)
    if success:
        assert jio.fetch_jobs("", "") == [row]
    for keyword in ["engineering", "software"]:
        with pytest.raises(jio.RateLimitError, match="category incomplete"):
            jio.fetch_jobs(keyword, "", start=int(success))
    assert scrape.call_count == 2
