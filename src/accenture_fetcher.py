"""Official Accenture India careers search, with full role and qualification text."""
from datetime import date, timedelta
import re
from urllib.parse import urlencode

import requests

from deferred_source_http import RateLimitError
from gcc_public_boards import text

_SEARCH = "https://www.accenture.com/api/accenture/elastic/findjobs"
_DETAILS = {}


def _posted(label):
    if label == "Posted within last 24 hours":
        return date.today().isoformat()
    days = re.fullmatch(r"Posted (\d+) days? ago", label or "", re.I)
    return (date.today() - timedelta(days=int(days[1]))).isoformat() if days else ""


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    # Form fields used by /in-en/careers/jobsearch. Sort 2 returns unrelated
    # recent roles even for narrow queries. Relevance sort retains keyword scope.
    form = dict(startIndex=str(start), maxResultSize=str(num), jobKeyword=keyword,
                jobCountry="India", jobLanguage="en", countrySite="in-en",
                sortBy="0", searchType="vectorSearch", enableQueryBoost="true",
                minScore="0.6", getFeedbackJudgmentEnabled="true",
                useCleanEmbedding="true", score="true", totalHits="true",
                debugQuery="false", jobFilters="[]")
    try:
        response = requests.post(_SEARCH, files={k: (None, v) for k, v in form.items()},
                                 timeout=timeout)
        response.raise_for_status()
        data = response.json()
        rows = data["data"]
        total = int(data["totalHits"]["total"])
        if not isinstance(rows, list) or total < 0 or (not rows and start < total):
            raise RateLimitError("Incomplete Accenture search page")
        jobs = []
        for row in rows:
            key = row["requisitionId"]
            guid = row["guid"]
            if not key or guid != key + "_en" or row["country"] != "India":
                raise RateLimitError("Unexpected Accenture job identity or country")
            body = row.get("jobDescriptionClean") or text(row.get("jobDescription"))
            if not body.strip() or not row["location"]:
                raise RateLimitError("Missing Accenture description or location")
            description = body + "\n" + (row.get("qualificationClean") or text(row.get("qualification")))
            url = "https://www.accenture.com/in-en/careers/jobdetails?" + urlencode({"id": guid})
            posted = _posted(row.get("postedDateText"))
            _DETAILS[url] = description, posted
            jobs.append(dict(id=key, title=row["title"], location=", ".join(row["location"] + ["India"]),
                             posting_date=posted, application_url=url, description=description))
        return jobs
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise RateLimitError(f"Accenture India search failed: {exc}") from exc


def fetch_job_description(application_url, timeout=20):
    if application_url not in _DETAILS:
        raise RateLimitError("Accenture job not in current search")
    return _DETAILS[application_url]
