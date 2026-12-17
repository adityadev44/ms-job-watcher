"""India jobs from Kyndryl's official Avature marketplace."""
import re
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup
from playwright.sync_api import Error, sync_playwright

from _playwright_startup import STARTUP_LOCK
from deferred_source_http import RateLimitError, get

_SEARCH = "https://kyndryl.avature.net/en_US/careersmarketplace/SearchJobs?12093=38218&listFilterMode=1"
_DETAIL = "https://kyndryl.avature.net/careersmarketplace/JobDetail/"
_jobs = {}
_keys = {}
_error = None
_loaded = False


def _collect(data):
    if not data["isFiltered"]:
        raise RateLimitError("Kyndryl India filter missing")
    for row, links in zip(data["results"], data["links"], strict=True):
        fields = row["fields"]
        key = fields["req"]["stringValue"]
        url = links["detailPage"]
        title = fields["name"]["stringValue"]
        location = fields["schemaField_3_146_3"]["stringValue"]
        if (not re.fullmatch(r"R-\d+", key) or not title or not location
                or not url.startswith(_DETAIL) or not url.endswith("/" + str(row["id"]))):
            raise RateLimitError("Invalid Kyndryl listing")
        # Country filter 38218 also returns internal Indian office codes.
        if "india" not in location.lower():
            location += ", India"
        _keys[url] = key
        _jobs[key] = dict(id=key, title=title, location=location, application_url=url,
                          posting_date=fields["postedDate"]["stringValue"][:10])


def _load(timeout):
    with STARTUP_LOCK:
        driver = sync_playwright().start()
    try:
        page = driver.chromium.launch().new_page()
        page.set_default_timeout(timeout * 1000)
        with page.expect_response("**/_portalList?*") as first:
            page.goto(_SEARCH, wait_until="domcontentloaded")
        data = first.value.json()
        total = int(data["total"])
        _collect(data)
        if len(_jobs) == total:
            return
        # The site's optional-cookie choice reloads the first page.
        reject = page.locator("#cookies-reject-all-button")
        if reject.is_visible():
            with page.expect_response("**/_portalList?*") as refreshed:
                reject.click()
            refreshed.value.finished()
        offset = len(data["results"])
        for number in range(2, 201):
            with page.expect_response("**/_portalList?*") as response:
                page.locator(f'button[data-page="{number}"][data-offset="{offset}"]').first.click()
            data = response.value.json()
            if int(data["offset"]) != offset or not data["results"]:
                raise RateLimitError("Kyndryl page did not advance")
            _collect(data)
            offset += len(data["results"])
            if offset >= total:
                break
        if len(_jobs) != total:
            raise RateLimitError(f"Kyndryl returned {len(_jobs)} unique jobs of {total}")
    finally:
        driver.stop()


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=30):
    global _loaded, _error
    if not _loaded:
        _loaded = True
        try:
            try:
                _load(timeout)
            except RuntimeError as exc:
                if "event loop" not in str(exc).lower() or _jobs:
                    raise
                # Playwright sync drivers are thread-affine. Retry once on
                # a fresh loop only if the first attempt collected nothing.
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(_load, timeout).result()
        except (RuntimeError, Error, RateLimitError, KeyError, TypeError, ValueError) as exc:
            _error = RateLimitError(f"Kyndryl inventory incomplete: {exc}")
    if start >= len(_jobs) and _error:
        raise _error
    return list(_jobs.values())[start:start + num]


def fetch_job_description(application_url, timeout=20):
    if application_url not in _keys:
        raise RateLimitError("Unknown Kyndryl posting")
    soup = BeautifulSoup(get(application_url, timeout).content, "html.parser")
    article = soup.select_one("article.description .article__content")
    if not article or _keys[application_url] not in soup.stripped_strings:
        raise RateLimitError("Missing or mismatched Kyndryl description")
    return article.get_text(" ", strip=True), ""
