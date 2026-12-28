"""Syneos Health India jobs from its public Workday board."""
from _gcc_workday_html import IndiaWorkdayHTML
from gcc_public_boards import RateLimitError

_board = IndiaWorkdayHTML('syneoshealth', 'syneoshealth.wd12', 'Syneos_Health_External_Site')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
