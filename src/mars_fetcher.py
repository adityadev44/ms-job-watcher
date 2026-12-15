"""Mars India Phenom careers inventory and structured vacancy details."""
import json
import time
from functools import lru_cache
from html import unescape

import requests
from bs4 import BeautifulSoup

_BASE = "https://careers.mars.com/in/en"
_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}


class RateLimitError(Exception):
    """The public Mars careers source could not be read."""


def _html(url, timeout, **params):
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=timeout, headers=_HEADERS, params=params)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            if attempt == 2:
                raise RateLimitError(f"Mars careers request failed: {exc}") from exc
            time.sleep(2 ** attempt)


@lru_cache(maxsize=1)
def _inventory(timeout):
    offset = 0
    visited = set()
    jobs = []
    overlapping_offsets = iter((1, 11, 21))
    while offset < 500:
        html = _html(f"{_BASE}/search-results", timeout, **{"from": offset, "s": 1})
        try:
            raw = html.split("phApp.ddo =", 1)[1].lstrip()
            data = json.JSONDecoder().raw_decode(raw)[0]["eagerLoadRefineSearch"]
            rows = data["data"]["jobs"]
            total = data["totalHits"]
        except (IndexError, KeyError, ValueError, TypeError) as exc:
            raise RateLimitError("Mars careers inventory schema changed") from exc
        if not isinstance(rows, list) or not isinstance(total, int):
            raise RateLimitError("Mars careers inventory is invalid")
        if not rows and offset < total:
            raise RateLimitError("Mars careers inventory ended before the advertised total")
        for row in rows:
            job_id = row["reqId"]
            if job_id in visited:
                continue
            visited.add(job_id)
            if row.get("country") != "India":
                continue
            loc = ", ".join(dict.fromkeys(filter(None, [row.get("city"), row.get("state"), "India"])))
            jobs.append({
                "id": job_id, "title": row["title"], "location": loc,
                "posting_date": "",
                "application_url": f"{_BASE}/job/{row['jobSeqNo']}",
            })
        offset += len(rows)
        if len(visited) >= total:
            return jobs
        if offset >= total:
            # The board sometimes repeats a requisition at a page boundary.
            # Shift offsets to recover the missing row and verify the total.
            offset = next(overlapping_offsets, None)
            if offset is None:
                raise RateLimitError("Mars careers inventory did not reach its advertised total")
        time.sleep(0.15)
    raise RateLimitError("Mars careers inventory exceeded the pagination ceiling")


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return [job.copy() for job in _inventory(timeout)[start:start + num]]


def fetch_job_description(application_url, timeout=20):
    soup = BeautifulSoup(_html(application_url, timeout), "html.parser")
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            detail = json.loads(script.string or "")
        except ValueError:
            continue
        if isinstance(detail, dict) and detail.get("@type") == "JobPosting":
            description = BeautifulSoup(unescape(detail.get("description") or ""), "html.parser")
            return description.get_text(" ", strip=True), (detail.get("datePosted") or "")[:10]
    raise RateLimitError("Mars careers vacancy has no JobPosting data")
