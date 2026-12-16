"""Vanguard's public careers search, scoped to external India openings."""
from deferred_source_http import get, RateLimitError
from gcc_public_boards import Board, text


class VanguardBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        while len(jobs) < 1000:
            data = get("https://jobsapi-google.m-cloud.io/api/job/search", timeout, params={
                "pageSize": 100, "offset": len(jobs),
                "companyName": "companies/fbd5ce04-22d1-4aae-90dc-0282e45ee06f",
                "customAttributeFilter": 'is_internal="External" AND primary_country="IN"',
                "orderBy": "posting_publish_time desc",
            }).json()
            rows, total = data["searchResults"], data["totalHits"]
            if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
                raise RateLimitError("Invalid Vanguard inventory")
            for result in rows:
                row = result["job"]
                url = row["url"].replace("http://", "https://", 1)
                if (row["company_name"] != "Vanguard" or row["primary_country"] != "IN"
                        or row["is_internal"] != "External" or row["ref"] in seen
                        or not url.startswith("https://www.vanguardjobs.com/job/")):
                    raise RateLimitError("Unexpected or duplicate Vanguard job")
                seen.add(row["ref"])
                jobs.append(self.entry(row["ref"], row["title"], row["primary_city"] + ", India",
                                       url, text(row["description"]), row["open_date"][:10]))
            if len(jobs) == total:
                return jobs
            if not rows or len(jobs) > total:
                raise RateLimitError("Incomplete Vanguard inventory")
        raise RateLimitError("Vanguard inventory exceeds safety limit")


_board = VanguardBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
