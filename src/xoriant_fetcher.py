"""Official Xoriant Phenom India search, with strict India location validation."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers("https://careers.xoriant.com/in/en/search-results", {"sortBy": "Most recent"})
_board.job_base = "https://careers.xoriant.com/in/en/job"
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
