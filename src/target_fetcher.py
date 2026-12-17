"""Target corporate India directory with Workday inventory fallback.

Target's ATS is Workday, hosted at target.wd5.myworkdayjobs.com
(tenant "target", site "targetcareers"). Confirmed live 2026-07-02:
POST to /wday/cxs/target/targetcareers/jobs returns real jobPostings.

Target's India Global Capability Centre in Bangalore. Uses the
capitalised "Location_Country" facet key (like MMC/State Street/Broadridge).
locationsText is usually "Bangalore,India" (no space after comma) but a few
postings show a full street address with no country word -- ", India"
appended when missing.
"""

from __future__ import annotations

import re
import html
import json
from functools import lru_cache
import time
import warnings
from datetime import date, timedelta

import requests

from workday_inventory import WorkdayPage
from bs4 import BeautifulSoup

_BASE_URL = "https://target.wd5.myworkdayjobs.com"
_SEARCH_URL = f"{_BASE_URL}/wday/cxs/target/targetcareers/jobs"
_JOB_BASE = f"{_BASE_URL}/targetcareers"
_DETAIL_BASE = f"{_BASE_URL}/wday/cxs/target/targetcareers"

_PAGE_SIZE = 20

# India country WID -- the standard cross-tenant Workday "India" reference ID,
# exposed on this tenant under the "Location_Country" facet key.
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
    "Referer": f"{_BASE_URL}/targetcareers",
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


_CORPORATE = "https://corporate.target.com"


@lru_cache(maxsize=1)
def _directory():
    try:
        response = requests.post(_CORPORATE + "/api/jobsearch",
                                 data={"country": "India", "pageSize": 100}, timeout=20)
        response.raise_for_status()
        data = response.json()
        jobs, links = {}, {}
        for hit in data["results"]:
            row = hit["document"]
            key, path = row["requisitionid"].split("-")[0], row["url"]
            if (row["country"] != "India" or not re.fullmatch(r"R\d+(?:-\d+)?", row["requisitionid"])
                    or not path.startswith("/jobs/") or not row["title"] or path in jobs):
                raise ValueError("Invalid Target India posting")
            if key in links and links[key] != row["applyurl"]:
                raise ValueError("Conflicting Target requisition links")
            links[key] = row["applyurl"]
            jobs[path] = dict(id=key, title=row["title"].strip(),
                              location=(row["city"] + ", India") if row["city"] else "India",
                              application_url=_CORPORATE + path, posting_date=row["dateposted"][:10])
        if jobs and len(jobs) == data["count"] == len(data["results"]):
            # Postal-code aliases can share the same requisition and apply URL.
            unique = {job["id"]: (path, job) for path, job in jobs.items()}
            return dict(unique.values())
    except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
        pass
    print("[Target] Corporate directory incomplete, using Workday")
    return {}


def _corporate_body(url, timeout):
    job = _directory().get(url.removeprefix(_CORPORATE))
    if not job:
        raise RateLimitError("Unknown Target posting")
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    for script in BeautifulSoup(response.content, "html.parser").select('script[type="application/ld+json"]'):
        data = json.loads(script.get_text())
        if (data.get("@type") == "JobPosting" and re.fullmatch(job["id"] + r"(?:-\d+)?", data.get("identifier", ""))
                and data.get("jobLocation", {}).get("address", {}).get("addressCountry") in ("IN", "India")):
            body = BeautifulSoup(html.unescape(data.get("description") or ""), "html.parser")
            if description := body.get_text(" ", strip=True):
                return description, job["posting_date"]
    raise RateLimitError("Missing or mismatched Target posting")


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = _PAGE_SIZE,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict[str, str]]:
    if directory := _directory():
        rows = list(directory.values())[start:start + num]
        return WorkdayPage(rows, {"jobPostings": rows, "total": len(directory)})
    body = {
        "appliedFacets": {"Location_Country": [_INDIA_WID]},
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
                raise RateLimitError("Target Workday: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Target fetch failed: {exc}") from exc

    jobs: list[dict] = []
    payload = r.json()
    for p in payload.get("jobPostings", []):
        loc = p.get("locationsText", "").strip()
        # Already pre-filtered to India via the country facet -- make sure the
        # literal substring is present for matcher.py's india check (multi-site
        # rollups and office-code locations omit the country name).
        if "india" not in loc.lower():
            loc = f"{loc}, India" if loc else "India"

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
    if application_url.startswith(_CORPORATE + "/jobs/"):
        return _corporate_body(application_url, timeout)
    if _JOB_BASE in application_url:
        ext_path = application_url[len(_JOB_BASE):]
    else:
        ext_path = "/" + application_url.split("/targetcareers/", 1)[-1]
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
                raise RateLimitError("Target description: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt == 0:
                time.sleep(1)
                continue
            raise RateLimitError(f"Target description fetch failed: {exc}") from exc

    info = r.json().get("jobPostingInfo", {})
    raw_html = info.get("jobDescription", "") or ""
    description = " ".join(BeautifulSoup(raw_html, "html.parser").get_text(separator=" ").split())

    posting_date = info.get("startDate", "") or ""

    return description, posting_date
