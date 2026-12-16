"""GE Vernova India jobs from its public Paradox careers pages."""
import json

from bs4 import BeautifulSoup

from _paradox_india import ParadoxIndia
from gcc_public_boards import RateLimitError, get, text

_BASE = "https://careers.gevernova.com"


class GEVernovaBoard(ParadoxIndia):
    base = _BASE
    identifier = "requisitionID"

    def get_page(self, number, timeout, attempt):
        if attempt:
            return get(_BASE + "/jobs", timeout, params={"location_name": "India", "location_type": 4, "page_number": number})
        return get(_BASE + "/jobs", timeout, params={"filter[country][0]": "India", "lang": "en", "page_number": number})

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
