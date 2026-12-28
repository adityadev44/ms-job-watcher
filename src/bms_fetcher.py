"""Bristol Myers Squibb India jobs from its public Workday board."""
from _workday_directory import IndiaOffices
from gcc_public_boards import RateLimitError

_board = IndiaOffices("bristolmyerssquibb.wd5", "bristolmyerssquibb", "BMS")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
