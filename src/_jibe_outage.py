"""Avoid repeating exhausted Jibe transport retries for every keyword."""
from functools import wraps
from time import monotonic

import requests


def pause_after_outage(error):
    def decorate(fetch):
        retry_at = 0
        reason = ""

        @wraps(fetch)
        def guarded(*args, **kwargs):
            nonlocal retry_at, reason
            if monotonic() < retry_at:
                raise error(reason)
            try:
                return fetch(*args, **kwargs)
            except error as exc:
                cause = exc.__cause__
                if (isinstance(cause, (requests.Timeout, requests.ConnectionError))
                        or (isinstance(cause, requests.HTTPError)
                            and getattr(cause.response, "status_code", None) in (502, 503, 504))):
                    retry_at = monotonic() + 120
                    reason = f"Jibe search paused after transport retries: {exc}"
                raise

        return guarded
    return decorate
