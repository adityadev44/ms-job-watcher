import importlib
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.mark.parametrize("company", ["abinbev", "navi", "gramener", "zomato"])
def test_access_denial_is_sticky_and_not_retried(company, monkeypatch):
    module = importlib.import_module(company + "_fetcher")
    monkeypatch.setattr(module, "_cache_filled", False)
    monkeypatch.setattr(module, "_cache_error", None)
    get = Mock(return_value=Mock(status_code=403))
    monkeypatch.setattr(module.requests, "get", get)
    for keyword in ("Python", "Data"):
        with pytest.raises(module.RateLimitError, match="403"):
            module.fetch_jobs(keyword, "India")
    assert get.call_count == (2 if company == "navi" else 1)  # Navi also checks its official ATS once.
