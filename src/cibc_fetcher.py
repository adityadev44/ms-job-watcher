"""CIBC India openings from its dedicated Talent500 public careers board."""

import json
from functools import lru_cache

from deferred_source_http import RateLimitError, get
from gcc_public_boards import text

_API = "https://prod-warmachine.talent500.co/api"
_PUBLIC = "https://talent500.com/jobs/cibcindia/"
_cache = None
_error = None


def _load(timeout):
    params = {"company_slug": "cibcindia", "size": 500}
    jobs, seen, cursors = [], set(), set()
    while True:
        payload = get(_API + "/v3/jobs/search/", timeout, params=params).json()
        rows, total = payload["data"], payload["total"]
        if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
            raise ValueError("Invalid Talent500 inventory")
        for row in rows:
            job_id = row["id"]
            if not job_id or job_id in seen:
                raise ValueError("Missing or repeated Talent500 job ID")
            seen.add(job_id)
            if (row.get("company") or {}).get("slug") != "cibcindia":
                raise ValueError("Talent500 returned another employer")
            country = (row.get("country") or {}).get("country_code")
            if country != "IN" or row.get("is_active") is False:
                continue
            city, title, slug = row.get("location"), row.get("title"), row.get("slug")
            if not city or not title or not slug:
                raise ValueError("Incomplete CIBC job identity")
            jobs.append({"id": job_id, "title": title, "location": f"{city}, India",
                         "application_url": _PUBLIC + slug + "/", "posting_date": ""})
        if len(seen) > total:
            raise ValueError("Talent500 total changed during pagination")
        if len(seen) == total:
            return jobs
        cursor = json.dumps(payload.get("search_after"))
        if not rows or cursor == "null" or cursor in cursors:
            raise ValueError("Talent500 stopped before reaching the advertised total")
        cursors.add(cursor)
        params["search_after"] = cursor


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    global _cache, _error
    if _error is not None:
        raise _error
    if _cache is None:
        try:
            _cache = _load(timeout)
        except (RateLimitError, ValueError, KeyError, TypeError, AttributeError) as exc:
            _error = RateLimitError(f"CIBC careers search failed: {exc}")
            raise _error from exc
    return _cache[start:start + num]


@lru_cache(maxsize=300)
def fetch_job_description(application_url, timeout=20):
    job = next((row for row in (_cache or []) if row["application_url"] == application_url), None)
    if job is None:
        return "", ""
    try:
        response = get(f"{_API}/jobs/{job['id']}/", timeout)
        if response.status_code == 204:
            return "", ""
        payload = response.json()
        if payload.get("is_active") is False:
            return "", ""
        if payload.get("id") != job["id"]:
            raise ValueError("Talent500 detail returned a different job")
        return text(payload.get("description")), (payload.get("published_at") or "")[:10]
    except (ValueError, TypeError, AttributeError) as exc:
        raise RateLimitError(f"CIBC job detail failed: {exc}") from exc
