"""LiveRamp's India openings on the Ashby board linked from liveramp.com."""
from collaboration_saas_boards import Ashby, RateLimitError

_board = Ashby("liveramp-inc")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
