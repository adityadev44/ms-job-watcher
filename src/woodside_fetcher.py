"""Woodside Energy India jobs from its public SuccessFactors careers site."""
from _index_boards import SuccessFactorsPage
from gcc_public_boards import RateLimitError

_board = SuccessFactorsPage("https://careers.woodside.com.au")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
