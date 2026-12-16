"""Zendesk careers directory with on-demand descriptions."""
from _workday_directory import Directory, RateLimitError

_board = Directory("zendesk.wd1", "zendesk", "zendesk")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
