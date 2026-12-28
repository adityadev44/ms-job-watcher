"""Leidos India jobs from its public Radancy careers site."""
from _index_boards import RadancyIndia
from gcc_public_boards import RateLimitError

_board = RadancyIndia("https://careers.leidos.com", "46819")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
