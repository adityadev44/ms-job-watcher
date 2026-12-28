"""UPS India jobs from its public Phenom careers site."""
from _phenom_india import IndiaCareers
from gcc_public_boards import RateLimitError

_board = IndiaCareers("https://www.jobs-ups.com/global/en/search-results", {"qcountry": "India"})
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
