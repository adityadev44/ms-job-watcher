"""DataRobot jobs embedded in its public Next.js careers page.

The site replaced its WordPress AJAX search in late 2026. The whole board
(8 openings worldwide on 2026-12-28, none in India) now ships in the page's
React payload as a ``jobs`` array, and each posting has JobPosting JSON-LD.
"""
import json
import re

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, india_location, text

_ORIGIN = "https://www.datarobot.com"
_LIST = _ORIGIN + "/careers/open-positions/"
_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', re.S)


def _embedded_jobs(page):
    payload = "".join(json.loads(chunk) for chunk in _CHUNK.findall(page))
    marker = re.search(r'"jobs":(?=\[)', payload)
    if not marker:
        raise RateLimitError("DataRobot embedded job list missing")
    return json.JSONDecoder().raw_decode(payload[marker.end():])[0]


class DataRobotBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        for row in _embedded_jobs(get(_LIST, timeout).text):
            job_id, path = str(row["id"]), row["url"]
            if job_id in seen or path.rstrip("/") != f"/careers/open-positions/job/{job_id}":
                raise RateLimitError("Invalid or repeated DataRobot posting")
            seen.add(job_id)
            location = "; ".join(filter(None, map(india_location, row["locationText"].split("|"))))
            if location:
                jobs.append({"id": job_id, "title": row["title"].strip(), "location": location.strip(),
                             "posting_date": "", "application_url": _ORIGIN + path})
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting" and data.get("description"):
                date = data.get("datePosted") or ""
                american = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", date)
                if american:
                    month, day, year = american.groups()
                    date = f"{year}-{int(month):02d}-{int(day):02d}"
                return text(data["description"]), date[:10]
        raise RateLimitError("DataRobot JobPosting details missing")


_board = DataRobotBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
