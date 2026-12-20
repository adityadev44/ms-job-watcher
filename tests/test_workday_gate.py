import threading
import time
from unittest.mock import patch

import requests

import _workday_gate


def test_gate_caps_concurrent_workday_requests_only(monkeypatch):
    active = {"wd": 0, "peak": 0, "other": 0, "other_peak": 0}
    lock = threading.Lock()

    def fake_request(self, method, url, *args, **kwargs):
        key = "wd" if "myworkdayjobs" in url else "other"
        with lock:
            active[key] += 1
            peak = "peak" if key == "wd" else "other_peak"
            active[peak] = max(active[peak], active[key])
        time.sleep(0.02)
        with lock:
            active[key] -= 1
        return key

    monkeypatch.setattr(requests.Session, "request", fake_request)
    monkeypatch.setattr(_workday_gate, "_installed", False)
    _workday_gate.install(limit=2)
    session = requests.Session()
    urls = ["https://acme.wd3.myworkdayjobs.com/wday/cxs/a/b/jobs"] * 10 + ["https://example.com/api"] * 10
    threads = [threading.Thread(target=session.request, args=("POST", u)) for u in urls]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["peak"] == 2
    assert active["other_peak"] > 2

    _workday_gate.install(limit=1)  # second install is a no-op
    assert requests.Session.request.__wrapped__ is fake_request
