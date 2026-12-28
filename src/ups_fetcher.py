"""UPS India jobs from its public Phenom careers site."""
from _index_boards import PhenomSearch
from gcc_public_boards import RateLimitError

_board = PhenomSearch("https://www.jobs-ups.com", "UPBUPSGLOBAL", "global", "en")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
