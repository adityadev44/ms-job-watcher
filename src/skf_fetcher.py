"""skf's public India careers search."""
from _successfactors_pages import india_jobs
from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://career.skf.com"


class SKFBoard(Board):
    def load(self, timeout):
        return india_jobs(get, _BASE, "%d %b %Y", timeout)

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one(".jobdescription")
        if not detail or not (body := detail.get_text(" ", strip=True)):
            raise RateLimitError("skf description missing")
        return body, ""


_board = SKFBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
