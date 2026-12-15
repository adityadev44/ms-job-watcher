"""Saviynt's public Lever board, linked by the employer careers page."""

from gcc_public_boards import Lever, RateLimitError

_board = Lever("saviynt")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
