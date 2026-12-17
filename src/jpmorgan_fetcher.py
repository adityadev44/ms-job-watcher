"""JPMorgan Chase job fetcher — Oracle HCM Cloud Candidate Experience REST API.

Plain HTTP requests work — raw Oracle Cloud tenant domain (jpmc.fa.oraclecloud.com),
same pattern as chubb_fetcher.py / oracle_fetcher.py / wtw_fetcher.py, no
Akamai blocking. Site CX_1001, India location facet ID 300000000289360.
"""
from __future__ import annotations

import re
import time

import requests

from workday_inventory import WorkdayPage

_outage_until = 0.0

_BASE_URL = "https://jpmc.fa.oraclecloud.com"
_SEARCH_URL = f"{_BASE_URL}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
_DETAIL_URL = f"{_BASE_URL}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
_JOB_BASE = f"{_BASE_URL}/hcmUI/CandidateExperience/en/sites/CX_1001/job"

_SITE_NUMBER = "CX_1001"
_INDIA_LOCATION_FACET_ID = 300000000289360
_PAGE_SIZE = 25

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "ora-irc-language": "US",
    "Referer": f"{_BASE_URL}/hcmUI/CandidateExperience/en/sites/CX_1001/jobs",
}


class RateLimitError(Exception):
    pass


def _strip_html(raw: str) -> str:
    import html as html_mod
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html_mod.unescape(text)
    return " ".join(text.split())


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = _PAGE_SIZE,
    start: int = 0,
    timeout: int = 20,
) -> list[dict]:
    global _outage_until
    if time.monotonic() < _outage_until:
        raise RateLimitError("Oracle reports an unplanned outage")
    finder = (
        f"findReqs;siteNumber={_SITE_NUMBER},"
        f"facetsList=LOCATIONS,"
        f"limit={num},"
        f"offset={start},"
        f'keyword="{keyword}",'
        f"sortBy=RELEVANCY,"
        f"selectedLocationsFacet={_INDIA_LOCATION_FACET_ID}"
    )
    params = {
        "onlyData": "true",
        "expand": "requisitionList.workLocation,requisitionList.secondaryLocations",
        "finder": finder,
    }

    for attempt in range(3):
        try:
            r = requests.get(_SEARCH_URL, headers=_HEADERS, params=params, timeout=timeout)
            if r.status_code == 429:
                raise RateLimitError(f"429 rate-limited on attempt {attempt + 1}")
            r.raise_for_status()
            if r.status_code == 302 and "Unplanned Outage" in r.text:
                raise ValueError("Oracle reports an unplanned outage")
            data = r.json()
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("Invalid Oracle response")
            break
        except RateLimitError:
            raise
        except Exception as exc:
            if attempt == 2:
                if "Oracle reports an unplanned outage" in str(exc):
                    # One provider incident otherwise produces 30 identical requests.
                    _outage_until = time.monotonic() + 60
                raise RateLimitError(f"JPMorgan Chase search failed after 3 attempts: {exc}") from exc
            time.sleep(2 ** attempt)

    items = data["items"]
    if not items:
        return []

    req_list = items[0].get("requisitionList")
    if not isinstance(req_list, list):
        raise RateLimitError("Oracle response missing requisition list")

    jobs = []
    for j in req_list:
        job_id = j.get("Id", "")
        if not job_id:
            continue
        places = [(j.get("PrimaryLocation"), j.get("PrimaryLocationCountry"))]
        places.extend((loc.get("LocationName") or loc.get("Location"), loc.get("Country"))
                      for loc in j.get("secondaryLocations") or [])
        india = []
        for name, country in places:
            name = name or ""
            if country and str(country).upper() not in {"IN", "IND", "INDIA"}:
                continue
            if re.search(r"\bIndia\b", name, re.I):
                india.append(name)
            elif country:
                india.append(f"{name}, India" if name else "India")
        if not india:
            continue
        location_str = "; ".join(dict.fromkeys(india))
        posted_date = (j.get("PostedDate") or "")[:10]
        jobs.append({
            "id": str(job_id),
            "title": j.get("Title", "").strip(),
            "location": location_str,
            "posting_date": posted_date,
            "application_url": f"{_JOB_BASE}/{job_id}",
        })
    # The matcher advances by upstream rows even when the India subset is empty.
    return WorkdayPage(jobs, {"jobPostings": req_list, "total": items[0].get("TotalJobsCount")})


def fetch_job_description(application_url: str, timeout: int = 20) -> tuple[str, str]:
    job_id = application_url.rstrip("/").split("/")[-1]

    finder = f'ById;Id="{job_id}",siteNumber={_SITE_NUMBER}'
    params = {
        "expand": "all",
        "onlyData": "true",
        "finder": finder,
    }

    for attempt in range(3):
        try:
            r = requests.get(_DETAIL_URL, headers=_HEADERS, params=params, timeout=timeout)
            if r.status_code == 429:
                raise RateLimitError(f"429 on detail for {job_id}")
            r.raise_for_status()
            if r.status_code == 302 and "Unplanned Outage" in r.text:
                raise ValueError("Oracle reports an unplanned outage")
            data = r.json()
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("Invalid Oracle response")
            break
        except RateLimitError:
            raise
        except Exception:
            if attempt == 2:
                return "", ""
            time.sleep(2 ** attempt)

    items = data["items"]
    if not items:
        return "", ""

    job = items[0]
    desc_parts = [
        job.get("ExternalDescriptionStr") or "",
        job.get("ExternalResponsibilitiesStr") or "",
        job.get("ExternalQualificationsStr") or "",
    ]
    combined_html = " ".join(p for p in desc_parts if p)
    description = _strip_html(combined_html)

    raw_date = job.get("ExternalPostedStartDate") or ""
    posting_date = raw_date[:10] if raw_date else ""

    return description, posting_date
