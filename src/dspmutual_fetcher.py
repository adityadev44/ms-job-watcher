"""DSP Mutual Fund India jobs from its public Skima careers site."""
from bs4 import BeautifulSoup

from _index_boards import _collect, _job, _places
from gcc_public_boards import Board, RateLimitError, get

_API = "https://api.skima.ai/employer/api/v1/jobs/view_published_jobs"
_BASE = "https://dspimcareers.skima.ai"
_PAGE = 10


def _place(name):
    # Nationwide postings carry the literal text "None".
    return "" if name in (None, "None") else name


class SkimaBoard(Board):
    def _page(self, offset, timeout):
        data = get(_API, timeout, params={
            "domain": "dspimcareers", "page": offset // _PAGE + 1, "limit": _PAGE}).json()
        if data["status"] != "success":
            raise RateLimitError("DSP job list unavailable")
        rows = [_job(row["uuid"], row["title"], _places([_place(row.get("location"))]), f"{_BASE}/{row['uuid']}")
                for row in data["data"]]
        return rows, data["meta"]["total_data_count"], [row["id"] for row in rows]

    def load(self, timeout):
        return _collect(lambda offset: self._page(offset, timeout))

    def fetch_job_description(self, application_url, timeout=20):
        panel = BeautifulSoup(get(application_url, timeout).content, "html.parser").select_one(".job-description-panel")
        body = panel.get_text(" ", strip=True) if panel else ""
        if not body:
            raise RateLimitError("DSP job description missing")
        return body, ""


_board = SkimaBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
