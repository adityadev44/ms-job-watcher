"""One bounded search retry per throttled Workday board per scan."""
from functools import wraps
import time


def pause_search(request, error):
    blocked = False

    @wraps(request)
    def wrapped(method, url, *, timeout, **kwargs):
        nonlocal blocked
        if method != "POST":
            return request(method, url, timeout=timeout, **kwargs)
        if blocked:
            raise error("Workday HTTP 429, search paused for this scan")
        try:
            return request(method, url, timeout=timeout, **kwargs)
        except error as exc:
            if "HTTP 429" not in str(exc):
                raise
            blocked = True
            hint = getattr(exc, "retry_after", "")
            if hint and (not hint.isdecimal() or int(hint) > 60):
                raise
            time.sleep(max(20, int(hint or 0)))
        blocked = False
        try:
            return request(method, url, timeout=timeout, **kwargs)
        except error as exc:
            blocked = "HTTP 429" in str(exc)
            raise

    return wrapped
