"""Vertage internal roles from its public Recruitee careers board."""
import time
from functools import lru_cache
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

_API = "https://vertage.recruitee.com/api/offers"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JobWatcher/1.0)"}


class RateLimitError(Exception):
    pass


def _offers(timeout):
    for attempt in range(3):
        try:
            response = requests.get(_API, headers=_HEADERS, timeout=timeout)
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, dict) and isinstance(payload.get("offers"), list):
                return payload["offers"]
            raise ValueError("missing offers array")
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                raise RateLimitError(f"Vertage Recruitee request failed: {exc}") from exc
            time.sleep(2**attempt)


def _parse(offers):
    jobs = []
    details = {}
    for offer in offers:
        if offer.get("status") != "published":
            continue
        locations = [loc for loc in (offer.get("locations") or []) if loc.get("country_code") == "IN"]
        if not locations and offer.get("country_code") == "IN":
            locations = [offer]
        if not locations:
            continue
        places = []
        for loc in locations:
            parts = [loc.get("city"), loc.get("state") or loc.get("state_name"), "India"]
            places.append(", ".join(dict.fromkeys(part for part in parts if part)))

        job_id, title, url = offer.get("id"), offer.get("title"), offer.get("careers_url", "")
        if not job_id or not title or urlsplit(url).netloc != "vertage.recruitee.com":
            raise RateLimitError("Vertage India offer is missing its ID, title, or career URL")
        date = (offer.get("published_at") or "")[:10]
        description = " ".join(
            BeautifulSoup(offer.get(key) or "", "html.parser").get_text(" ", strip=True)
            for key in ("description", "requirements")
        ).strip()
        jobs.append({
            "id": str(job_id), "title": title, "location": " / ".join(dict.fromkeys(places)),
            "posting_date": date, "application_url": url,
        })
        details[url] = (description, date)
    return jobs, details


@lru_cache(maxsize=1)
def _board(timeout):
    try:
        jobs, details = _parse(_offers(timeout))
        return jobs, details, None
    except RateLimitError as exc:
        return [], {}, str(exc)


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    jobs, _, error = _board(timeout)
    if error:
        raise RateLimitError(error)
    return jobs[start:start + num]


def fetch_job_description(application_url, timeout=20):
    _, details, error = _board(timeout)
    if error:
        raise RateLimitError(error)
    return details.get(application_url, ("", ""))
