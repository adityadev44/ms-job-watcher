"""Tiger Analytics official current openings, with Zwayam description lookup."""
import html as html_mod
import re
import subprocess
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from closed_posting import check_zwayam_closure

_CAREERS_BASE = "https://careers.tigeranalytics.com"
_API_BASE = "https://public.zwayam.com"
_DETAIL_URL = f"{_API_BASE}/jobs-service/v1/jobs/careersite"
_COMPANY_ID = "16201"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{_CAREERS_BASE}/",
    "Origin": "https://careers.tigeranalytics.com",
}

# Module-level cache: filled once, reused for all keyword calls.
_india_cache: list[dict] = []


class RateLimitError(Exception):
    """Raised on 429 or persistent network failure."""


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html_mod.unescape(text)
    return " ".join(text.split())


def _parse_date(raw: str) -> str:
    """Convert 'DD-Mon-YYYY' (e.g. '24-Sep-2025') -> 'YYYY-MM-DD'."""
    if not raw:
        return ""
    try:
        return datetime.strptime(raw, "%d-%b-%Y").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _fill_cache(timeout=20):
    global _india_cache
    if _india_cache:
        return
    jobs, seen, skipped = [], set(), 0
    for page in range(1, 101):
        response = subprocess.run([
            "curl", "--silent", "--show-error", "--fail", "--max-time", str(timeout),
            "--data", f"action=get_tiger_india_jobs&page={page}&title=",
            "https://www.tigeranalytics.com/wp-admin/admin-ajax.php",
        ], check=True, capture_output=True, timeout=timeout + 2)
        soup = BeautifulSoup(response.stdout, "html.parser")
        rows = soup.select(".all-jobs-list-wrap")
        if not rows:
            raise RateLimitError("Tiger Analytics India inventory missing")
        for row in rows:
            url = row.select_one(".jobs-apply a")["href"]
            prefix = _CAREERS_BASE + "/#!/job-view/"
            slug = url.removeprefix(prefix)
            if not url.startswith(prefix) or not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
                # The public feed has carried probe rows with blank or off-site
                # links. Drop those rows, not the whole inventory.
                skipped += 1
                continue
            if url in seen:
                raise RateLimitError("Repeated Tiger Analytics posting")
            seen.add(url)
            cities = re.findall(r"\b(?:chennai|hyderabad|bangalore|bengaluru|pune|mumbai|delhi|gurgaon|gurugram|noida)\b", slug, re.I)
            jobs.append({"id": slug, "title": row.select_one(".jobs-title").get_text(strip=True),
                         "location": ", ".join([c.title() for c in cities] + ["India"]),
                         "posting_date": "", "application_url": url})
        if not soup.select_one(".career_pagination_next"):
            if skipped:
                print(f"[warn] Tiger Analytics: skipped {skipped} row(s) without a valid job link")
            if not jobs:
                raise RateLimitError("Tiger Analytics has no valid postings")
            _india_cache = jobs
            return
        time.sleep(.2)
    raise RateLimitError("Tiger Analytics pagination limit exceeded")


def fetch_jobs(
    keyword: str,
    location: str,
    *,
    num: int = 20,
    start: int = 0,
    sort_by: str = "date",
    timeout: int = 20,
) -> list[dict]:
    """Return a page of Tiger Analytics India jobs.

    Keywords are ignored — the shared title/skill filters in matcher.py do
    the real work. The full India pool is cached once (see _fill_cache).
    """
    _fill_cache(timeout=timeout)
    return _india_cache[start : start + num]


def fetch_job_description(
    application_url: str,
    timeout: int = 20,
) -> tuple[str, str]:
    """Return (description, posting_date) for a single Tiger Analytics job."""
    job_url = application_url.rsplit("/job-view/", 1)[-1]

    last_exc: Exception | None = None
    r = None
    for attempt in range(3):
        try:
            r = requests.post(
                _DETAIL_URL,
                headers={**_HEADERS, "Content-Type": "application/json"},
                json={
                    "jobUrl": job_url,
                    "externalSource": "CAREERSITE",
                    "campusUrl": "empty",
                    "companyId": _COMPANY_ID,
                },
                timeout=timeout,
            )
            if r.status_code == 429:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise RateLimitError("Tiger Analytics description: 429 rate-limited")
            check_zwayam_closure(r)
            r.raise_for_status()
            break
        except RateLimitError:
            raise
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RateLimitError(f"Tiger Analytics description fetch failed: {exc}") from exc

    if r is None:
        raise RateLimitError(f"Tiger Analytics description fetch: no response — {last_exc}")

    data = r.json()
    description = _strip_html(data.get("longDescription", ""))
    posting_date = _parse_date(data.get("createDate", "") or "")
    if not description or description == "Not Available":
        raise RateLimitError("Tiger Analytics posting has no description")
    return description, posting_date
