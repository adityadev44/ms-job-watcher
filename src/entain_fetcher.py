"""Entain India vacancies from its official SmartRecruiters tenant."""

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, text


_API = "https://api.smartrecruiters.com/v1/companies/Entain/postings"
_PUBLIC = "https://jobs.smartrecruiters.com/Entain"


class EntainBoard(Board):
    def load(self, timeout):
        jobs = []
        seen = set()
        while True:
            data = get(_API, timeout, params={
                "country": "in", "limit": 100, "offset": len(seen),
            }).json()
            total, rows = data["totalFound"], data["content"]
            if not isinstance(total, int) or not isinstance(rows, list):
                raise RateLimitError("Invalid Entain inventory")
            for row in rows:
                job_id = str(row["id"])
                location = row["location"]
                if job_id in seen or location["country"].lower() != "in":
                    raise RateLimitError("Unexpected Entain listing identity or country")
                seen.add(job_id)
                jobs.append({
                    "id": job_id,
                    "title": row["name"],
                    "location": location.get("fullLocation") or f"{location['city']}, India",
                    "posting_date": (row.get("releasedDate") or "")[:10],
                    "application_url": f"{_PUBLIC}/{job_id}",
                })
            if len(seen) >= total:
                return jobs
            if not rows:
                raise RateLimitError("Entain inventory ended before the advertised total")

    def fetch_job_description(self, application_url, timeout=20):
        job_id = application_url.rstrip("/").rsplit("/", 1)[-1]
        detail = get(f"{_API}/{job_id}", timeout).json()
        sections = detail["jobAd"]["sections"]
        description = " ".join(
            text((sections.get(key) or {}).get("text"))
            for key in ("jobDescription", "qualifications", "additionalInformation")
        ).strip()
        if not description:
            raise RateLimitError("Entain description missing")
        return description, (detail.get("releasedDate") or "")[:10]


_board = EntainBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
