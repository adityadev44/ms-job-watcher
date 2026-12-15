"""SplashBI's public WordPress careers board."""
import json
import re
import time
from functools import lru_cache
from html import unescape
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

_BOARD = "https://careers.splashbi.com/"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JobWatcher/1.0)"}


class RateLimitError(Exception):
    pass


def _page(url, timeout):
    for attempt in range(3):
        try:
            response = requests.get(url, headers=_HEADERS, timeout=timeout)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except requests.RequestException as exc:
            if attempt == 2:
                raise RateLimitError(f"SplashBI request failed: {exc}") from exc
            time.sleep(2**attempt)


def _jobs(timeout):
    soup = _page(_BOARD, timeout)
    listing = soup.select_one("ul.job_listings")
    if listing is None:
        raise RateLimitError("SplashBI jobs list missing")
    rows = listing.select("li.job_listing")
    if not rows and not listing.select_one(".no_job_listings_found"):
        raise RateLimitError("SplashBI jobs list has no recognizable rows or empty marker")
    if soup.select_one("a.load_more_jobs, a.next.page-numbers"):
        raise RateLimitError("SplashBI now exposes additional job pages")

    jobs = []
    for row in rows:
        title = row.select_one(".job-listing-loop-job__title")
        location = row.select_one(".job-location")
        link = row.select_one("a[href]")
        post_id = next((x[5:] for x in row.get("class", []) if re.fullmatch(r"post-\d+", x)), "")
        if not all((title, location, link, post_id)):
            raise RateLimitError("SplashBI listing shape changed")
        place = location.get_text(" ", strip=True)
        if place.casefold() == "hyderabad":
            place = "Hyderabad, India"
        if not re.search(r"\bindia\b", place, re.I):
            continue
        url = link["href"]
        if urlsplit(url).netloc != "careers.splashbi.com":
            raise RateLimitError("SplashBI listing points outside the careers board")
        posted = row.select_one("time[datetime]")
        jobs.append({
            "id": post_id, "title": title.get_text(" ", strip=True),
            "location": place, "application_url": url,
            "posting_date": posted["datetime"][:10] if posted else "",
        })
    return jobs


@lru_cache(maxsize=1)
def _board(timeout):
    try:
        return _jobs(timeout), None
    except RateLimitError as exc:
        return [], str(exc)


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    jobs, error = _board(timeout)
    if error:
        raise RateLimitError(error)
    return jobs[start:start + num]


def fetch_job_description(application_url, timeout=20):
    soup = _page(application_url, timeout)
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            description = BeautifulSoup(unescape(data.get("description") or ""), "html.parser")
            return description.get_text(" ", strip=True), (data.get("datePosted") or "")[:10]
    return "", ""
