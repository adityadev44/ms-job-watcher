"""Official India jobs on search.jobs.barclays."""
from _bank_radancy import BankIndia, RateLimitError

_board = BankIndia("barclays", "search.jobs.barclays", 13015)
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
enrich_candidate = _board.enrich_candidate
