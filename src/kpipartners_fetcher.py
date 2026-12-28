"""KPI Partners India jobs from its public Zwayam career site."""
from _zwayam_board import ZwayamBoard
from gcc_public_boards import RateLimitError

_board = ZwayamBoard("15143", "https://kpipartners.openings.co/kpipartners")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
