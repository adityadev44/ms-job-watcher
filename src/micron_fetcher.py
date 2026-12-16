"""Fetches Micron job listings via the Workday public REST API.

Micron's ATS is Workday, hosted at micron.wd1.myworkdayjobs.com
(tenant "micron", site "External"). Confirmed live 2026-07-02:
POST to /wday/cxs/micron/External/jobs returns real jobPostings.

Micron's Hyderabad "Phoenix Aquila" campus is one of its largest global
engineering sites. Semiconductor/hardware company -- most roles are
firmware/data/systems, not .NET, so low match volume is expected.

WARNING: unlike most Workday tenants, the locationCountry facet is NOT
reliable here -- an audit found ~85% of "India"-faceted results were
actually Singapore, Taiwan, Boise ID, etc. Do not blindly append ", India"
to locationsText (see fetch_jobs); pass it through unmodified and rely on
matcher.py's is_india_job() to reject anything that doesn't genuinely say
"India".
"""

from __future__ import annotations

import re
import time
import warnings
from datetime import date, timedelta

import requests

from workday_inventory import WorkdayPage
from bs4 import BeautifulSoup

_BASE_URL = "https://micron.wd1.myworkdayjobs.com"
_SEARCH_URL = f"{_BASE_URL}/wday/cxs/micron/External/jobs"
_JOB_BASE = f"{_BASE_URL}/External"
_DETAIL_BASE = f"{_BASE_URL}/wday/cxs/micron/External"

_PAGE_SIZE = 20

# India country WID -- the standard cross-tenant Workday "India" reference ID,
# exposed on this tenant under the "locationCountry" facet key.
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
    "Referer": f"{_BASE_URL}/External",
}


class RateLimitError(Exception):
    """Raised on 429 / persistent connection failure from Workday."""


# ---------------------------------------------------------------------------
# Date helper -- Workday returns relative strings like "Posted 3 Days Ago"
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Public API expected by matcher.py
# ---------------------------------------------------------------------------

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
    body = {
        "appliedFacets": {"locationCountry": [_INDIA_WID]},
        "limit": num,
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
                raise RateLimitError("Micron Workday: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Micron fetch failed: {exc}") from exc

    jobs: list[dict] = []
    payload = r.json()
    for p in payload.get("jobPostings", []):
        loc = p.get("locationsText", "").strip()
        # NOTE: unlike most Workday tenants, Micron's locationCountry facet
        # is NOT reliable -- an audit found the "India" facet returning
        # ~85% non-India jobs (Singapore, Taiwan, Boise ID, etc). Do NOT
        # blindly append ", India" here (that would mislabel foreign jobs
        # as India); pass locationsText through unmodified and let
        # matcher.py's is_india_job() reject anything that doesn't
        # genuinely say "India".

        title = p.get("title", "").strip()
        if not title:
            continue

        external_path = p.get("externalPath", "")

        bullets = p.get("bulletFields", [])
        job_id = bullets[0].strip() if bullets and bullets[0].strip() else external_path
        if not job_id:
            continue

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

    Returns (description_text, posting_date).
    The startDate field in the detail response is already ISO (YYYY-MM-DD).
    """
    if _JOB_BASE in application_url:
        ext_path = application_url[len(_JOB_BASE):]
    else:
        ext_path = "/" + application_url.split("/External/", 1)[-1]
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
                from _semiconductor_india import alternative_detail
                if detail := alternative_detail("careers.micron.com", application_url, timeout):
                    return detail
                raise RateLimitError("Micron description: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt == 0:
                time.sleep(1)
                continue
            raise RateLimitError(f"Micron description fetch failed: {exc}") from exc

    info = r.json().get("jobPostingInfo", {})
    raw_html = info.get("jobDescription", "") or ""
    description = " ".join(BeautifulSoup(raw_html, "html.parser").get_text(separator=" ").split())

    posting_date = info.get("startDate", "") or ""

    return description, posting_date
