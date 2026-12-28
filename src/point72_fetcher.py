"""Point72 India jobs from the Greenhouse board used by careers.point72.com."""
from gcc_public_boards import Greenhouse, RateLimitError

_board = Greenhouse('point72')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
