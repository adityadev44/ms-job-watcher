"""Altimetrik India jobs from its public RippleHire site."""
from _ripplehire import RippleHire
from gcc_public_boards import RateLimitError

_board = RippleHire("altimetrik", "SWCslMw2ct8eSm7LyqVb")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
