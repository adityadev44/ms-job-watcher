"""MannHummel's public India careers search."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://careers.mann-hummel.com"


class MannHummelBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        while offset < 1000:
            soup = BeautifulSoup(get(_BASE + "/search/", timeout,
                                     params={"locale": "en_US", "locationsearch": "India", "startrow": offset}).text,
                                 "html.parser")
            label = soup.select_one("#tile-search-results-label")
            count = re.search(r"\bof\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None
            rows = soup.select("li.job-tile")
            if not count and not rows and soup.select_one(".noresults"):
                return jobs
            if not count or not rows:
                raise RateLimitError("MannHummel India search inventory missing")
            total = int(count[1].replace(",", ""))
            for row in rows:
                link = row.select_one("a.jobTitle-link")
                path = link["href"]
                identifier = path.rstrip("/").rsplit("/", 1)[-1]
                if not path.startswith("/job/") or not identifier.isdigit() or identifier in seen:
                    raise RateLimitError("Invalid or repeated MannHummel vacancy")
                seen.add(identifier)
                if row.select_one(".country div").get_text(strip=True) != "IN":
                    continue
                city = row.select_one("[id$=desktop-section-city-value]")
                place = city.get_text(strip=True) if city else ""
                if not place and link.get_text(strip=True).endswith(" - Pune"):
                    place = "Pune"
                jobs.append({"id": identifier, "title": link.get_text(" ", strip=True),
                             "location": (place + ", India") if place else "India", "application_url": urljoin(_BASE, path),
                             "posting_date": ""})
            offset += len(rows)
            if offset >= total:
                return jobs
        raise RateLimitError("MannHummel pagination exceeded limit")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one(".jobdescription")
        if not detail or not (body := detail.get_text(" ", strip=True)):
            raise RateLimitError("MannHummel description missing")
        return body, ""


_board = MannHummelBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
