"""Read Paradox employer search results, accounting for shifting page boundaries."""
import json
import time
from urllib.parse import urljoin, urlsplit

from gcc_public_boards import Board, RateLimitError


class ParadoxIndia(Board):
    def fetch_jobs(self, *args, **kwargs):
        page = super().fetch_jobs(*args, **kwargs)
        if not page and self.shortfall:
            raise RateLimitError(self.shortfall)
        return page

    def load(self, timeout):
        self.shortfall = None
        jobs, seen, overlaps = {}, set(), set()
        expected = None
        for number in range(1, 101):
            try:
                state = self.read_page(number, timeout)
            except RateLimitError as exc:
                if not jobs:
                    raise
                self.shortfall = str(exc)
                break
            total = state["totalJob"]
            if type(total) is not int or total < 0:
                raise RateLimitError("Invalid Paradox count")
            if expected is None:
                expected = total
            elif total != expected:
                self.shortfall = f"Paradox count changed from {expected} to {total}"
            before = len(seen)
            self.collect(state, jobs, seen)
            if len(seen) - before < len(state["jobs"]):
                overlaps.update((max(1, number - 1), number))
            if len(seen) >= expected or number * 10 >= expected or not state["jobs"]:
                break
        if len(seen) < expected and not self.shortfall:
            for number in sorted(overlaps)[:6]:
                time.sleep(0.5)
                try:
                    state = self.read_page(number, timeout, alternate=True)
                except RateLimitError:
                    break
                if state["totalJob"] != expected:
                    self.shortfall = "Paradox count changed during recovery"
                    break
                self.collect(state, jobs, seen)
                if len(seen) >= expected:
                    break
        if len(seen) != expected:
            self.shortfall = f"Paradox returned {len(seen)} unique postings of {expected}"
        if not jobs:
            raise RateLimitError(self.shortfall or "No verified external India jobs")
        return list(jobs.values())

    def read_page(self, number, timeout, alternate=False):
        # Recheck overlapping boundaries with the equivalent country-only page.
        for attempt in ((1, 0) if alternate else (0, 1)):
            try:
                response = self.get_page(number, timeout, attempt)
            except RateLimitError as exc:
                # A failed GET has already had transport retries. Only try
                # the second country query for a transient page interruption.
                if (attempt != int(alternate) or not any(token in str(exc).lower()
                        for token in ("timed out", "timeout", "502 server", "503 server", "504 server"))):
                    raise
                time.sleep(5)
                continue
            _, marker, payload = response.text.partition("window.__PRELOAD_STATE__ = ")
            if marker:
                try:
                    state = json.JSONDecoder().raw_decode(payload.lstrip())[0]["jobSearch"]
                except (ValueError, KeyError, TypeError):
                    if attempt != int(alternate):
                        raise RateLimitError("Malformed Paradox search page")
                    time.sleep(2)
                    continue
                params = state.get("params", {})
                # A location-name search is a different inventory (109 vs 83
                # for Stryker), so never splice it into country pagination.
                # Both employers occasionally serve scoped zero placeholders.
                if (params.get("filter", {}).get("country") == ["India"]
                        and params.get("page_number") == number
                        and isinstance(state["jobs"], list) and state["jobs"]
                        and type(state["totalJob"]) is int and state["totalJob"] > 0):
                    return state
            if attempt == int(alternate):
                time.sleep(2)
        raise RateLimitError("Missing Paradox results")

    def collect(self, state, jobs, seen):
        for row in state["jobs"]:
            key = row[self.identifier]
            url = urljoin(self.base + "/", row["originalURL"])
            if (not key or urlsplit(url).netloc != urlsplit(self.base).netloc
                    or not url.startswith(self.base + "/") or not url.endswith("/job/" + key)):
                raise RateLimitError("Invalid Paradox posting identity")
            seen.add(key)
            places = [", ".join(filter(None, (loc.get("city"), loc.get("state"), "India")))
                      for loc in row["locations"] if loc.get("countryAbbr") == "IN"]
            if not places or str(row.get("isInternal")).lower() == "true":
                continue
            jobs[key] = dict(id=key, title=row["title"], location="; ".join(places),
                             posting_date="", application_url=url)
