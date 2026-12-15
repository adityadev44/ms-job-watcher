"""Deepwatch's dedicated India board linked from deepwatch.com/jobs-india/."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse("deepwatchindia")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
