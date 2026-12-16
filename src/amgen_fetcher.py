"""India jobs from careers.amgen.com."""
from _amgen_sanofi import IndiaJobs, RateLimitError

_board = IndiaJobs("amgen", "careers.amgen.com", 87)
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
