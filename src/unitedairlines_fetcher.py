"""United's global Phenom inventory with local India filtering."""
import json
import re

from _phenom_india import IndiaCareers
from deferred_source_http import RateLimitError, get
from gcc_public_boards import text

_board = IndiaCareers("https://careers.united.com/us/en/search-results")
_board.job_base = "https://careers.united.com/us/en/job"
fetch_jobs = _board.fetch_jobs


def fetch_job_description(application_url, timeout=20):
    html = get(application_url, timeout).text
    marker = re.search(r"phApp\.ddo\s*=\s*", html)
    if marker:
        payload = json.JSONDecoder().raw_decode(html[marker.end():])[0]
        job = payload["jobDetail"]["data"]["job"]
        body = text(job.get("description") or "")
        if body and job["jobSeqNo"] == application_url.rstrip("/").split("/")[-1]:
            return body, ""
    raise RateLimitError("Missing or mismatched United job details")
