"""Applied Materials's public India careers board and its JobPosting details."""
import json
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, india_location, text

_HOST = "https://jobs.appliedmaterials.com"
_SEARCH = _HOST + "/location/india-jobs/95/1269750/2"


class AppliedMaterialsBoard(Board):
    def load(self, timeout):
        jobs = []
        seen = set()
        page = 1
        total = None
        while total is None or len(seen) < total:
            soup = BeautifulSoup(get(_SEARCH + (f"/{page}" if page > 1 else ""), timeout).text, "html.parser")
            results = soup.select_one("[data-total-job-results][data-current-page]")
            if not results or int(results["data-current-page"]) != page:
                raise RateLimitError("Applied Materials did not return the requested search page")
            reported_total = int(results["data-total-job-results"])
            if total is not None and reported_total != total:
                raise RateLimitError("Applied Materials inventory changed during pagination")
            total = reported_total
            rows = soup.select("#search-results li.search-results-list__item")
            if not rows and total:
                raise RateLimitError("Applied Materials returned an incomplete inventory")
            for row in rows:
                link = row.select_one("a.search-results-list__job-link")
                title = row.select_one(".search-results-list__job-title")
                location = row.select_one(".job-location")
                if not all((link, title, location)):
                    raise RateLimitError("Incomplete Applied Materials job listing")
                job_id = link["data-job-id"]
                url = urljoin(_HOST, link["href"])
                if job_id in seen or urlsplit(url).netloc != "jobs.appliedmaterials.com":
                    raise RateLimitError("Unexpected Applied Materials listing identity")
                seen.add(job_id)
                place = india_location(location.get_text(" ", strip=True) + ", India")
                if place:
                    jobs.append({"id": job_id, "title": title.get_text(" ", strip=True),
                                 "location": place, "application_url": url, "posting_date": ""})
            page += 1
        if len(seen) != total:
            raise RateLimitError("Applied Materials inventory disagrees with advertised count")
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                description = text(data.get("description"))
                return description, (data.get("datePosted") or "")[:10]
        raise RateLimitError("Applied Materials detail lacks JobPosting data")


_board = AppliedMaterialsBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
