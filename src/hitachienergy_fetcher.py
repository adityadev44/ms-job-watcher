"""Hitachi Energy India vacancies via its public careers listing."""
from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board

_API = (
    "https://www.hitachienergy.com/in/en/careers/open-jobs/_jcr_content/"
    "root/container/content_1/content/grid_0/joblist.listsearchresults.json"
)


class HitachiEnergyBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        while True:
            data = get(_API, timeout, params={"location": "India", "offset": offset}).json()
            rows, total = data["items"], data["totalNumber"]
            if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
                raise RateLimitError("Invalid Hitachi Energy inventory")
            for row in rows:
                url, place = row["url"], row["location"]
                if url in seen or not url.startswith("https://www.hitachienergy.com/"):
                    raise RateLimitError("Duplicate or invalid Hitachi Energy vacancy")
                if "india" not in place.casefold():
                    raise RateLimitError("Hitachi Energy India filter leaked a foreign vacancy")
                seen.add(url)
                jobs.append({
                    "id": url.rsplit("/", 1)[-1], "title": row["title"],
                    "location": place, "application_url": url,
                    "posting_date": (row.get("publicationDate") or "")[:10],
                })
            offset += len(rows)
            if offset >= total:
                return jobs
            if not rows:
                raise RateLimitError("Hitachi Energy inventory ended before advertised total")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        block = soup.select_one(".cmp-job-details__description-block")
        if block and (description := block.get_text(" ", strip=True)):
            return description, ""
        raise RateLimitError("Hitachi Energy job description missing")


_board = HitachiEnergyBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
