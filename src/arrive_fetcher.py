"""Arrive mobility openings from the employer's Ashby board."""
from collaboration_saas_boards import Ashby, RateLimitError

_board = Ashby("arrive")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
