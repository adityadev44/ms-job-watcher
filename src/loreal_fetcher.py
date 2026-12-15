"""L'Oréal's public India careers board and its JobPosting details."""
import json
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, india_location, text

_HOST = "https://careers.loreal.com"
_SEARCH = _HOST + "/en/search-jobs/India/3456/2/1269750/22/79/50/2"


class LorealBoard(Board):
    def load(self, timeout):
        jobs = []
        seen = set()
        page = 1
        total = None
        while total is None or len(seen) < total:
            soup = BeautifulSoup(get(_SEARCH, timeout, params={"p": page}).text, "html.parser")
            results = soup.select_one("[data-total-job-results][data-current-page]")
            if not results or int(results["data-current-page"]) != page:
                raise RateLimitError("L'Oréal did not return the requested search page")
            reported_total = int(results["data-total-job-results"])
            if total is not None and reported_total != total:
                raise RateLimitError("L'Oréal inventory changed during pagination")
            total = reported_total
            rows = soup.select("#search-results-jobs li.search-results-list__item")
            if not rows and total:
                raise RateLimitError("L'Oréal returned an incomplete inventory")
            for row in rows:
                link = row.select_one("a.search-results-list__job-link")
                title = row.select_one(".search-results-list__job-title")
                location = row.select_one(".job-location")
                if not all((link, title, location)):
                    raise RateLimitError("Incomplete L'Oréal job listing")
                job_id = link["data-job-id"]
                url = urljoin(_HOST, link["href"])
                if job_id in seen or urlsplit(url).netloc != "careers.loreal.com":
                    raise RateLimitError("Unexpected L'Oréal listing identity")
                seen.add(job_id)
                place = india_location(location.get_text(" ", strip=True))
                if place:
                    jobs.append({"id": job_id, "title": title.get_text(" ", strip=True),
                                 "location": place, "application_url": url, "posting_date": ""})
            page += 1
        if len(seen) != total:
            raise RateLimitError("L'Oréal inventory disagrees with advertised count")
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                # The careers page appends a generic corporate AI charter after the role.
                description = text(data.get("description")).split("AI Charter: our pact", 1)[0].strip()
                return description, (data.get("datePosted") or "")[:10]
        raise RateLimitError("L'Oréal detail lacks JobPosting data")


_board = LorealBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
