"""Public latentview vacancies on Darwinbox Candidate V2."""
from _darwinbox_public import CandidateBoard, RateLimitError

_board = CandidateBoard("latentview")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
