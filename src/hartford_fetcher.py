"""Hartford's official India location directory and structured job pages."""
import json
import re
from functools import lru_cache

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import text

_BASE = "https://www.jointhehartford.com"


@lru_cache(maxsize=2)
def _inventory(timeout):
    jobs = {}
    total = None
    for category in ("", "information-technology/", "quality/", "data-engineering/", "agile/"):
        for page in range(1, 101):
            url = _BASE + f"/jobs/{category}in-telangana/" + (f"?page_jobs={page}" if page > 1 else "")
            soup = BeautifulSoup(get(url, timeout).content, "html.parser")
            count = soup.select_one("h2 strong")
            if not count or not count.get_text(strip=True).isdigit():
                raise RateLimitError("Hartford missing total")
            if total is None:
                total = int(count.get_text(strip=True))
            for link in soup.select('a[href^="/job/"]:has(dl)'):
                fields = {dt.get_text(strip=True): dt.find_next_sibling("dd").get_text(strip=True)
                          for dt in link.select("dt")}
                location = fields.get("Location:", "")
                ref = re.fullmatch(r"(R\d+)(?:-\d+)?", fields.get("Job Ref:", ""))
                title = link.select_one("h3")
                if not ref or not title or not location.endswith(", IN"):
                    raise RateLimitError("Hartford invalid India listing")
                jobs[ref[1]] = dict(id=ref[1], title=title.get_text(strip=True),
                                    application_url=_BASE + link["href"], posting_date="",
                                    location=location.removesuffix(", IN") + ", India")
            if len(jobs) == total:
                return list(jobs.values()), total
            if not soup.select_one(f'a[href="?page_jobs={page+1}"]'):
                break
    return list(jobs.values()), total


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    jobs, total = _inventory(timeout)
    if start >= len(jobs) and len(jobs) != total:
        raise RateLimitError(f"Hartford returned {len(jobs)} of {total} India jobs")
    return jobs[start:start + num]


def fetch_job_description(application_url, timeout=20):
    soup = BeautifulSoup(get(application_url, timeout).content, "html.parser")
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            if body := text(data.get("description")):
                return body, (data.get("datePosted") or "")[:10]
    raise RateLimitError("Hartford missing JobPosting description")
