"""Cognyte India jobs from its public Comeet page."""
from _index_boards import Comeet
from gcc_public_boards import RateLimitError

_board = Comeet("cognyte", "F2.009")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
