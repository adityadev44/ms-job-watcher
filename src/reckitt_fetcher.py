"""reckitt's public India careers search."""
import re
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, RepeatedPosting, get, reread

_BASE = "https://careers.reckitt.com"


class ReckittBoard(Board):
    def load(self, timeout):
        return reread(lambda: self._read(timeout))

    def _read(self, timeout):
        jobs, seen = [], set()
        offset = 0
        while offset < 1000:
            soup = BeautifulSoup(get(_BASE + "/search/", timeout,
                                     params={"locationsearch": "India", "startrow": offset}).text,
                                 "html.parser")
            label = soup.select_one(".paginationLabel")
            count = re.search(r"\bof\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None
            rows = soup.select("tr.data-row")
            if not count and not rows and soup.select_one(".noresults"):
                return jobs
            if not count or not rows:
                raise RateLimitError("reckitt India search inventory missing")
            total = int(count[1].replace(",", ""))
            for row in rows:
                link = row.select_one("a.jobTitle-link")
                path = link["href"]
                identifier = path.rstrip("/").rsplit("/", 1)[-1]
                if not path.startswith("/job/") or not identifier.isdigit():
                    raise RateLimitError("Invalid reckitt vacancy")
                if identifier in seen:
                    raise RepeatedPosting("Repeated reckitt vacancy")
                seen.add(identifier)
                place = row.select_one("td.colLocation").get_text(" ", strip=True)
                if not re.search(r"\bIndia\b|,\s*IN(?:,|$)", place, re.I):
                    continue
                if not re.search(r"\bIndia\b", place, re.I):
                    place = re.sub(r",\s*IN(?=,|$)", ", India", place)
                posted = row.select_one("td.colDate").get_text(" ", strip=True)
                jobs.append({"id": identifier, "title": link.get_text(" ", strip=True),
                             "location": place, "application_url": urljoin(_BASE, path),
                             "posting_date": datetime.strptime(posted, "%d %b %Y").date().isoformat()})
            offset += len(rows)
            if offset >= total:
                return jobs
        raise RateLimitError("reckitt pagination exceeded limit")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one(".jobdescription")
        if not detail or not (body := detail.get_text(" ", strip=True)):
            raise RateLimitError("reckitt description missing")
        return body, ""


_board = ReckittBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
