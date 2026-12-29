"""Proximus group India jobs through its public Phenom search."""
from _index_boards import PhenomSearch
from gcc_public_boards import RateLimitError

_board = PhenomSearch("https://jobs.proximus.com", "PIHPROGB", "be", "en")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
