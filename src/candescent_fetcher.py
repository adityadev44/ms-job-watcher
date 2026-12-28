"""Candescent India jobs from its public Workday board."""
from _workday_directory import IndiaOffices
from gcc_public_boards import RateLimitError, india_location


class CandescentBoard(IndiaOffices):
    @staticmethod
    def place(location):
        """Its offices are labelled "IN - Bengaluru - Office"."""
        if location.startswith("IN - "):
            return location[len("IN - "):].split(" - ")[0] + ", India"
        return india_location(location)


_board = CandescentBoard("candescent.wd501", "candescent", "Hiring")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
