"""Acron Aviation India jobs from its public Lever board."""
from gcc_public_boards import Lever, RateLimitError

_board = Lever('acronaviation')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
