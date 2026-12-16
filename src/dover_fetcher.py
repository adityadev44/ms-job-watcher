"""Dover's old SuccessFactors search now redirects to the Dover Workday board."""
from _workday_directory import Directory, RateLimitError

_board = Directory("dover.wd103", "dover", "Dover")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
