"""Rapid7 India vacancies from the employer's public careers site."""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, Workday, get, text

_BASE = "https://careers.rapid7.com"


class Rapid7Board(Board):
    def __init__(self):
        super().__init__()
        self.workday = Workday("mymoose.wd1.myworkdayjobs.com", "mymoose", "careers")

    def load(self, timeout):
        try:
            return self._careers(timeout)
        except RateLimitError:
            return self.workday.load(timeout)

    def _careers(self, timeout):
        jobs, seen = [], set()
        for page in range(1, 51):
            soup = BeautifulSoup(get(_BASE + "/jobs/search", timeout, params={
                "country_codes[]": "IN", "page": page,
            }).text, "html.parser")
            facet = soup.select_one('li[data-filter="country_code"][data-value="india"]')
            if not facet:
                raise RateLimitError("Rapid7 India count unavailable")
            total = int(facet["data-count"])
            rows = soup.select("tr[data-job-url]")
            for row in rows:
                places = [li.get_text(strip=True) for li in row.select('li[id^="location_"]')
                          if li.get_text(strip=True).endswith(", India")]
                url = urljoin(_BASE, row["data-job-url"])
                if not places or not url.startswith(_BASE + "/jobs/"):
                    raise RateLimitError("Unexpected Rapid7 search result")
                key = row.select_one(".job-search-results-requisition-identifiers").get_text(strip=True)
                if not re.fullmatch(r"R\d+", key) or key in seen:
                    raise RateLimitError("Missing or duplicate Rapid7 requisition")
                seen.add(key)
                jobs.append({"id": key, "title": row.select_one(".job-search-results-title").get_text(strip=True),
                             "location": "; ".join(places), "application_url": url, "posting_date": ""})
            if len(jobs) == total:
                return jobs
            if not rows or len(jobs) > total:
                break
        raise RateLimitError("Incomplete Rapid7 India inventory")


    def fetch_job_description(self, application_url, timeout=20):
        if application_url.startswith(self.workday.base + "/"):
            return self.workday.fetch_job_description(application_url, timeout)
        detail = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in detail.select('script[type="application/ld+json"]'):
            data = json.loads(script.get_text())
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                if description := text(data.get("description")):
                    return description, (data.get("datePosted") or "")[:10]
        raise RateLimitError("Rapid7 job description unavailable")


_board = Rapid7Board()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
