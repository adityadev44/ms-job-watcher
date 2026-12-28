"""Riveron India jobs from its public Ashby board."""
from collaboration_saas_boards import Ashby
from gcc_public_boards import RateLimitError

_board = Ashby('riveron')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
