"""Clean Harbors India jobs from its public Oracle careers site."""
from _index_boards import OracleSite
from gcc_public_boards import RateLimitError

_board = OracleSite("epyc.fa.us2", "CLH-IN", india="300000000396369")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
