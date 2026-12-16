"""Public job search used by careers.dxc.com/job-search-results/ (CWS)."""
from gcc_public_boards import Board, RateLimitError, get, text

_URL = "https://jobsapi-internal.m-cloud.io/api/job"


class DXCBoard(Board):
    def load(self, timeout):
        jobs = {}
        for _ in range(20):
            data = get(_URL, timeout, params={
                "Organization": "2492", "Limit": 100, "offset": len(jobs) + 1,
                "facet": "compliment:India",
            }).json()
            rows, total = data["queryResult"], data["totalHits"]
            if not isinstance(rows, list) or type(total) is not int or total < 0:
                raise RateLimitError("Invalid DXC inventory")
            for row in rows:
                ref = str(row["ref"])
                url = row["url"]
                body = text(row["description"])
                if (not ref.isdigit() or ref in jobs or not body or row["primary_country"] != "IN"
                        or str(row["scout_orgid"]) != "2492" or row["entity_status"] != "Open"
                        or not url.startswith(f"https://careers.dxc.com/job/{row['id']}/")):
                    raise RateLimitError("Invalid or repeated DXC India job")
                self.descriptions[url] = body, row["open_date"][:10]
                jobs[ref] = {
                    "id": ref, "title": row["title"], "application_url": url,
                    "description": body, "posting_date": row["open_date"][:10],
                    "location": ", ".join(filter(None, (row["primary_city"], ("Tamil Nadu" if row["primary_state"] == "TN" else row["primary_state"]), "India"))),
                }
            if len(jobs) == total:
                return list(jobs.values())
            if not rows or len(jobs) > total:
                break
        raise RateLimitError("DXC inventory did not reconcile")


_board = DXCBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
