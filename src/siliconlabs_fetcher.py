"""Silicon Labs India jobs from its public Workday board."""
from _workday_directory import IndiaOffices
from gcc_public_boards import RateLimitError

_board = IndiaOffices("silabs.wd1", "silabs", "SiliconlabsCareers")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
