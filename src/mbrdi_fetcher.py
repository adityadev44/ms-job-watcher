"""Mercedes-Benz public search. Request explicit fields and retain Indian postings."""
from __future__ import annotations

import html as html_mod
import json
import re
import time

import requests

_SEARCH_URL = "https://jobs.api.mercedes-benz.com/search/"
_PAGE_SIZE = 100
_MAX_ITEMS = 20000  # safety ceiling well above the ~2,557-job pool observed

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Referer": "https://jobs.mercedes-benz.com/",
}

_DETAIL_HEADERS = {
    "User-Agent": _HEADERS["User-Agent"],
    "Accept": "text/html,application/xhtml+xml",
}

# Module-level cache -- populated once per process, reused for every keyword
# pass (this fetcher ignores `keyword`/`location`; see module docstring).
_india_cache: list[dict] = []
_cache_filled = False
_desc_cache: dict[str, tuple[str, str]] = {}


class RateLimitError(Exception):
    """Raised on 429 / persistent failure."""


def _strip_html(raw: str) -> str:
    text = html_mod.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


def _fill_cache(timeout: int = 30) -> None:
    global _india_cache, _cache_filled
    if _cache_filled:
        return
    # Set before the fetch attempt (Honeywell/Lufthansa lesson) so a
    # transient failure doesn't trigger a retry storm across every keyword
    # pass in this scan cycle.
    _cache_filled = True

    collected: dict[str, dict] = {}
    first_item = 1
    try:
        while first_item <= _MAX_ITEMS:
            payload = {
                "LanguageCode": "EN",
                "SearchParameters": {
                    "FirstItem": first_item,
                    "CountItem": _PAGE_SIZE,
                    "MatchedObjectDescriptor": ["ID", "PositionTitle", "PositionLocation.CityName",
                                                "PositionLocation.CountryCode", "PositionURI", "PublicationStartDate",
                                                "PositionFormattedDescription.Content"],
                    "Sort": [{"Criterion": "PositionStartDateInitial", "Direction": "DESC"}],
                },
                "SearchCriteria": [],
            }
            for attempt in range(3):
                try:
                    r = requests.get(_SEARCH_URL.rstrip("/"), params={"data": json.dumps(payload, separators=(",", ":"))}, headers=_HEADERS, timeout=timeout)
                    if r.status_code == 429:
                        if attempt < 2:
                            time.sleep(2 ** attempt)
                            continue
                        raise RateLimitError("MBRDI: 429 rate-limited")
                    r.raise_for_status()
                    break
                except RateLimitError:
                    raise
                except requests.RequestException as exc:
                    if attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    raise RateLimitError(f"MBRDI search fetch failed: {exc}") from exc

            result = r.json().get("SearchResult", {})
            items = result.get("SearchResultItems", [])
            if not items:
                break

            for item in items:
                desc = item.get("MatchedObjectDescriptor", {})
                loc_list = desc.get("PositionLocation") or []
                if not loc_list or loc_list[0].get("CountryCode") != "IN":
                    continue

                job_id = str(desc.get("ID") or item.get("MatchedObjectId") or "")
                title = (desc.get("PositionTitle") or "").strip()
                if not job_id or not title:
                    continue

                city = (loc_list[0].get("CityName") or "").strip()
                location_str = f"{city}, India" if city else "India"

                app_url = desc.get("PositionURI") or ""
                posting_date = (desc.get("PublicationStartDate") or "")[:10]

                # Same job can appear multiple times across publication
                # channels; keep the first (newest, since sorted DESC).
                collected.setdefault(job_id, {
                    "id": job_id,
                    "title": title,
                    "location": location_str,
                    "posting_date": posting_date,
                    "application_url": app_url,
                })

            total_claimed = result.get("SearchResultCountAll", 0)
            first_item += _PAGE_SIZE
            if first_item > total_claimed:
                break
            time.sleep(0.3)
    except RateLimitError:
        raise
    except Exception as exc:
        raise RateLimitError(f"MBRDI cache fill failed: {exc}") from exc

    _india_cache = list(collected.values())
    print(f"[MBRDI] Cache filled: {len(_india_cache)} India jobs from Mercedes-Benz Global Jobboard")


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = 20,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 30,
) -> list[dict]:
    """Return a page of MBRDI (Mercedes-Benz Group India) jobs.

    Keyword/location are ignored -- see module docstring for why the whole
    global pool is cached once and filtered to India client-side.
    """
    _fill_cache(timeout=timeout)
    return _india_cache[start : start + num]


def fetch_job_description(application_url: str, timeout: int = 25) -> tuple[str, str]:
    """Fetch the full description from the job-detail page's JSON-LD `@graph` block."""
    if application_url in _desc_cache:
        return _desc_cache[application_url]

    for attempt in range(3):
        try:
            r = requests.get(application_url, headers=_DETAIL_HEADERS, timeout=timeout)
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise RateLimitError(f"MBRDI detail: 429 on {application_url}")
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException:
            if attempt < 2:
                time.sleep(1)
                continue
            _desc_cache[application_url] = ("", "")
            return "", ""

    match = re.search(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', r.text, re.S
    )
    if not match:
        _desc_cache[application_url] = ("", "")
        return "", ""

    try:
        ld_data = json.loads(match.group(1))
    except json.JSONDecodeError:
        _desc_cache[application_url] = ("", "")
        return "", ""

    graph = ld_data.get("@graph", []) if isinstance(ld_data, dict) else ld_data
    for node in graph if isinstance(graph, list) else [ld_data]:
        if not isinstance(node, dict) or node.get("@type") != "JobPosting":
            continue
        description = _strip_html(node.get("description", ""))
        posting_date = (node.get("datePosted") or "")[:10]
        result = (description, posting_date)
        _desc_cache[application_url] = result
        return result

    _desc_cache[application_url] = ("", "")
    return "", ""
