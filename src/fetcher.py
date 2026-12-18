"""Fetches live Microsoft job listings from the Eightfold PCSX search API."""

from __future__ import annotations

import html as html_mod
import json
import re
import time
import warnings
from datetime import datetime, timezone
from typing import Any

import requests

from retry_delay import retry_delay


class RateLimitError(Exception):
    """Raised when the API returns 429 and all retry attempts are exhausted."""

SEARCH_URL = "https://apply.careers.microsoft.com/api/pcsx/search"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

_BASE_JOB_URL = "https://apply.careers.microsoft.com"
_DETAIL_BASE = "https://apply.careers.microsoft.com/api/apply/v2/jobs"


def _parse_position(raw: dict[str, Any]) -> dict[str, str]:
    """Convert a single raw API position object into a clean job dict."""
    job_id = str(raw.get("displayJobId", raw.get("id", "")))
    title = raw.get("name", "")
    locations = raw.get("locations") or []
    location = "; ".join(locations) if locations else ""
    posted_ts = raw.get("postedTs")
    if posted_ts:
        posting_date = datetime.fromtimestamp(posted_ts, tz=timezone.utc).strftime(
            "%Y-%m-%d"
        )
    else:
        posting_date = ""
    position_url = raw.get("positionUrl", "")
    application_url = f"{_BASE_JOB_URL}{position_url}?domain=microsoft.com"
    return {
        "id": job_id,
        "title": title,
        "location": location,
        "posting_date": posting_date,
        "application_url": application_url,
    }


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = 20,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict[str, str]]:
    """Return one page of Microsoft job listings matching keyword and location.

    Each item has: id, title, location, posting_date, application_url.

    Parameters
    ----------
    num      : results requested per page (API caps at ~10 when location is set)
    start    : zero-based offset for pagination
    sort_by  : passed as ``sortBy`` to the API; ``"date"`` works when no
               location is given (returns newest-first); with a location the
               API overrides to distance sort — callers should sort locally.
    """
    params = {
        "domain": "microsoft.com",
        "q": keyword,
        "start": start,
        "num": num,
        "sortBy": sort_by,
    }
    if location:
        params["location"] = location
    _MAX_ATTEMPTS = 3
    for attempt in range(_MAX_ATTEMPTS):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # suppress SSL hostname-mismatch warnings
                response = requests.get(
                    SEARCH_URL, headers=_HEADERS, params=params, timeout=timeout, verify=False
                )
        except requests.exceptions.RequestException as exc:
            if attempt < _MAX_ATTEMPTS - 1:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Request failed after {_MAX_ATTEMPTS} attempts") from exc

        if response.status_code == 429:
            if attempt < _MAX_ATTEMPTS - 1:
                delay = retry_delay(response, attempt)
                if delay is None:
                    raise RateLimitError("HTTP 429 requested a pause exceeding 90 seconds")
                time.sleep(delay)
                continue
            raise RateLimitError(f"Rate-limited after {_MAX_ATTEMPTS} attempts")

        response.raise_for_status()
        raw_data = response.json()
        positions = raw_data.get("data", {}).get("positions") or []
        return [_parse_position(p) for p in positions]

    raise RateLimitError(f"Rate-limited after {_MAX_ATTEMPTS} attempts")


def fetch_job_description(application_url: str, timeout: int = 20) -> str:
    """Return the Microsoft job description as normalized plain text."""
    job_id = application_url.split("/careers/job/")[1].split("?")[0]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        response = requests.get(
            f"{_DETAIL_BASE}/{job_id}",
            headers=_HEADERS,
            params={"domain": "microsoft.com"},
            timeout=timeout,
            verify=False,
        )
    try:
        response.raise_for_status()
    except requests.HTTPError:
        if response.status_code not in (429, 500, 502, 503, 504):
            raise
        try:
            return _published_description(job_id, timeout)
        except (requests.RequestException, ValueError) as exc:
            raise RateLimitError(f"HTTP {response.status_code}, Microsoft page unavailable: {exc}") from exc
    raw = response.json().get("job_description", "")
    return _plain_text(raw) if raw else _published_description(job_id, timeout)


def _published_description(job_id, timeout):
    """Only accept the public Microsoft posting corresponding to this detail ID."""
    from bs4 import BeautifulSoup

    if not job_id.isdecimal():
        raise ValueError("Invalid Microsoft position ID")
    url = f"{_BASE_JOB_URL}/careers/job/{job_id}?domain=microsoft.com"
    page = requests.get(url, timeout=timeout)
    page.raise_for_status()
    for script in BeautifulSoup(page.text, "html.parser").select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("@type") != "JobPosting" or data.get("url") != url:
            continue
        employer = data.get("hiringOrganization")
        raw = data.get("description")
        if (isinstance(employer, dict) and employer.get("name") == "Microsoft"
                and isinstance(raw, str) and _plain_text(raw)):
            return _plain_text(raw)
    raise ValueError("No matching Microsoft JobPosting")


def _plain_text(raw):
    text = re.sub(r"<[^>]+>", " ", raw)
    return " ".join(html_mod.unescape(text).split())


class PartialIndiaInventory(RateLimitError):
    """A throttle interrupted an otherwise validated Microsoft inventory."""

    def __init__(self, jobs, total):
        super().__init__(f"Microsoft HTTP 429 after {len(jobs)} of {total} India positions")
        self.jobs = list(jobs.values())


def microsoft_india_inventory(cap, delay):
    """Replace keyword searches only after reconciling a stable India count."""
    with requests.Session() as session:
        return _india_pages(session, cap, delay)


def _india_pages(session, cap, delay):
    jobs = {}
    total = None
    throttles = 0
    # India uses distance sorting. Equal-ranked rows move between adjacent
    # pages. Re-read offset boundaries only if the first pass is incomplete.
    for shift in (0, 5):
        if shift and (total is None or total <= 10):
            break
        offset = shift
        while total is None or offset < total:
            if offset:
                time.sleep(max(delay, 4 if throttles else 2))
            while True:
                response = session.get(SEARCH_URL, headers=_HEADERS, params={
                    "domain": "microsoft.com", "location": "India", "num": 10,
                    "start": offset, "q": "",
                }, timeout=20)
                if response.status_code != 429:
                    break
                # Bound the total backoff across all pages. A successful
                # offset must not reset the retry budget on every request.
                pause = retry_delay(response, throttles)
                throttles += 1
                if pause is None or throttles > 4:
                    if jobs:
                        raise PartialIndiaInventory(jobs, total)
                    raise RateLimitError("Microsoft HTTP 429, India search paused")
                time.sleep(pause)
            response.raise_for_status()
            data = response.json()["data"]
            if total is None:
                total = data["count"]
                if type(total) is not int or not 0 < total <= cap:
                    return None
            rows = data["positions"]
            if data["count"] != total or not rows:
                return None
            for row in rows:
                job = _parse_position(row)
                key = job["id"]
                if (not key or key == "None" or not job["title"]
                        or not re.search(r"\bindia\b", job["location"], re.I)
                        or not (row.get("positionUrl") or "").startswith("/careers/job/")):
                    return None
                if key in jobs and jobs[key]["application_url"] != job["application_url"]:
                    return None
                jobs[key] = job
            offset += len(rows)
            if len(jobs) == total:
                return list(jobs.values())
            if len(jobs) > total:
                return None
    return None
