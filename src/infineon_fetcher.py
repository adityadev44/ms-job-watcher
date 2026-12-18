"""Infineon's public Eightfold India careers inventory."""
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from deferred_source_http import RateLimitError, get
from gcc_public_boards import text

from _eightfold_boundaries import IndiaPositions

_BASE = "https://jobs.infineon.com"
_DOMAIN = "infineon.com"


class InfineonBoard(IndiaPositions):
    def load(self, timeout):
        rows = self.positions(get, _BASE, _DOMAIN, timeout)
        jobs, seen = [], set()
        for row in rows:
            identifier = str(row["id"])
            path = row["positionUrl"]
            if identifier in seen or path != f"/careers/job/{identifier}":
                raise RateLimitError("Invalid or repeated Infineon vacancy")
            seen.add(identifier)
            locations = [
                re.sub(r",\s*IN$", ", India", place)
                for place in row["standardizedLocations"] if re.search(r",\s*IN$", place)
            ]
            if not locations:
                raise RateLimitError("Infineon India filter returned an unverified location")
            jobs.append({
                "id": identifier, "title": row["name"],
                "location": "; ".join(locations),
                "posting_date": datetime.fromtimestamp(row["postedTs"], timezone.utc).date().isoformat()
                if row.get("postedTs") else "",
                "application_url": f"{_BASE}{path}",
            })
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        path = urlsplit(application_url).path
        match = re.fullmatch(r"/careers/job/(\d+)", path)
        if not match:
            raise RateLimitError("Invalid Infineon detail URL")
        details = get(f"{_BASE}/api/apply/v2/jobs/{match[1]}", timeout,
                      params={"domain": _DOMAIN}).json()
        if not (description := text(details.get("job_description"))):
            raise RateLimitError("Empty Infineon job description")
        return description, ""


_board = InfineonBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
