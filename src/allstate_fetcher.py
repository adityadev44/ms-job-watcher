"""The public CWS board linked by www.allstateindia.com/careers."""
import re

from gcc_public_boards import Board, RateLimitError, get, text


class AllstateBoard(Board):
    def load(self, timeout):
        jobs = {}
        for _ in range(20):
            data = get("https://jobsapi-internal.m-cloud.io/api/job", timeout, params={
                "Organization": "2030", "Limit": 100, "offset": len(jobs) + 1,
                "facet": "compliment:India",
            }).json()
            rows, total = data["queryResult"], data["totalHits"]
            if not isinstance(rows, list) or type(total) is not int or total < 0:
                raise RateLimitError("Invalid Allstate inventory")
            for row in rows:
                ref, url = row["ref"], row["url"]
                if (not re.fullmatch(r"R\d+", ref) or ref in jobs or row["primary_country"] != "IN"
                        or str(row["scout_orgid"]) != "2030" or row["entity_status"] != "Open"
                        or not url.startswith(f"https://www.allstate.jobs/job/{row['id']}/")):
                    raise RateLimitError("Invalid or repeated Allstate India job")
                location = ", ".join(filter(None, (row["primary_city"], row["primary_state"], "India")))
                body = text(row["description"])
                jobs[ref] = self.entry(ref, row["title"], location, url, body, row["open_date"][:10])
                jobs[ref]["description"] = body
            if len(jobs) == total:
                return list(jobs.values())
            if not rows or len(jobs) > total:
                break
        raise RateLimitError("Allstate inventory did not reconcile")


_board = AllstateBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
