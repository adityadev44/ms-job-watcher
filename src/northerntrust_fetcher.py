"""Fetches Northern Trust job listings via the Workday public REST API.

Northern Trust's ATS is Workday, hosted at ntrs.wd1.myworkdayjobs.com (tenant
"ntrs", site "northerntrust"). The public careers site at careers.northerntrust.com
redirects to https://ntrs.wd1.myworkdayjobs.com/northerntrust.

India is filtered server-side via the locationCountry facet WID
c4f78be1a8f14da0ab49ce1162348a5e — the same global "India" country reference ID
used by Workday across tenants (confirmed working for Wells Fargo, Fidelity,
Maersk, and now Northern Trust).

Max page size is 20 (limit=25+ returns HTTP 400). Pagination via offset.

Some India postings report locationsText as "2 Locations" when a job covers
multiple sites. Since the country facet has already guaranteed every result is
India, fetch_jobs appends ", India" when the string doesn't already mention it —
matcher.py's is_india_job() requires "india" in the location text (same fix as
Maersk's "2 Locations" case).
"""

from __future__ import annotations

import re
import time
import warnings
from datetime import date, timedelta

import requests

from workday_inventory import WorkdayPage
from bs4 import BeautifulSoup

_BASE_URL = "https://ntrs.wd1.myworkdayjobs.com"
_SEARCH_URL = f"{_BASE_URL}/wday/cxs/ntrs/northerntrust/jobs"
_JOB_BASE = f"{_BASE_URL}/northerntrust"
_DETAIL_BASE = f"{_BASE_URL}/wday/cxs/ntrs/northerntrust"
_PAGE_SIZE = 20

# India locationCountry WID — stable Workday GUID used across tenants.
# Verified 2026-06-26: returns 126 India results for an empty keyword search.
_INDIA_WID = "c4f78be1a8f14da0ab49ce1162348a5e"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json",
    "Referer": f"{_BASE_URL}/northerntrust",
}


class RateLimitError(Exception):
    """Raised on 429 / persistent connection failure from Workday."""


def _parse_posted_on(posted_on: str) -> str:
    """Convert Workday's relative date string to YYYY-MM-DD."""
    if not posted_on:
        return ""
    s = posted_on.strip().lower()
    today = date.today()

    if "today" in s:
        return today.strftime("%Y-%m-%d")
    if "yesterday" in s:
        return (today - timedelta(days=1)).strftime("%Y-%m-%d")
    if "30+" in s:
        return (today - timedelta(days=30)).strftime("%Y-%m-%d")

    m = re.search(r"(\d+)\s+day", s)
    if m:
        return (today - timedelta(days=int(m.group(1)))).strftime("%Y-%m-%d")
    m = re.search(r"(\d+)\s+week", s)
    if m:
        return (today - timedelta(weeks=int(m.group(1)))).strftime("%Y-%m-%d")
    m = re.search(r"(\d+)\s+month", s)
    if m:
        return (today - timedelta(days=int(m.group(1)) * 30)).strftime("%Y-%m-%d")

    return ""


INDIA_INVENTORY = True


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = _PAGE_SIZE,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict[str, str]]:
    # Workday rejects limit > 20; silently cap to avoid HTTP 400
    capped_num = min(num, _PAGE_SIZE)

    body = {
        "appliedFacets": {"locationCountry": [_INDIA_WID]},
        "limit": capped_num,
        "offset": start,
        "searchText": keyword,
    }

    for attempt in range(3):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                r = requests.post(
                    _SEARCH_URL,
                    headers=_HEADERS,
                    json=body,
                    timeout=timeout,
                    verify=False,
                )
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise RateLimitError("Northern Trust Workday: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Northern Trust fetch failed: {exc}") from exc

    jobs: list[dict] = []
    payload = r.json()
    for p in payload.get("jobPostings", []):
        bullets = p.get("bulletFields", [])
        job_id = bullets[0].strip() if bullets else ""
        if not job_id:
            continue

        title = p.get("title", "").strip()
        if not title:
            continue

        loc = p.get("locationsText", "").strip()
        # Already pre-filtered to India via the locationCountry facet — make
        # sure the literal substring is present for matcher.py's india check.
        # "2 Locations" entries are multi-site India postings; set to "India".
        if "india" not in loc.lower():
            loc = f"{loc}, India" if loc and loc != "2 Locations" else "India"

        external_path = p.get("externalPath", "")
        app_url = f"{_JOB_BASE}{external_path}" if external_path else ""

        jobs.append({
            "id": job_id,
            "title": title,
            "location": loc,
            "posting_date": _parse_posted_on(p.get("postedOn", "")),
            "application_url": app_url,
        })

    return WorkdayPage(jobs, payload)


def fetch_job_description(
    application_url: str,
    timeout: int = 20,
) -> tuple[str, str]:
    """Fetch job description via the Workday CXS JSON detail API.

    Transforms the HTML application URL to the JSON API path and returns
    (description_text, posting_date).
    """
    if _JOB_BASE in application_url:
        ext_path = application_url[len(_JOB_BASE):]
    else:
        ext_path = "/" + application_url.split("/northerntrust/", 1)[-1]
    api_url = f"{_DETAIL_BASE}{ext_path}"

    for attempt in range(2):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                r = requests.get(
                    api_url,
                    headers=_HEADERS,
                    timeout=timeout,
                    verify=False,
                )
            if r.status_code == 429:
                raise RateLimitError("Northern Trust description: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt == 0:
                time.sleep(1)
                continue
            raise RateLimitError(
                f"Northern Trust description fetch failed: {exc}"
            ) from exc

    info = r.json().get("jobPostingInfo", {})
    raw_html = info.get("jobDescription", "") or ""
    description = " ".join(
        BeautifulSoup(raw_html, "html.parser").get_text(separator=" ").split()
    )

    # startDate is already YYYY-MM-DD from the API
    posting_date = info.get("startDate", "") or ""

    return description, posting_date
