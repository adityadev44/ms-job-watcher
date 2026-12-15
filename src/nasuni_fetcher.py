"""Nasuni's Greenhouse board, embedded in its official careers site."""

from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse("nasuni")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
