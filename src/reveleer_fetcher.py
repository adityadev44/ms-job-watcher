"""Reveleer India jobs from its public Breezy board."""
from _index_boards import Breezy
from gcc_public_boards import RateLimitError

_board = Breezy("reveleer")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
