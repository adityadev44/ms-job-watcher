"""India location pages and requisition IDs for two Radancy bank sites."""
import re
from functools import lru_cache

from bs4 import BeautifulSoup

from _amgen_sanofi import IndiaJobs
from deferred_source_http import RateLimitError, get
from gcc_public_boards import text


class BankIndia(IndiaJobs):
    def __init__(self, slug, domain, org):
        super().__init__(slug, domain, org)
        self.url = self.url.replace("/en/location/", "/location/")
        self.base = f"https://{domain}"
        self.seen = {}

    @lru_cache(maxsize=100)
    def _page(self, page, timeout):
        url = self.url if page == 1 else f"{self.url}/{page}"
        soup = BeautifulSoup(get(url, timeout).content, "html.parser")
        data = soup.select_one('#search-results[data-facet-term="1269750"]')
        if not data or data.get("data-current-page") != str(page):
            raise RateLimitError(f"{self.slug}: incorrect India page {page}")
        total = int(data["data-total-job-results"])
        size = int(data["data-records-per-page"])
        jobs = []
        for link in data.select('a[data-job-id][href^="/job/"]'):
            card = link.find_parent("li") if self.slug == "citi" else link.parent
            place = card.select_one(".sr-job-location, .job-location")
            location = place.get_text(" ", strip=True) if place else ""
            if "india" not in location.casefold():
                location += ", India"
            key = link["data-job-id"]
            if self.seen.setdefault(key, page) != page:
                raise RateLimitError(f"{self.slug}: overlapping pages")
            jobs.append(dict(id=key, title=link.get_text(" ", strip=True), location=location,
                             application_url=self.base + link["href"], posting_date=""))
        if size <= 0 or len({j["id"] for j in jobs}) != min(size, total - (page - 1) * size):
            raise RateLimitError(f"{self.slug}: incomplete page {page}")
        return jobs, total, size

    def enrich_candidate(self, job, timeout=15):
        data = self._detail(job["application_url"], timeout)
        key = str((data.get("identifier") or {}).get("value", ""))
        places = data.get("jobLocation") or []
        if isinstance(places, dict):
            places = [places]
        cities = [addr["addressLocality"] for place in places
                  if (addr := place.get("address", {})).get("addressCountry") in ("India", "IN")
                  and addr.get("addressLocality")]
        body = text(data.get("description"))
        if not cities or not body or not re.fullmatch(r"(?:JR-)?\d+", key):
            raise RateLimitError(f"{self.slug}: missing ID, India city or description")
        return dict(job, id=key, location=", ".join(cities + ["India"]),
                    description=body, posting_date=(data.get("datePosted") or "")[:10])
