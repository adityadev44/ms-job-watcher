"""Public ashokleyland vacancies on Darwinbox Candidate V2."""
from _darwinbox_public import CandidateBoard, RateLimitError

_board = CandidateBoard("ashokleyland", "a61cb038c35a54")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
