"""Boston Consulting Group India postings on the official Phenom board."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers("https://careers.bcg.com/global/en/search-results", {"keywords": "India", "sortBy": "Most recent"})
_board.job_base = "https://careers.bcg.com/global/en/job"
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
