"""Simplify Alpha India jobs from its own openings page."""
import re
from datetime import datetime

from bs4 import BeautifulSoup

from _index_boards import _places, _required
from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError

_BASE = "https://simplifyalpha.com"


class SimplifyAlphaBoard(Board):
    def load(self, timeout):
        soup = BeautifulSoup(get(_BASE + "/current-openings", timeout).text, "html.parser")
        paths = list(dict.fromkeys(a["href"] for a in soup.select('a[href^="/current-openings/"]')))
        # An empty list also fails if the page still shows posting cards.
        if not paths and (soup.select(".career-card") or not soup.select(".w-dyn-empty")):
            raise RateLimitError("Simplify Alpha openings missing")
        jobs = []
        for path in paths:
            page = BeautifulSoup(get(_BASE + path, timeout).text, "html.parser")
            meta = [part.get_text(" ", strip=True) for part in page.select(".job-meta > div")]
            if len(meta) != 3 or not page.select_one("h2"):
                raise RateLimitError(f"Simplify Alpha posting layout changed: {path}")
            if re.search(r"\bIndia\b", meta[2]):
                body = " ".join(part.get_text(" ", strip=True) for part in page.select(".w-richtext"))
                jobs.append(self.entry(
                    path.rsplit("/", 1)[-1], page.select_one("h2").get_text(" ", strip=True), _places([meta[2]]),
                    _BASE + path, _required(body), datetime.strptime(meta[0], "%B %d, %Y").date().isoformat()))
        return jobs


_board = SimplifyAlphaBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
