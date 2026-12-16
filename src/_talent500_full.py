"""Full job details for validated Talent500 India boards."""
from functools import lru_cache
from urllib.parse import quote, unquote, urlsplit

from bs4 import BeautifulSoup

from _talent500_common import RateLimitError, _API_BASE, _get


@lru_cache(maxsize=8)
def _inventory(company, timeout):
    # Talent500 ignores offset, so fetch the board in one request.
    payload = _get(f"{_API_BASE}/api/v3/jobs/search/",
                   {"company_slug": company, "offset": 0, "size": 200},
                   timeout).json()
    rows = payload.get("data") if isinstance(payload, dict) else None
    total = payload.get("total") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not isinstance(total, int) or len(rows) != total:
        raise RateLimitError(f"{company} Talent500 inventory is incomplete")
    jobs = []
    for row in rows:
        if (row.get("company") or {}).get("slug") != company:
            raise RateLimitError(f"{company} Talent500 inventory contains another employer")
        # Search retains inactive rows whose detail endpoint returns HTTP 204.
        if row.get("is_active") is False:
            continue
        if (row.get("country") or {}).get("country_code") != "IN":
            continue
        slug = row.get("slug")
        title = row.get("title_alias_1") or row.get("title")
        job_id = row.get("job_code")
        if slug and title and job_id:
            jobs.append({
                "id": job_id, "title": title,
                "location": ", ".join(filter(None, [row.get("location"), "India"])),
                "posting_date": "",
                "application_url": f"https://talent500.com/jobs/{company}/{quote(slug, safe='')}/",
            })
    return jobs


def fetch_company_jobs(company, *, num, start, timeout):
    return [job.copy() for job in _inventory(company, timeout)[start:start + num]]


def fetch_company_description(company, application_url, timeout):
    path = urlsplit(application_url).path
    slug = quote(unquote(path.rstrip("/").rsplit("/", 1)[-1]), safe="")
    job = _get(f"{_API_BASE}/api/jobs/{slug}/", {}, timeout).json()
    if not isinstance(job, dict) or (job.get("company") or {}).get("slug") != company:
        raise RateLimitError(f"{company} Talent500 detail did not identify the employer")
    description = BeautifulSoup(job.get("description") or "", "html.parser").get_text(" ", strip=True)
    return description, (job.get("published_at") or "")[:10]
