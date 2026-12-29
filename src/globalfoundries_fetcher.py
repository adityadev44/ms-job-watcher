"""GlobalFoundries's public Eightfold India careers inventory."""
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, RepeatedPosting, reread, text

_BASE = "https://careers.gf.com"
_DOMAIN = "globalfoundries.com"


class GlobalFoundriesBoard(Board):
    def load(self, timeout):
        return reread(lambda: self._read(timeout))

    def _read(self, timeout):
        jobs, seen = [], set()
        start = 0
        while True:
            data = get(_BASE + "/api/pcsx/search", timeout, params={
                "domain": _DOMAIN, "location": "India", "start": start, "num": 10,
            }).json()["data"]
            rows, total = data["positions"], data["count"]
            if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
                raise RateLimitError("Invalid GlobalFoundries inventory")
            for row in rows:
                identifier = str(row["id"])
                path = row["positionUrl"]
                if path != f"/careers/job/{identifier}":
                    raise RateLimitError("Invalid GlobalFoundries vacancy")
                if identifier in seen:
                    raise RepeatedPosting("Repeated GlobalFoundries vacancy")
                seen.add(identifier)
                locations = [
                    re.sub(r",\s*IN$", ", India", place)
                    for place in row["standardizedLocations"] if re.search(r",\s*IN$", place)
                ]
                if not locations:
                    raise RateLimitError("GlobalFoundries India filter returned an unverified location")
                jobs.append({
                    "id": identifier, "title": row["name"],
                    "location": "; ".join(locations),
                    "posting_date": datetime.fromtimestamp(row["postedTs"], timezone.utc).date().isoformat()
                    if row.get("postedTs") else "",
                    "application_url": f"{_BASE}{path}",
                })
            start += len(rows)
            if start >= total:
                return jobs
            if not rows:
                raise RateLimitError("GlobalFoundries inventory ended before reported total")

    def fetch_job_description(self, application_url, timeout=20):
        path = urlsplit(application_url).path
        match = re.fullmatch(r"/careers/job/(\d+)", path)
        if not match:
            raise RateLimitError("Invalid GlobalFoundries detail URL")
        details = get(f"{_BASE}/api/apply/v2/jobs/{match[1]}", timeout,
                      params={"domain": _DOMAIN}).json()
        if not (description := text(details.get("job_description"))):
            raise RateLimitError("Empty GlobalFoundries job description")
        return description, ""


_board = GlobalFoundriesBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
