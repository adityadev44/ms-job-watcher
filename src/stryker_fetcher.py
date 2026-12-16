"""Stryker's official India careers list and JobPosting details."""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, text

_BASE = "https://careers.stryker.com"


class StrykerBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        params = {"filter[country][0]": "India", "lang": "en"}
        for page in range(1, 41):
            soup = BeautifulSoup(get(_BASE + "/jobs", timeout,
                                     params={**params, "page_number": page}).text, "html.parser")
            rows = soup.select("li.results-list__item")
            if not rows:
                raise RateLimitError("Stryker India job results missing")
            before = len(seen)
            for row in rows:
                link = row.select_one("a.results-list__item-title--link")
                loc = row.select_one(".results-list__item-street--label")
                place = loc.get_text(" ", strip=True) if loc else ""
                path = link["href"] if link else ""
                if not re.search(r"\bIndia\b", place) or not path.startswith("/") or path.startswith("//"):
                    raise RateLimitError("Invalid Stryker India vacancy")
                job_id = path.rsplit("/", 1)[-1]
                if job_id in seen:
                    continue
                seen.add(job_id)
                jobs.append({"id": job_id, "title": link.get_text(" ", strip=True),
                             "location": place, "posting_date": "",
                             "application_url": urljoin(_BASE, path)})
            if len(seen) == before:
                raise RateLimitError("Stryker repeated an entire page")
            if not soup.select_one('a[aria-label="Next Page"]'):
                return jobs
        raise RateLimitError("Stryker pagination limit exceeded")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return text(data.get("description")), (data.get("datePosted") or "")[:10]
        raise RateLimitError("Stryker job description missing")


_board = StrykerBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
