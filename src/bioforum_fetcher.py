"""Bioforum India jobs from its public BambooHR board."""
from _index_boards import BambooHR
from gcc_public_boards import RateLimitError

_board = BambooHR("bioforum")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
