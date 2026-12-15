"""Thales official India job search."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers(
    "https://careers.thalesgroup.com/global/en/search-results", {"qcountry": "India"}
)
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
