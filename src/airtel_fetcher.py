"""Public airtel vacancies on Darwinbox Candidate V2."""
from _darwinbox_public import CandidateBoard, RateLimitError

_board = CandidateBoard("airtel")


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=45):
    """Allow for a slow initial Candidate V2 inventory response."""
    return _board.fetch_jobs(keyword, location, num=num, start=start, sort_by=sort_by, timeout=timeout)


fetch_job_description = _board.fetch_job_description
