"""India jobs from jobs.sanofi.com."""
from _amgen_sanofi import IndiaJobs, RateLimitError

_board = IndiaJobs("sanofi", "jobs.sanofi.com", 2649)
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
