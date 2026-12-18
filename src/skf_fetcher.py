"""skf's public India careers search."""
import re
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://career.skf.com"


class SKFBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        expected = None
        recovery = []
        for _ in range(100):
            retry = expected is not None and offset >= expected
            if retry and not recovery:
                break
            start = recovery.pop(0) if retry else offset
            soup = BeautifulSoup(get(_BASE + "/search/", timeout,
                                     params={"locationsearch": "India", "startrow": start}).text,
                                 "html.parser")
            label = soup.select_one(".paginationLabel")
            count = re.search(r"\bof\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None
            rows = soup.select("tr.data-row")
            if not offset and not count and not rows and soup.select_one(".noresults"):
                return jobs
            if not count or not rows:
                raise RateLimitError("skf India search inventory missing")
            total = int(count[1].replace(",", ""))
            if expected is None:
                expected = total
            if expected != total:
                raise RateLimitError("SKF total changed during pagination")
            for row in rows:
                link = row.select_one("a.jobTitle-link")
                path = link["href"]
                identifier = path.rstrip("/").rsplit("/", 1)[-1]
                if not path.startswith("/job/") or not identifier.isdigit():
                    raise RateLimitError("Invalid or repeated skf vacancy")
                if identifier in seen:
                    if not retry and offset and len(recovery) < 4:
                        shifted = max(1, offset - len(rows) // 2)
                        if shifted not in recovery:
                            recovery.append(shifted)
                    continue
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
            if not retry:
                offset += len(rows)
            if len(seen) == total:
                return jobs
        raise RateLimitError("SKF unique vacancies did not reconcile")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one(".jobdescription")
        if not detail or not (body := detail.get_text(" ", strip=True)):
            raise RateLimitError("skf description missing")
        return body, ""


_board = SKFBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
