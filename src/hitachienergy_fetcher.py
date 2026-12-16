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
        self.incomplete = None
        recovery = iter((1, 3))
        while True:
            data = get(_API, timeout, params={"location": "India", "offset": offset}).json()
            rows, total = data["items"], data["totalNumber"]
            if not isinstance(rows, list) or not isinstance(total, int) or total < 0:
                raise RateLimitError("Invalid Hitachi Energy inventory")
            for row in rows:
                url, place = row["url"], row["location"]
                if not url.startswith("https://www.hitachienergy.com/"):
                    raise RateLimitError("Duplicate or invalid Hitachi Energy vacancy")
                if "india" not in place.casefold():
                    raise RateLimitError("Hitachi Energy India filter leaked a foreign vacancy")
                if url in seen:
                    continue
                seen.add(url)
                jobs.append({
                    "id": url.rsplit("/", 1)[-1], "title": row["title"],
                    "location": place, "application_url": url,
                    "posting_date": (row.get("publicationDate") or "")[:10],
                })
            offset += len(rows)
            if len(seen) >= total:
                return jobs
            if offset >= total:
                # Recover jobs missed at moving page boundaries using shifted offsets.
                offset = next(recovery, None)
                if offset is None:
                    if jobs and len(jobs) >= total * 0.95:
                        self.incomplete = f"Hitachi Energy returned {len(seen)} unique jobs of {total}"
                        print(f"[warn] {self.incomplete}")
                        return jobs
                    raise RateLimitError(f"Hitachi Energy returned {len(seen)} unique jobs of {total}")
            if not rows:
                raise RateLimitError("Hitachi Energy inventory ended before advertised total")

    def fetch_jobs(self, *args, **kwargs):
        page = super().fetch_jobs(*args, **kwargs)
        if not page and self.incomplete:
            raise RateLimitError(self.incomplete)
        return page

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        block = soup.select_one(".cmp-job-details__description-block")
        if block and (description := block.get_text(" ", strip=True)):
            return description, ""
        raise RateLimitError("Hitachi Energy job description missing")


_board = HitachiEnergyBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
