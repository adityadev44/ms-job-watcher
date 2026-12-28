"""Eudia India jobs from the Greenhouse board called by eudia.com/company/careers."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse('eudia')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
