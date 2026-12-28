"""Orbia India jobs from its public Teamtailor feeds, one per division."""
from _index_boards import TeamtailorFeeds
from gcc_public_boards import RateLimitError

_board = TeamtailorFeeds(*(f"orbia-orbia-{division}.teamtailor.com" for division in (
    "fluor-energy-materials", "polymer-solutions-vestolit", "polymer-solutions-alphagary",
    "building-infrastructure-wavin", "precision-agriculture-netafim", "connectivity-solutions-dura-line")))
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
