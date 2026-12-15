"""Backbase's official Greenhouse jobs board."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse("workatbackbase")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
