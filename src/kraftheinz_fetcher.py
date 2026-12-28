"""Kraft Heinz India jobs from its public Eightfold careers site."""
from _index_boards import EightfoldSearch
from gcc_public_boards import RateLimitError

_board = EightfoldSearch("https://jobs.kraftheinz.com", "kraftheinz.com")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
