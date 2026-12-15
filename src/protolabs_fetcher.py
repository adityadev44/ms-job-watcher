"""Protolabs vacancies from its public Lever careers board."""
from gcc_public_boards import Lever, RateLimitError

_board = Lever("protolabs")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
