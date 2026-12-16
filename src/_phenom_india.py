"""Read paginated India job results published on Phenom careers pages."""
import json
import re
import time
from functools import lru_cache
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import text


class IndiaCareers:
    def __init__(self, url, params=None):
        self.url = url
        self.params = params or {}
        self.error = None
        self.incomplete = None
        parts = urlsplit(url)
        self.job_base = f"{parts.scheme}://{parts.netloc}/global/en/job"

    @lru_cache(maxsize=2)
    def page(self, offset, timeout):
        response = get(self.url, timeout, params={**self.params, "from": offset})
        marker = re.search(r"phApp\.ddo\s*=\s*", response.text)
        if not marker:
            raise RateLimitError("Phenom search data missing")
        try:
            payload = json.JSONDecoder().raw_decode(response.text[marker.end():])[0]
            search = payload["eagerLoadRefineSearch"]
            rows, total = search["data"]["jobs"], search["totalHits"]
            if not isinstance(rows, list) or not isinstance(total, int):
                raise ValueError("Invalid jobs or total")
            if not rows and offset < total:
                raise ValueError("Inventory ended before advertised total")
            return rows, total
        except (KeyError, TypeError, ValueError) as exc:
            raise RateLimitError(f"Invalid Phenom search data: {exc}") from exc

    def fetch_jobs(self, keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        # Build the India inventory once so public offsets are over India rows.
        if self.error:
            raise self.error
        try:
            page = self.inventory(timeout)[start:start + num]
            if not page and self.incomplete:
                raise RateLimitError(self.incomplete)
            return page
        except (RateLimitError, KeyError, TypeError, ValueError) as exc:
            self.error = RateLimitError(f"India careers inventory failed: {exc}")
            raise self.error from exc

    @lru_cache(maxsize=2)
    def inventory(self, timeout):
        jobs, seen = [], set()
        offset = 0
        recovery_offsets = iter((1, 3, 7))
        while offset < 1500:
            rows, total = self.page(offset, timeout)
            for row in rows:
                identifier = row["jobSeqNo"]
                if identifier in seen:
                    continue
                seen.add(identifier)
                if row.get("country") != "India":
                    continue
                place = row.get("cityStateCountry") or row.get("location") or "India"
                if not re.search(r"\bindia\b", place, re.I):
                    place += ", India"
                jobs.append({
                    "id": str(row.get("jobId") or identifier), "title": row["title"],
                    "location": place, "application_url": f"{self.job_base}/{identifier}",
                    "posting_date": (row.get("postedDate") or "")[:10],
                })
            offset += len(rows)
            if len(seen) >= total:
                return jobs
            if offset >= total:
                offset = next(recovery_offsets, None)
                if offset is None:
                    message = f"Phenom returned {len(seen)} unique postings of {total}"
                    if jobs and len(seen) >= total * 0.95:
                        self.incomplete = message
                        print(f"[warn] {message}")
                        return jobs
                    raise RateLimitError(message)
            time.sleep(0.1)
        raise RateLimitError("Phenom pagination exceeded safety limit")

    def fetch_job_description(self, application_url, timeout=20):
        page = get(application_url, timeout).text
        # Some Phenom job pages publish the description only in jobDetail.
        marker = re.search(r"phApp\.ddo\s*=\s*", page)
        if marker:
            try:
                payload = json.JSONDecoder().raw_decode(page[marker.end():])[0]
                job = payload["jobDetail"]["data"]["job"]
                if job["jobSeqNo"] == application_url.rstrip("/").rsplit("/", 1)[-1]:
                    if body := text(job.get("description")):
                        return body, (job.get("postedDate") or "")[:10]
            except (ValueError, KeyError, TypeError):
                pass
        soup = BeautifulSoup(page, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return text(data.get("description")), ""
        raise RateLimitError("JobPosting description missing")
