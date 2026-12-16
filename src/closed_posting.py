"""A board may still list an opening after it has stopped taking applications."""


class ClosedPosting(Exception):
    """The employer explicitly says a listed job is closed."""


def check_zwayam_closure(response):
    """Only the specific Zwayam closure response establishes expiry."""
    if response.status_code != 404:
        return
    try:
        data = response.json()
    except ValueError:
        return
    if isinstance(data, dict) and data.get("message") == "This job is no longer accepting applications.":
        raise ClosedPosting(data["message"])
