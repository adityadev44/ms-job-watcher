"""Validate country search pagination across SuccessFactors employers."""
import re
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from gcc_public_boards import RateLimitError


def india_jobs(get, base, date_format, timeout, prefix="/job/"):
    jobs, seen = [], set()
    offset = 0
    expected = None
    recovery = []
    for _ in range(100):
        retry = expected is not None and offset >= expected
        if retry and not recovery:
            break
        start = recovery.pop(0) if retry else offset
        soup = BeautifulSoup(get(base + "/search/", timeout,
                                 params={"locationsearch": "India", "startrow": start}).text,
                             "html.parser")
        label = soup.select_one(".paginationLabel")
        count = re.search(r"\bof\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None
        rows = soup.select("tr.data-row")
        if not offset and not count and not rows and soup.select_one(".noresults"):
            return jobs
        if not count or not rows:
            raise RateLimitError("SuccessFactors India search inventory missing")
        total = int(count[1].replace(",", ""))
        if expected is None:
            expected = total
        if expected != total:
            raise RateLimitError("SuccessFactors total changed during pagination")
        for row in rows:
            link = row.select_one("a.jobTitle-link")
            path = link["href"]
            identifier = path.rstrip("/").rsplit("/", 1)[-1]
            if not path.startswith(prefix) or not identifier.isdigit():
                raise RateLimitError("Invalid or repeated SuccessFactors vacancy")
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
                         "location": place, "application_url": urljoin(base, path),
                         "posting_date": datetime.strptime(posted, date_format).date().isoformat()})
        if not retry:
            offset += len(rows)
        if len(seen) == total:
            return jobs
    raise RateLimitError("SuccessFactors unique vacancies did not reconcile")
