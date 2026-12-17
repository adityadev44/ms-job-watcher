from types import SimpleNamespace

import pytest
import kyndryl_fetcher as k


def test_avature_identity_and_incomplete_inventory(monkeypatch):
    monkeypatch.setattr(k, "_jobs", {})
    monkeypatch.setattr(k, "_keys", {})
    monkeypatch.setattr(k, "_loaded", False)
    monkeypatch.setattr(k, "_error", None)
    values = {"req": "R-123", "name": "Engineer", "postedDate": "2026-12-15",
              "schemaField_3_146_3": "Bangalore, India"}
    row = {"fields": {name: {"stringValue": value} for name, value in values.items()}, "id": 500}
    url = k._DETAIL + "Engineer/500"
    data = dict(results=[row], isFiltered=True, links=[{"detailPage": url}])

    def load(timeout):
        k._collect(data)
        k._collect(data)
        raise k.RateLimitError("timeout")

    monkeypatch.setattr(k, "_load", load)
    job, = k.fetch_jobs("", "")
    assert job["id"] == "R-123"
    with pytest.raises(k.RateLimitError):
        k.fetch_jobs("", "", start=1)
    with pytest.raises(k.RateLimitError):
        k._collect(dict(data, isFiltered=False))
    response = SimpleNamespace(content=b'<div>R-123</div><article class="description"><div class="article__content">Python</div></article>')
    monkeypatch.setattr(k, "get", lambda *args: response)
    assert k.fetch_job_description(url)[0] == "Python"
    response.content = response.content.replace(b"123", b"456")
    with pytest.raises(k.RateLimitError):
        k.fetch_job_description(url)


def test_loop_retry_uses_fresh_thread(monkeypatch):
    import threading
    threads = []
    monkeypatch.setattr(k, "_loaded", False)
    monkeypatch.setattr(k, "_jobs", {})
    monkeypatch.setattr(k, "_error", None)

    def load(timeout):
        threads.append(threading.current_thread())
        if len(threads) == 1:
            raise RuntimeError("This event loop is already running")
        k._jobs["R-1"] = {"id": "R-1"}

    monkeypatch.setattr(k, "_load", load)
    assert k.fetch_jobs("", "") == [{"id": "R-1"}]
    assert len(threads) == 2 and threads[0] is not threads[1]
