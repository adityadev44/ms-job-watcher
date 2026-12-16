"""Virtusa public India job search and descriptions rendered by Firefox."""
import atexit
import re
from functools import lru_cache

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
    from _playwright_startup import STARTUP_LOCK
    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    _PLAYWRIGHT_AVAILABLE = False

class RateLimitError(Exception):
    """Raised on 429/500, persistent network failure, or a missing browser for description fetch."""


# ---------------------------------------------------------------------------
# Browser singleton — Firefox, reused across all description fetches
# ---------------------------------------------------------------------------

_pw = None
_browser = None


def _ensure_browser() -> None:
    global _pw, _browser
    if not _PLAYWRIGHT_AVAILABLE:
        raise RateLimitError(
            "playwright not installed — run: pip install playwright && "
            "playwright install firefox"
        )
    if _browser is None:
        with STARTUP_LOCK:
            _pw = sync_playwright().start()
            try:
                _browser = _pw.firefox.launch(headless=True)
            except Exception:
                # A failed launch (e.g. a stale/wrong-build cached browser)
                # must not leave `_pw` pointing at a live, never-stopped
                # Playwright instance -- a caller-level retry would then
                # call sync_playwright().start() again on the SAME thread
                # while the leaked instance's own dispatcher loop is still
                # alive, which fails with the unrelated-looking "Sync API
                # inside the asyncio loop" error and masks the real cause.
                _pw.stop()
                _pw = None
                raise
        atexit.register(_shutdown_browser)


def _shutdown_browser() -> None:
    global _pw, _browser
    try:
        if _browser:
            _browser.close()
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _browser = None
    _pw = None


_BASE = "https://www.virtusa.com/careers/job-search/global/en"


@lru_cache(maxsize=40)
def _list_page(offset, timeout):
    _ensure_browser()
    page = _browser.new_page()
    try:
        page.set_default_timeout(timeout * 1000)
        page.goto(f"{_BASE}/search-results?keywords=india&sortBy=Most%20recent&from={offset}",
                  wait_until="domcontentloaded")
        links = page.locator('h3 a[data-ph-at-id="job-link"]')
        links.first.wait_for()
        rows = links.evaluate_all("""els => els.map(a => [
            a.href, a.innerText, a.parentElement.parentElement.parentElement.innerText
        ])""")
        jobs = []
        for index, (url, title, card) in enumerate(rows):
            place = re.search(r"Location:\s*([^\n]+)", card)
            if not place and "Available in" in card:
                link = links.nth(index)
                container = link.locator("../../..")
                container.locator("button").first.evaluate("el => el.click()")
                container.get_by_text(re.compile(r"India", re.I)).last.wait_for(timeout=5000)
                card = container.inner_text()
                place = re.search(r"([^\n]+India)", card)
            if not url.startswith(_BASE + "/job/") or not place or not title.strip():
                raise RateLimitError(f"Unexpected Virtusa result {url} {title} {card}")
            if re.search(r"\bIndia\b", place[1], re.I):
                jobs.append({"id": url.split("/job/")[1].split("/")[0],
                             "title": title.strip(), "location": place[1].strip(),
                             "application_url": url, "posting_date": ""})
        return jobs
    finally:
        page.close()


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    try:
        # Search offsets refer to raw cards, while the matcher requests
        # offsets in the unique India list. Adjacent pages can overlap.
        jobs = {}
        repeats = 0
        for pos in range(0, 400, 10):
            rows = _list_page(pos, timeout)
            before = len(jobs)
            for row in rows:
                jobs.setdefault(row["id"], row)
            if len(jobs) >= start + num:
                return list(jobs.values())[start:start + num]
            repeats = repeats + 1 if len(jobs) == before else 0
            if repeats >= 3:
                raise RateLimitError("Virtusa pagination stopped advancing")
        raise RateLimitError("Virtusa exceeded pagination safety limit")
    except Exception as exc:
        raise RateLimitError(f"Virtusa India search failed: {exc}") from exc


def fetch_job_description(application_url, timeout=20):
    _ensure_browser()
    page = _browser.new_page()
    try:
        page.set_default_timeout(timeout * 1000)
        page.goto(application_url, wait_until="domcontentloaded")
        body = page.locator(".phw-job-description").first.inner_text().strip()
        if not body:
            raise RateLimitError("Missing Virtusa job description")
        return body, ""
    finally:
        page.close()
