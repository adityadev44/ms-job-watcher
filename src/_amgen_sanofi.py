"""Official India location pages shared by Amgen and Sanofi (Radancy)."""
import json
import re
from functools import lru_cache
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import text


class IndiaJobs:
    def __init__(self, slug, domain, org):
        self.slug = slug
        self.url = f"https://{domain}/en/location/india-jobs/{org}/1269750/2"

    @lru_cache(maxsize=100)
    def _page(self, page, timeout):
        url = self.url if page == 1 else f"{self.url}/{page}"
        soup = BeautifulSoup(get(url, timeout).text, "html.parser")
        results = soup.select_one("#search-results")
        if not results or results.get("data-current-page") != str(page) or results.get("data-facet-term") != "1269750":
            raise RateLimitError(f"{self.slug}: missing or incorrect India results page {page}")
        try:
            total = int(results["data-total-job-results"])
            size = int(results["data-records-per-page"])
        except (KeyError, ValueError) as exc:
            raise RateLimitError(f"{self.slug}: invalid pagination") from exc
        jobs = {}
        for link in results.select('a[data-job-id][href^="/en/job/"]'):
            title = link.select_one("h2, h3")
            location = ", ".join(filter(None, (el.get_text(" ", strip=True) for el in link.select(".job-location"))))
            location = location.removeprefix("Location: ").strip()
            if location.casefold() == "multiple locations":
                places = self._detail(urljoin(self.url, link["href"]), timeout).get("jobLocation", [])
                if isinstance(places, dict):
                    places = [places]
                location = "; ".join(
                    f"{address.get('addressLocality', '')}, India"
                    for address in (place.get("address", {}) for place in places)
                    if address.get("addressCountry") in ("India", "IN")
                )
            if not title or not re.search(r"\bIndia\b", location, re.I):
                continue
            identifier = f"{self.slug}-{link['data-job-id']}"
            jobs[identifier] = {
                "id": identifier,
                "title": title.get_text(" ", strip=True),
                "location": location,
                "application_url": urljoin(self.url, link["href"]),
                "posting_date": "",
            }
        if size <= 0 or len(jobs) != min(size, total - (page - 1) * size):
            raise RateLimitError(f"{self.slug}: incomplete results on page {page}")
        return list(jobs.values()), total, size

    def fetch_jobs(self, keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        _, total, size = self._page(1, timeout)
        end = min(start + num, total)
        if start >= end:
            return []
        rows = []
        for page in range(start // size + 1, (end - 1) // size + 2):
            rows.extend(self._page(page, timeout)[0])
        return rows[start % size:start % size + end - start]

    @lru_cache(maxsize=32)
    def _detail(self, application_url, timeout):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        identifier = application_url.rstrip("/").split("/")[-1]
        if soup.find(attrs={"data-selector-name": "jobdetails", "data-job-id": identifier}):
            for script in soup.select('script[type="application/ld+json"]'):
                try:
                    # Citi publishes literal tabs in JobPosting description strings.
                    data = json.loads(script.get_text(), strict=False)
                except ValueError:
                    continue
                if isinstance(data, dict) and data.get("@type") == "JobPosting":
                    return data
        raise RateLimitError(f"{self.slug}: missing or mismatched job details")

    def fetch_job_description(self, application_url, timeout=20):
        data = self._detail(application_url, timeout)
        body = text(data.get("description"))
        if not body:
            raise RateLimitError(f"{self.slug}: empty job description")
        return body, (data.get("datePosted") or "")[:10]
