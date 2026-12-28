"""Aperam India jobs from its public Oracle careers site."""
from _index_boards import OracleSite
from gcc_public_boards import RateLimitError

_board = OracleSite("hdhy.fa.em3", "AperamCareerSite")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
