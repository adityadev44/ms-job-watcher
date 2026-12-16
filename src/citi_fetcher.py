"""Official India jobs on jobs.citi.com."""
from _bank_radancy import BankIndia, RateLimitError

_board = BankIndia("citi", "jobs.citi.com", 287)
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
enrich_candidate = _board.enrich_candidate
