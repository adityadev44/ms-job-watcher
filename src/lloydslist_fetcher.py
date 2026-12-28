"""Lloyd's List Intelligence India jobs from its public Teamtailor feed."""
from _index_boards import TeamtailorFeeds
from gcc_public_boards import RateLimitError

_board = TeamtailorFeeds("lloydslistintelligence.teamtailor.com")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
