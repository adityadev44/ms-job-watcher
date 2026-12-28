"""DESRI India jobs from its public Rippling board."""
from _index_boards import RipplingBoard
from gcc_public_boards import RateLimitError

_board = RipplingBoard("desri-careers")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
