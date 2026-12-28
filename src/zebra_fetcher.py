"""Zebra Technologies India jobs from its public Workday board."""
from _workday_directory import Directory
from gcc_public_boards import RateLimitError, india_location


class ZebraBoard(Directory):
    def india_filter(self, facets):
        """Zebra has no country facet, so combine its Indian office facets."""
        for group in facets:
            for facet in group.get("values") or []:
                if facet.get("facetParameter") != "locations":
                    continue
                offices = [v["id"] for v in facet.get("values") or [] if india_location(v.get("descriptor") or "")]
                if offices:
                    return {"locations": offices}
        # Never fall back to resolving every worldwide posting.
        raise RateLimitError("Zebra India office facets missing")


_board = ZebraBoard("zebra.wd501", "zebra", "zebra_careers")
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
