"""Thermo Fisher Scientific India postings on the official Phenom board."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers("https://jobs.thermofisher.com/global/en/search-results", {"keywords": "India", "sortBy": "Most recent"})
_board.job_base = "https://jobs.thermofisher.com/global/en/job"
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
