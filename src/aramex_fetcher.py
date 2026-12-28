"""Aramex India jobs from its public SuccessFactors careers site."""
from _index_boards import SuccessFactorsSearch
from gcc_public_boards import RateLimitError

_board = SuccessFactorsSearch("https://careers.aramex.com")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
