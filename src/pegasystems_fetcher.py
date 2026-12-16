"""Pega's public careers listings and detail pages."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://www.pega.com"
_SEARCH = _BASE + "/about/careers/job-listings"


class PegaBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        for page in range(25):
            soup = BeautifulSoup(get(_SEARCH, timeout, params={"page": page} if page else {}).text, "html.parser")
            results = soup.select_one(".js-search-results")
            if results is None:
                raise RateLimitError("Pega vacancy inventory missing")
            cards = results.select(".c-bolt-card-replacement")
            if not cards:
                raise RateLimitError("Pega vacancy page has no cards")
            for card in cards:
                link = card.select_one(".c-bolt-card-replacement__link")
                title = card.select_one("h3")
                match = re.match(r"/about/careers/(\d+)/", link["href"])
                if not match or match[1] in seen:
                    raise RateLimitError("Missing or repeated Pega vacancy ID")
                seen.add(match[1])
                location = re.search(r"Location:\s*(.+)$", card.get_text(" ", strip=True))
                if location and re.match(r"India\b", location[1]):
                    jobs.append({"id": match[1], "title": title.get_text(" ", strip=True),
                                 "location": location[1], "posting_date": "",
                                 "application_url": urljoin(_BASE, link["href"])})
            if not results.select_one("button.js-search-load-more"):
                return jobs
        raise RateLimitError("Pega pagination limit exceeded")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for block in soup.select("main .c-text-block"):
            if block.find("h2", string=re.compile(r"Meet Our Team", re.I)):
                return block.get_text(" ", strip=True), ""
        raise RateLimitError("Pega vacancy description missing")


_board = PegaBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
