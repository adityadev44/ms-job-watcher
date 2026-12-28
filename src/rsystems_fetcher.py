"""R Systems India jobs from its public Zwayam career site."""
from _zwayam_board import ZwayamBoard
from gcc_public_boards import RateLimitError

_board = ZwayamBoard("15807", "https://careers.rsystems.com/rsystems")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
