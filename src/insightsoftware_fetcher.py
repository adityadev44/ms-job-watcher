"""Use insightsoftware's corporate directory and official Workday job details."""
from functools import lru_cache
import re

from deferred_source_http import get, RateLimitError
from gcc_public_boards import india_location, text

from bs4 import BeautifulSoup

_BASE_URL = "https://magnitudesoftware.wd1.myworkdayjobs.com"
_TENANT = "magnitudesoftware"
_SITE = "External"
_JOB_BASE = f"{_BASE_URL}/{_SITE}"
_DETAIL_BASE = f"{_BASE_URL}/wday/cxs/{_TENANT}/{_SITE}"


@lru_cache(maxsize=128)
def _info(path, timeout):
    return get(_DETAIL_BASE + path, timeout).json()["jobPostingInfo"]


@lru_cache(maxsize=1)
def _inventory(timeout):
    soup = BeautifulSoup(get("https://insightsoftware.com/careers/", timeout).content, "html.parser")
    cards = soup.select("[data-careers-listings] article[data-careers-job]")
    if not cards:
        raise RateLimitError("insightsoftware directory missing")
    jobs, seen, unresolved = [], set(), 0
    throttled = False
    for card in cards:
        link = card.select_one("h2 a[href]")
        if not link or not link["href"].startswith(_BASE_URL + "/en-US/External/job/"):
            raise RateLimitError("Unexpected insightsoftware application link")
        path = link["href"].removeprefix(_BASE_URL + "/en-US/External")
        match = re.search(r"_(REQ[0-9]+)(?:-[0-9]+)?$", path)
        if not match or match[1] in seen:
            raise RateLimitError("Invalid or duplicate insightsoftware job")
        seen.add(match[1])
        place = card.get("data-job-location", "").strip()
        if not place or place == "location not specified" or re.fullmatch(r"\d+ locations?", place, re.I):
            if throttled:
                unresolved += 1
                continue
            try:
                info = _info(path, timeout)
                locations = [info.get("location") or (info.get("jobRequisitionLocation") or {}).get("descriptor")]
                locations += info.get("additionalLocations") or []
                if not any(locations):
                    raise ValueError("No location")
                place = "; ".join(filter(None, (india_location(x) for x in locations if x)))
            except (RateLimitError, ValueError, KeyError, TypeError, AttributeError) as exc:
                throttled = "429" in str(exc)
                unresolved += 1
                continue
        if india_location(place):
            jobs.append(dict(id=match[1], title=link.get_text(" ", strip=True), location=india_location(place),
                             posting_date="", application_url=_JOB_BASE + path))
    return jobs, unresolved


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    jobs, unresolved = _inventory(timeout)
    if start >= len(jobs) and unresolved:
        raise RateLimitError(f"Unresolved location on {unresolved} insightsoftware postings")
    return jobs[start:start + num]


def fetch_job_description(application_url, timeout=20):
    if not application_url.startswith(_JOB_BASE + "/job/"):
        raise RateLimitError("Unknown insightsoftware URL")
    info = _info(application_url[len(_JOB_BASE):], timeout)
    return text(info.get("jobDescription")), (info.get("startDate") or "")[:10]
