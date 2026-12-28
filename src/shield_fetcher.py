"""SHIELD India jobs from its public Workable board."""
from _index_boards import Workable
from gcc_public_boards import RateLimitError

_board = Workable("shield-1")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
