"""Honor provider pauses without tying up a watcher indefinitely."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def retry_delay(response, attempt):
    hint = getattr(response, "headers", {}).get("Retry-After", "")
    delay = 10 * 2**attempt
    if isinstance(hint, str) and hint.strip():
        try:
            seconds = int(hint) if hint.strip().isdecimal() else (
                parsedate_to_datetime(hint) - datetime.now(timezone.utc)
            ).total_seconds()
            delay = max(delay, seconds)
        except (ValueError, TypeError, OverflowError):
            pass
    return delay if delay <= 90 else None
