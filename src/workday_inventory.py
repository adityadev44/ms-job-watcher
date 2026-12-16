"""Reuse the native adapter's India facet, IDs, dates and location parsing."""
import time


class WorkdayPage(list):
    def __init__(self, jobs, payload):
        super().__init__(jobs)
        if not isinstance(payload.get("jobPostings"), list):
            raise ValueError("Missing Workday jobPostings")
        self.total = payload.get("total")
        self.raw_count = len(payload["jobPostings"])


def complete_inventory(fetch, location, cap, delay):
    """Only replace keyword searches with a proven complete, bounded inventory."""
    rows = []
    ids = set()
    total = None
    while total is None or len(rows) < total:
        if rows:
            time.sleep(delay)
        page = fetch("", location, num=20, start=len(rows))
        if total is None:
            total = page.total
            if type(total) is not int or not 0 < total <= min(cap, 200):
                return None
        if not page or len(page) != page.raw_count:
            return None
        rows.extend(page)
        ids.update(job["id"] for job in page)
        if len(ids) != len(rows) or len(rows) > total:
            return None
    return rows
