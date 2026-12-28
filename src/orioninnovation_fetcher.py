"""Orion Innovation India jobs from its public Greenhouse board."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse('orioninnovation')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
