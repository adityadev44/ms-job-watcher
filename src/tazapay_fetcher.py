"""Tazapay India jobs from its public Zoho Recruit site."""
from _zoho_careers import ZohoCareers
from gcc_public_boards import RateLimitError

_board = ZohoCareers("https://tazapay.zohorecruit.in")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
