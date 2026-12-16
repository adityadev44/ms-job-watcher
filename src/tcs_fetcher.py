"""TCS iBegin India. Read public search and detail responses during UI navigation."""
import re
from functools import lru_cache
from contextlib import contextmanager

from bs4 import BeautifulSoup
from _playwright_startup import STARTUP_LOCK
from playwright.sync_api import sync_playwright

_BASE = "https://ibegin.tcsapps.com/candidate/next/en-IN/jobs"
_API = "https://ibegin.tcsapps.com/candidate/next/api/en-IN/"
_SIZE = 50


class RateLimitError(Exception):
    """Incomplete or unavailable iBegin response."""


@contextmanager
def _browser():
    driver = None
    try:
        with STARTUP_LOCK:
            driver = sync_playwright().start()
            browser = driver.chromium.launch()
        yield browser
    finally:
        if driver:
            driver.stop()


def _read(page, path, endpoint, timeout):
    with page.expect_response(lambda r: r.url == _API + endpoint, timeout=timeout * 1000) as result:
        page.goto(f"{_BASE}/{path}", wait_until="domcontentloaded", timeout=timeout * 1000)
    response = result.value
    if not response.ok:
        raise RateLimitError(f"iBegin {endpoint} returned HTTP {response.status}")
    data = response.json()
    if data.get("result") is not True or not isinstance(data.get("payload"), dict):
        raise RateLimitError(f"Invalid iBegin {endpoint} response")
    return data["payload"]


def _collect(page, timeout):
    jobs = []
    seen = set()
    total = None
    for number in range(1, 201):
        path = f"search?page={number}&size={_SIZE}&regular=true&walkin=false&sort=relevance%20desc"
        data = _read(page, path, "search/jobs", timeout)
        if total is None:
            total = data["totalElements"]
        if data["number"] != number - 1 or data["totalElements"] != total:
            raise RateLimitError("iBegin inventory changed during pagination")
        for row in data["content"]:
            key = row["id"]
            if key in seen or not re.fullmatch(r"\d+J", key) or row["walkIn"]:
                raise RateLimitError("Repeated or unexpected iBegin job")
            seen.add(key)
            jobs.append({"id": key, "title": row["title"].strip(),
                         "location": ", ".join(filter(None, [row["location"], "India"])),
                         "posting_date": "", "application_url": f"{_BASE}/{key}"})
        if data["last"]:
            if len(jobs) != total:
                raise RateLimitError("Incomplete iBegin inventory")
            return jobs
    raise RateLimitError("iBegin page limit exceeded")


@lru_cache(maxsize=1)
def _inventory(timeout):
    with _browser() as browser:
        return _collect(browser.new_page(locale="en-IN"), timeout)


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return _inventory(timeout)[start:start + num]


def fetch_job_description(application_url, timeout=20):
    key = application_url.rsplit("/", 1)[-1]
    if not re.fullmatch(r"\d+J", key):
        raise RateLimitError("Invalid iBegin job ID")
    with _browser() as browser:
        data = _read(browser.new_page(locale="en-IN"), key, "job/desc/" + key[:-1], timeout)
    if str(data["jobId"]) != key[:-1] or data["country"].lower() != "india":
        raise RateLimitError("Mismatched iBegin job")
    body = BeautifulSoup(data.get("description") or "", "html.parser").get_text(" ", strip=True)
    if not body:
        raise RateLimitError("Empty iBegin description")
    return body, ""
