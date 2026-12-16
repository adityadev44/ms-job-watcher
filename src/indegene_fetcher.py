"""Indegene public SuccessFactors search with local country filtering."""
from __future__ import annotations

import re
import time
import warnings
from datetime import datetime

import requests
from bs4 import BeautifulSoup

_BASE_URL = "https://careers.indegene.com"
_SEARCH_PAGE = f"{_BASE_URL}/search/"
_SEARCH_URL = f"{_BASE_URL}/services/recruiting/v1/jobs"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
}

# Module-level cache: filled once (session + CSRF token are per-process
# cheap to hold), reused for every keyword call -- same pattern as
# standardchartered_fetcher.py.
_cache: dict[str, dict] = {}
_cache_filled: bool = False
_session: requests.Session | None = None


class RateLimitError(Exception):
    """Raised on 429 / persistent failure from Indegene's SF tenant."""


def _get_session_and_csrf(timeout: int) -> tuple[requests.Session, str]:
    s = requests.Session()
    s.headers.update(_HEADERS)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = s.get(_SEARCH_PAGE, timeout=timeout, verify=False)
    r.raise_for_status()
    m = re.search(r'CSRFToken\s*=\s*"([^"]+)"', r.text)
    if not m:
        raise RateLimitError("Indegene: CSRF token not found on search page")
    return s, m.group(1)


def _parse_start_date(raw: str) -> str:
    """'07/23/26' -> '2026-07-23'."""
    try:
        return datetime.strptime(raw.strip(), "%m/%d/%y").strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        return ""


def _fill_cache(timeout: int = 20) -> None:
    global _cache_filled, _session
    _cache_filled = True  # set before try -- avoid retry storms on failure

    try:
        s, csrf = _get_session_and_csrf(timeout)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
            "x-csrf-token": csrf,
            "Referer": _SEARCH_PAGE,
            "Origin": _BASE_URL,
        }
        seen = set()
        page_number = 0
        while True:
            body = {
                "locale": "en_US", "pageNumber": page_number, "sortBy": "", "keywords": "",
                "location": "", "facetFilters": {},
                "brand": "", "skills": [], "categoryId": 0, "alertId": "", "rcmCandidateId": "",
            }
            for attempt in range(3):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    r = s.post(_SEARCH_URL, headers=headers, json=body, timeout=timeout, verify=False)
                if r.status_code == 429:
                    if attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    raise RateLimitError("Indegene: 429 rate-limited")
                r.raise_for_status()
                break

            payload = r.json()
            page_results = payload["jobSearchResult"]
            if not page_results and len(seen) < payload["totalJobs"]:
                raise RateLimitError("Indegene incomplete inventory")
            for jr in page_results:
                j = jr.get("response", {})
                jid = j.get("id", "")
                if not jid or jid in seen:
                    raise RateLimitError("Invalid or duplicate Indegene vacancy")
                seen.add(jid)
                if any(loc.endswith(", IN") for loc in j["jobLocationShort"]):
                    _cache[jid] = j
            if len(seen) >= payload["totalJobs"]:
                break
            page_number += 1
            time.sleep(0.2)

        _session = s
    except requests.RequestException as exc:
        raise RateLimitError(f"Indegene cache fill failed: {exc}") from exc


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = 20,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict]:
    """Return Indegene India job listings.

    """
    if start > 0:
        return []

    if not _cache_filled:
        _fill_cache(timeout)

    jobs: list[dict] = []
    for jid, j in _cache.items():
        title = (j.get("unifiedStandardTitle") or "").strip()
        if not title:
            continue
        url_title = j.get("urlTitle", "")
        app_url = f"{_BASE_URL}/job/{url_title}/{jid}" if url_title else ""
        jobs.append({
            "id": jid,
            "title": title,
            "location": ", ".join(x for x in j["jobLocationShort"] if x.endswith(", IN")) + ", India",
            "posting_date": _parse_start_date(j.get("unifiedStandardStart", "")),
            "application_url": app_url,
        })

    return jobs


def fetch_job_description(
    application_url: str,
    timeout: int = 20,
) -> tuple[str, str]:
    """Fetch full job description + posting date from the server-rendered detail page."""
    sess = _session or requests.Session()
    for attempt in range(3):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                r = sess.get(application_url, headers=_HEADERS, timeout=timeout, verify=False)
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise RateLimitError("Indegene description: 429 rate-limited")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Indegene description fetch failed: {exc}") from exc

    soup = BeautifulSoup(r.text, "html.parser")
    for label in soup.select(".joblayouttoken-label"):
        if label.get_text(strip=True) == "Description:":
            body = label.find_next_sibling("span")
            if body and (description := body.get_text(" ", strip=True)):
                return description, ""
    raise RateLimitError("Indegene vacancy lacks a description")
