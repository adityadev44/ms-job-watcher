"""SAP Labs India jobs from the company's public SmartRecruiters board."""
from urllib.parse import quote

from bs4 import BeautifulSoup

from deferred_source_http import get, RateLimitError
from gcc_public_boards import Board, text

_API = "https://api.smartrecruiters.com/v1/companies/SAPITBusinessSysteme/postings"
_PUBLIC = "https://jobs.smartrecruiters.com/SAPITBusinessSysteme/"


class SapLabsBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        while True:
            data = get(_API, timeout, params={"country": "in", "offset": offset, "limit": 100}).json()
            rows, total = data["content"], data["totalFound"]
            if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
                raise RateLimitError("Invalid SAPITBusinessSysteme inventory")
            for row in rows:
                job_id, location = str(row["id"]), row["location"]
                if job_id in seen or location.get("country") != "in":
                    raise RateLimitError("SAPITBusinessSysteme inventory repeated a job or leaked a foreign location")
                seen.add(job_id)
                city = location.get("city") or ""
                place = ", ".join(filter(None, (city, location.get("region"), "India")))
                jobs.append({"id": job_id, "title": row["name"].strip(),
                             "location": place, "application_url": _PUBLIC + quote(job_id, safe=""),
                             "posting_date": (row.get("releasedDate") or "")[:10]})
            offset += len(rows)
            if offset >= total:
                return jobs
            if not rows:
                raise RateLimitError("SAPITBusinessSysteme inventory ended before the advertised total")

    def fetch_job_description(self, application_url, timeout=20):
        job_id = application_url.rsplit("/", 1)[-1]
        data = get(f"{_API}/{job_id}", timeout).json()
        sections = data["jobAd"]["sections"]
        description = " ".join(text((sections.get(key) or {}).get("text"))
                               for key in ("jobDescription", "qualifications"))
        if not description.strip():
            # SAP sometimes puts the entire role inside companyDescription.
            # Exclude the generic introduction and the inclusion statement.
            html = (sections.get("companyDescription") or {}).get("text") or ""
            soup = BeautifulSoup(html, "html.parser")
            headings = [el.get_text(strip=True) for el in soup.select("strong")]
            if headings == ["Build", "Bring", "Belong"]:
                content = soup.get_text(" ", strip=True)
                description = content.partition("Build")[2].partition("Belong")[0]
        if not description.strip():
            raise RateLimitError("SAPITBusinessSysteme posting has no role description")
        return description.strip(), (data.get("releasedDate") or "")[:10]


_board = SapLabsBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
