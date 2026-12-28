"""TestingXperts India jobs from its own openings page."""
import re

from bs4 import BeautifulSoup

from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, india_location, target_offices

_JOBS = "https://www.testingxperts.com/job-openings/"


class TestingXpertsBoard(Board):
    __test__ = False

    def load(self, timeout):
        boxes = BeautifulSoup(get(_JOBS, timeout).text, "html.parser").select(".job-box")
        if not boxes:
            # The page has no reliable empty state, so no cards means it changed.
            raise RateLimitError("TestingXperts openings missing")
        jobs = []
        for box in boxes:
            url = box.select_one("a[href]")["href"]
            slug = url.rstrip("/").rsplit("/", 1)[-1]
            if not url.startswith(_JOBS) or not re.fullmatch(r"[a-z0-9-]+", slug):
                raise RateLimitError("Invalid TestingXperts vacancy link")
            label = next(h for h in box.select("h4") if h.get_text(strip=True) == "Location")
            location = india_location(target_offices(label.find_next_sibling("p").get_text(" ", strip=True)))
            if location:
                jobs.append({"id": slug, "title": box.select_one(".role-box h4").get_text(" ", strip=True),
                             "location": location, "application_url": url, "posting_date": ""})
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        body = BeautifulSoup(get(application_url, timeout).text, "html.parser").select_one(".job-desc-wrap")
        if not body or not body.get_text(strip=True):
            raise RateLimitError("TestingXperts job description missing")
        return body.get_text(" ", strip=True), ""


_board = TestingXpertsBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
