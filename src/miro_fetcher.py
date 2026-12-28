"""Miro official Greenhouse inventory, linked from miro.com/careers/open-positions."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse('realtimeboardglobal')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
