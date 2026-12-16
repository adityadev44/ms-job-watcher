"""Navi India jobs. Use the corporate feed or its public TurboHire CareerPage.

The 46 public pageType=0 IDs matched navi.com on 16 December 2026. Other
board types have different jobs. JobDescV2 is a teaser, so use CareerPage
details for the selected jobs and verify each ID before matching.
"""
from __future__ import annotations

import html as html_mod
import json
import re
import time
from datetime import datetime, timezone

import requests

_JOBS_API = "https://navi.com/api/careers/jobs"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}

# Module-level cache: keyword is ignored server-side (verified live), so
# the whole (small) board is fetched and cached once per process.
_job_cache: list[dict] = []
_detail_cache: dict[str, dict] = {}
_cache_filled: bool = False
_cache_error: "RateLimitError | None" = None


class RateLimitError(Exception):
    """Raised on 429 or persistent network failure from Navi's careers API."""


def _strip_html(raw: str) -> str:
    text = html_mod.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    return " ".join(text.split())


def _iso_to_date(raw) -> str:
    if not raw:
        return ""
    try:
        cleaned = raw.rstrip("Z")
        # Truncate fractional seconds beyond microsecond precision, if any.
        if "." in cleaned:
            head, frac = cleaned.split(".", 1)
            cleaned = f"{head}.{frac[:6]}"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return ""


def _location_from_job(job: dict) -> str:
    raw_loc = job.get("Location")
    if isinstance(raw_loc, str):
        try:
            raw_loc = json.loads(raw_loc)
        except (ValueError, TypeError):
            raw_loc = []
    if isinstance(raw_loc, list) and raw_loc:
        addr = (raw_loc[0] or {}).get("Address") or ""
        if addr.strip():
            return addr.strip()
    return "India"


def _get_json(url: str, *, params: dict | None = None, timeout: int = 20, context: str = "") -> dict:
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=_HEADERS, params=params, timeout=timeout)
            if r.status_code in (401, 403):
                raise RateLimitError(f"HTTP {r.status_code} access denied on {url}")
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise RateLimitError(f"Navi {context}: 429 rate-limited")
            r.raise_for_status()
            return r.json()
        except RateLimitError:
            raise
        except (requests.RequestException, ValueError) as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Navi {context} failed after 3 attempts: {exc}") from exc
    raise RateLimitError(f"Navi {context}: no response -- {last_exc}")


_TURBO = "https://thapi.azurewebsites.net/api"
_ORG = "3e818601-0baa-429c-b6f8-4b21903ae0e6"


def _public_board(timeout):
    # Anonymous session provided by the public career page.
    try:
        origin = "https://navi.turbohire.co"
        headers = {"Origin": origin, "Referer": f"{origin}/careerpage/{_ORG}"}
        auth = requests.get(f"{_TURBO}/token/noauth", headers=headers, timeout=timeout)
        auth.raise_for_status()
        headers["Authorization"] = "Bearer " + auth.json()["access_token"]
        response = requests.post(
            f"{_TURBO}/careerpagev2/filteredjobs",
            params={"orgId": _ORG, "pageType": 0}, json={}, headers=headers, timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        rows = payload["Result"]
        if (not isinstance(rows, list) or len(rows) != payload["Total"]
                or len({row["JobId"] for row in rows}) != len(rows)):
            raise RateLimitError("Incomplete Navi CareerPage")
        for row in rows:
            if not (row["JobId"] and row["JobTitle"].strip() and row["JobIdObfuscated"]):
                raise RateLimitError("Incomplete Navi posting")
        return {"Jobs": rows}, headers
    except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise RateLimitError("Navi public CareerPage unavailable") from exc


def _fill_cache(timeout: int = 20) -> None:
    global _cache_filled, _cache_error
    if _cache_error is not None:
        raise _cache_error
    if _cache_filled:
        return
    _cache_filled = True

    headers = None
    try:
        data = _get_json(_JOBS_API, timeout=timeout, context="job list")
    except RateLimitError as exc:
        try:
            data, headers = _public_board(timeout)
        except RateLimitError as fallback:
            _cache_error = RateLimitError(f"{exc}. {fallback}")
            raise _cache_error from fallback

    raw_jobs = (data or {}).get("Jobs") or []
    collected: list[dict] = []
    for j in raw_jobs:
        job_id = str(j.get("JobId") or "").strip()
        title = (j.get("JobTitle") or "").strip()
        if not (job_id and title):
            continue
        apply_url = (j.get("ApplyUrl") or "").strip() or f"https://navi.turbohire.co/job/publicjobs/{job_id}"
        collected.append({
            "id": job_id,
            "title": title,
            "location": _location_from_job(j),
            "posting_date": _iso_to_date(j.get("PublishedDate") or j.get("UpdatedDate") or j.get("CreatedDate")),
            "application_url": apply_url,
        })
        if headers:
            _detail_cache[job_id] = {"token": j["JobIdObfuscated"], "headers": headers,
                                     "posting_date": collected[-1]["posting_date"]}
            continue
        _detail_cache[job_id] = {
            "description": _strip_html(j.get("JobDescriptionV2") or j.get("JobDescription") or ""),
            "posting_date": _iso_to_date(j.get("PublishedDate") or j.get("UpdatedDate") or j.get("CreatedDate")),
        }

    _job_cache[:] = collected
    print(f"[Navi] Cache filled: {len(collected)} total jobs")


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = 20,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict]:
    """Return a page of Navi postings.

    keyword/location are accepted for interface compatibility but ignored
    server-side (verified live: a nonsense keyword returns the same
    ``FilteredCount`` as no keyword); the shared matcher does the real
    title/skill/India filtering. The whole (small) board is fetched and
    cached once per process.
    """
    _fill_cache(timeout=timeout)
    return _job_cache[start : start + num]


def _job_id_from_url(application_url: str) -> str:
    match = re.search(r"/publicjobs/([0-9a-fA-F-]+)", application_url or "")
    if match:
        return match.group(1)
    return (application_url or "").rstrip("/").rsplit("/", 1)[-1].split("?")[0]


def fetch_job_description(application_url: str, timeout: int = 20) -> tuple[str, str]:
    """Return (description, posting_date) for a single Navi job.

    """
    _fill_cache(timeout=timeout)
    return _job_cache[start : start + num]


def _job_id_from_url(application_url: str) -> str:
    match = re.search(r"/publicjobs/([0-9a-fA-F-]+)", application_url or "")
    if match:
        return match.group(1)
    return (application_url or "").rstrip("/").rsplit("/", 1)[-1].split("?")[0]


def fetch_job_description(application_url: str, timeout: int = 20) -> tuple[str, str]:
    """Return (description, posting_date) for a single Navi job.

    The corporate feed includes descriptions. The public ATS only provides teasers.
    """
    _fill_cache(timeout=timeout)
    job_id = _job_id_from_url(application_url)
    detail = _detail_cache.get(job_id, {})
    if "token" in detail:
        # The CareerPage token is already URL-encoded.
        url = f"{_TURBO}/referraljobs?tkn={detail['token']}&fieldVisibility=CareerPage"
        try:
            response = requests.get(url, headers=detail["headers"], timeout=timeout)
            response.raise_for_status()
            data = response.json()
            body = _strip_html(data["JobDescriptionV2"])
            if data["JobId"] != job_id or not body:
                raise RateLimitError("Missing or mismatched Navi detail")
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            raise RateLimitError("Navi CareerPage detail unavailable") from exc
        _detail_cache[job_id] = detail = {"description": body, "posting_date": detail["posting_date"]}
    return detail.get("description", ""), detail.get("posting_date", "")
