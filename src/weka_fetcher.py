"""WEKA's Greenhouse board, whose published jobs feed the official careers site."""

from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse("wekatest")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
