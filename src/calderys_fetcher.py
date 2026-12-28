"""Calderys India jobs from its public Oracle careers site."""
from _index_boards import OracleSite
from gcc_public_boards import RateLimitError

_board = OracleSite("egmk.fa.us6", "CX")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
