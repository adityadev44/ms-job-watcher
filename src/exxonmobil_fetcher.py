"""ExxonMobil's public India careers search."""
from _successfactors_pages import india_jobs
from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://jobs.exxonmobil.com"


class ExxonMobilBoard(Board):
    def load(self, timeout):
        return india_jobs(get, _BASE, "%b %d, %Y", timeout, prefix="/ExxonMobil/job/")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        detail = soup.select_one(".jobdescription")
        if not detail or not (body := detail.get_text(" ", strip=True)):
            raise RateLimitError("ExxonMobil description missing")
        return body, ""


_board = ExxonMobilBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
