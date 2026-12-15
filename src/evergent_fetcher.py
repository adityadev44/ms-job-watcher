"""Evergent's employer-linked Topgrading job inventory."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, india_location


_BOARD_URL = "https://evergent.topgradingonline.com/job_openings"


class EvergentBoard(Board):
    def load(self, timeout):
        soup = BeautifulSoup(get(_BOARD_URL, timeout).text, "html.parser")
        listing = soup.select_one("ul.job-openings")
        if listing is None:
            raise RateLimitError("Evergent list missing")
        rows = listing.select("li.job")
        if not rows:
            raise RateLimitError("Evergent inventory has no recognizable rows")
        jobs = []
        for row in rows:
            title = row.select_one("h2")
            place = row.select_one("p")
            link = row.select_one('a[href]')
            if not all((title, place, link)):
                raise RateLimitError("Incomplete Evergent row")
            path = link["href"]
            if not re.fullmatch(r"/job_openings/[a-zA-Z0-9-]+", path):
                raise RateLimitError("Unexpected Evergent listing URL")
            location = india_location(place.get_text(" ", strip=True))
            if location:
                jobs.append({
                    "id": path.rsplit("/", 1)[-1],
                    "title": title.get_text(" ", strip=True),
                    "location": location,
                    "posting_date": "",
                    "application_url": urljoin(_BOARD_URL, path),
                })
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one("main .markdown")
        if not detail or not detail.get_text(strip=True):
            raise RateLimitError("Evergent description missing")
        return detail.get_text(" ", strip=True), ""


_board = EvergentBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
