"""Tenthpin India jobs from its public Trakstar board."""
from _index_boards import Trakstar
from gcc_public_boards import RateLimitError

_board = Trakstar("tenthpin")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
