"""franklintempleton India postings and job descriptions on the official Phenom board."""
from _phenom_india import IndiaCareers, RateLimitError

_BASE = "https://careers.franklintempleton.com/us/en"
_board = IndiaCareers(_BASE + "/search-results", {"keywords": "India", "sortBy": "Most recent"})
_board.job_base = _BASE + "/job"

fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
