"""Western Union India jobs from the search service behind its careers site."""
from _index_boards import _collect, _places, _required
from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, text

_API = "https://jobsapi-google.m-cloud.io/api/job/search"
_COMPANY = "companies/0b870832-cfbe-4c44-8c99-caab9b570f2a"


class WesternUnionBoard(Board):
    def _search(self, country, offset, timeout):
        data = get(_API, timeout, params={
            "pageSize": 50, "offset": offset, "companyName": _COMPANY, "query": "",
            "customAttributeFilter": country}).json()
        return [row["job"] for row in data["searchResults"]], data["totalHits"]

    def _page(self, offset, timeout):
        rows, total = self._search('primary_country="IN"', offset, timeout)
        jobs = []
        for row in rows:
            if row["primary_country"] != "IN" or row["ats_portalid"] != "WesternUnion-Workday-External":
                raise RateLimitError("Western Union search returned another country or employer")
            jobs.append(self.entry(row["ref"], row["title"], _places([row.get("primary_city")]), row["url"],
                                   _required(text(row.get("description"))), (row.get("open_date") or "")[:10]))
        return jobs, total, [row["ref"] for row in rows]

    def load(self, timeout):
        jobs = _collect(lambda offset: self._page(offset, timeout))
        # The service answers an unknown company with zero, so confirm it is still live.
        if not jobs and not self._search("", 0, timeout)[1]:
            raise RateLimitError("Western Union inventory missing")
        return jobs


_board = WesternUnionBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
