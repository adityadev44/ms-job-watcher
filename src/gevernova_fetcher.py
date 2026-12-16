"""GE Vernova India jobs from its public Paradox careers pages."""
import json
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, text

_BASE = "https://careers.gevernova.com"


class GEVernovaBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        for page in range(1, 51):
            response = get(_BASE + "/jobs", timeout, params={
                "location_name": "India", "location_type": 4, "page_number": page,
            })
            _, marker, payload = response.text.partition("window.__PRELOAD_STATE__ = ")
            if not marker:
                raise RateLimitError("GEVernova job search data missing")
            state = json.JSONDecoder().raw_decode(payload)[0]["jobSearch"]
            rows, total = state["jobs"], state["totalJob"]
            if not isinstance(rows, list) or not isinstance(total, int):
                raise RateLimitError("Invalid GEVernova inventory")
            for row in rows:
                key = row["requisitionID"]
                if not key or key in seen:
                    raise RateLimitError("GEVernova repeated a vacancy")
                seen.add(key)
                places = [", ".join(filter(None, (loc.get("city"), loc.get("state"), "India")))
                          for loc in row.get("locations", []) if loc.get("countryAbbr") == "IN"]
                if not places or row.get("isInternal") == "true":
                    continue
                url = urljoin(_BASE + "/", row["originalURL"])
                if urlsplit(url).netloc != "careers.gevernova.com" or not url.endswith("/job/" + key):
                    raise RateLimitError("Invalid GEVernova detail link")
                jobs.append({"id": key, "title": row["title"], "location": "; ".join(places),
                             "posting_date": "", "application_url": url})
            if len(seen) >= total:
                return jobs
            if not rows:
                raise RateLimitError("GEVernova inventory ended before the advertised total")
        raise RateLimitError("GEVernova page limit exceeded")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return text(data.get("description")), (data.get("datePosted") or "")[:10]
        raise RateLimitError("GEVernova JobPosting details missing")


_board = GEVernovaBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
