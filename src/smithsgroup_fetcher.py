"""Smiths Group (John Crane) India jobs from its public SmartRecruiters board."""
from _index_boards import SmartRecruiters
from gcc_public_boards import RateLimitError

_board = SmartRecruiters("SmithsGroup2")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
