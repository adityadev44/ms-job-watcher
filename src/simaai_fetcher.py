"""SiMa.ai India jobs from the Jobvite board embedded in its careers page."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, india_location, target_offices

_LIST = "https://jobs.jobvite.com/simaai/jobs?nl=1&fr=true"


class SimaBoard(Board):
    def load(self, timeout):
        links = BeautifulSoup(get(_LIST, timeout).text, "html.parser").select('a[href^="/simaai/job/"]')
        if not links:
            raise RateLimitError("SiMa.ai job list missing")
        jobs = {}
        for link in links:
            job_id = link["href"].rsplit("/", 1)[-1]
            place = link.select_one(".jv-job-list-location").get_text(" ", strip=True)
            location = india_location(target_offices(re.sub(r"\s*,\s*", ", ", " ".join(place.split()))))
            if location:
                title = " ".join(link.select_one(".jv-job-list-name").get_text(" ", strip=True).split())
                jobs[job_id] = {"id": job_id, "title": title, "location": location, "posting_date": "",
                                "application_url": urljoin(_LIST, link["href"])}
        return list(jobs.values())

    def fetch_job_description(self, application_url, timeout=20):
        # Without these parameters the posting redirects to the marketing page.
        page = get(application_url + "?nl=1&fr=true", timeout).text
        body = BeautifulSoup(page, "html.parser").select_one(".jv-job-detail-description")
        if not body or not body.get_text(strip=True):
            raise RateLimitError("SiMa.ai job description missing")
        return body.get_text(" ", strip=True), ""


_board = SimaBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
