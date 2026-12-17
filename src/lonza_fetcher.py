"""Official Workday India careers board."""
from _employer_sitemap import recover_on_throttle
from _gcc_workday_html import IndiaWorkdayHTML, RateLimitError

_board = IndiaWorkdayHTML("lonza", "lonza.wd3", "lonza_careers")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description


fetch_jobs = recover_on_throttle(fetch_jobs, "https://lonza.wd3.myworkdayjobs.com/Lonza_Careers", RateLimitError, path_id=True)
