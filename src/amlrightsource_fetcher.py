"""AML RightSource India jobs from its public Workday board."""
from _workday_directory import IndiaOffices
from gcc_public_boards import RateLimitError

_board = IndiaOffices("amlrightsource.wd1", "amlrightsource", "amlrightsource")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
