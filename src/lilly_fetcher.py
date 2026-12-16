"""Eli Lilly's public India careers board."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers("https://careers.lilly.com/us/en/india/")
_board.job_base = "https://careers.lilly.com/us/en/job"
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
