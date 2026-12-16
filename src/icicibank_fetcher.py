"""Read ICICI Bank's rendered public listing and job details."""
import re
from functools import lru_cache
from _playwright_startup import STARTUP_LOCK
from deferred_source_http import RateLimitError

_BASE = "https://careers.icici.bank.in/CareerApplicant/Career"
_NON_INDIA_TOKENS = ("dubai", "bahrain", "hong kong", "singapore", "london", "new york", "usa")


def _read_browser(url, timeout, handler):
    from playwright.sync_api import sync_playwright
    with STARTUP_LOCK:
        runtime = sync_playwright().start()
    try:
        browser = runtime.firefox.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_default_timeout(timeout * 1000)
            page.goto(url, wait_until="domcontentloaded")
            return handler(page)
        finally:
            browser.close()
    finally:
        runtime.stop()


def _read_list(page):
    jobs, seen = [], set()
    cards = page.locator(".img__wrap")
    for number in range(1, 51):
        cards.first.wait_for()
        rows = cards.evaluate_all("""els => els.map(el => [
            el.querySelector('a[href*="job-details/"]').href,
            el.querySelector('p').textContent,
            Array.from(el.querySelectorAll('tr')).find(row => row.textContent.includes('Location')).lastElementChild.textContent
        ])""")
        for url, title, location in rows:
            identifier = url.rsplit("/", 1)[-1]
            if not identifier.isdigit() or identifier in seen or not url.startswith(_BASE + "/job-details/"):
                raise RateLimitError("Unexpected or repeated ICICI posting")
            seen.add(identifier)
            if any(token in location.lower() for token in _NON_INDIA_TOKENS):
                continue
            if not re.search(r"\bindia\b", location, re.I):
                location = location.strip() + ", India"
            jobs.append({"id": identifier, "title": title.strip(), "location": location.strip(),
                         "posting_date": "", "application_url": url})
        next_link = page.locator(f'.cust-page-link[aria-label="Page {number+1}"]')
        if not next_link.count():
            return jobs
        next_link.first.click()
        page.wait_for_function("""old => document.querySelector('.img__wrap a[href*="job-details/"]')?.href !== old""",
                               arg=rows[0][0])
    raise RateLimitError("ICICI pagination exceeded safety limit")


@lru_cache(maxsize=2)
def _inventory(timeout):
    return _read_browser(_BASE + "/job-listing/", timeout, _read_list)


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return _inventory(timeout)[start:start+num]


def fetch_job_description(application_url, timeout=20):
    def detail(page):
        page.wait_for_function("() => document.querySelector('.job-details-desc .container')?.innerText.length > 300")
        return page.locator(".job-details-desc .container").first.inner_text().strip(), ""
    return _read_browser(application_url, timeout, detail)
