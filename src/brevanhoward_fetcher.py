"""Brevan Howard India jobs from its public Phenom careers site."""
from _phenom_india import IndiaCareers
from gcc_public_boards import RateLimitError

_board = IndiaCareers("https://careers.brevanhoward.com/gb/en/search-results", {"s": 1})
_board.job_base = "https://careers.brevanhoward.com/gb/en/job"
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
