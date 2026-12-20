"""Process-wide cap on concurrent Workday requests.

Workday's public CXS endpoints rate-limit by client IP across tenants. With
~120 Workday boards and up to 20 watcher threads, bursts from one GitHub
runner produce HTTP 429s on whole groups of unrelated tenants (30+ in a bad
scan). Gating every request to *.myworkdayjobs.com through one semaphore keeps
the shared-IP request rate bounded without touching each fetcher.

Browser-based fetchers run in subprocesses and are unaffected.
"""
from __future__ import annotations

import os
import threading
from urllib.parse import urlparse

import requests

_DEFAULT_LIMIT = 3
_installed = False


def _is_workday(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host.endswith(".myworkdayjobs.com") or host.endswith(".myworkdaysite.com")


def install(limit: int | None = None) -> None:
    """Wrap requests.Session.request once; later calls are no-ops."""
    global _installed
    if _installed:
        return
    if limit is None:
        try:
            limit = int(os.getenv("WORKDAY_MAX_CONCURRENT", _DEFAULT_LIMIT))
        except ValueError:
            limit = _DEFAULT_LIMIT
    if limit < 1:
        return
    gate = threading.BoundedSemaphore(limit)
    original = requests.Session.request

    def request(self, method, url, *args, **kwargs):
        if not _is_workday(str(url)):
            return original(self, method, url, *args, **kwargs)
        with gate:
            return original(self, method, url, *args, **kwargs)

    request.__wrapped__ = original
    requests.Session.request = request
    _installed = True
