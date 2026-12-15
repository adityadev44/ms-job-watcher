"""Cyderes openings on its official Lever careers board."""
from gcc_public_boards import Lever, RateLimitError

_board = Lever("cyderes")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
