"""Vontier India jobs from its public Dayforce board."""
from _index_boards import Dayforce
from gcc_public_boards import RateLimitError

_board = Dayforce("vontier", "CANDIDATEPORTAL")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
