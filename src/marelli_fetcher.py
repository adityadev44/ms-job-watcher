"""Marelli India jobs from its SuccessFactors tile search."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, target_offices

_BASE = "https://jobs.marelli.com"


class MarelliBoard(Board):
    def load(self, timeout):
        jobs, seen, offset = [], set(), 0
        while offset < 1000:
            page = get(f"{_BASE}/search/", timeout, params={
                "q": "", "locationsearch": "India", "startrow": offset}).text
            soup = BeautifulSoup(page, "html.parser")
            count = re.search(r'jobRecordsFound:\s*parseInt\("(\d+)"\)', page)
            if not count:
                if not offset and soup.select_one(".noresults-message, #noresults"):
                    return jobs
                raise RateLimitError("Marelli search total missing")
            tiles = soup.select("li.job-tile")
            for tile in tiles:
                path = tile["data-url"]
                job_id = path.rstrip("/").rsplit("/", 1)[-1]
                if not path.startswith("/job/") or not job_id.isdigit():
                    raise RateLimitError("Invalid Marelli vacancy link")
                if job_id in seen:
                    continue
                seen.add(job_id)
                place = tile.select_one('[id$="-section-location-value"]').get_text(" ", strip=True)
                if not re.search(r",\s*IN(?:,|$)|\bIndia\b", place):
                    continue
                jobs.append({
                    "id": job_id, "title": tile.select_one("a.jobTitle-link").get_text(" ", strip=True),
                    "location": target_offices(re.sub(r",\s*IN(?=,|$)", ", India", place)),
                    "application_url": urljoin(_BASE, path), "posting_date": ""})
            total = int(count[1])
            offset += len(tiles)
            if len(seen) >= total:
                return jobs
            if not tiles or offset >= total:
                break
        raise RateLimitError(f"Marelli returned {len(seen)} unique postings before its total")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        body = soup.select_one('[itemprop="description"]')
        if not body or not body.get_text(strip=True):
            raise RateLimitError("Marelli job description missing")
        return body.get_text(" ", strip=True), ""


_board = MarelliBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
