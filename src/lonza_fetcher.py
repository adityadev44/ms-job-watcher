"""Official Workday India careers board."""
from _gcc_workday_html import IndiaWorkdayHTML, RateLimitError

_board = IndiaWorkdayHTML("lonza", "lonza.wd3", "lonza_careers")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
