"""RippleHire candidate sites. Search needs a keyword: a blank one returns zero."""
import json
import re
import time
from datetime import datetime

import requests

from deferred_source_http import HEADERS
from gcc_public_boards import RateLimitError, india_location, target_offices, text


class RippleHire:
    def __init__(self, tenant, token):
        self.token = token
        self.base = f"https://{tenant}.ripplehire.com/candidate"
        self.page_url = f"{self.base}/?token={token}&lang=en&source=CAREERSITE"

    def _json(self, method, path, timeout, **kwargs):
        headers = {**HEADERS, "Accept": "application/json", "Referer": self.page_url}
        for attempt in range(3):
            try:
                response = requests.request(method, f"{self.base}/{path}", headers=headers,
                                            timeout=timeout, **kwargs)
                response.raise_for_status()
                return response.json()
            except (requests.RequestException, ValueError) as exc:
                if attempt == 2:
                    raise RateLimitError(f"RippleHire request failed: {exc}") from exc
                time.sleep(2 ** attempt)

    def fetch_jobs(self, keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        if not keyword:
            raise RateLimitError("RippleHire search needs a keyword")
        query = {"page": start // num, "search": keyword, "token": self.token,
                 "source": "CAREERSITE", "pagesize": num}
        data = self._json("POST", "candidatejobsearch", timeout,
                          data={"careerSiteUrlParams": json.dumps(query), "lang": "en"})
        rows, total = data.get("jobVoList"), data.get("totalJobCount")
        if data.get("errorStatus") != "success" or not isinstance(rows, list) or type(total) is not int:
            raise RateLimitError("Invalid RippleHire search response")
        if not rows and start < total:
            raise RateLimitError("RippleHire results ended before their total")
        jobs = []
        for row in rows:
            offices = (row.get("locations") or "").replace(",", "; ")
            # Rows stay in place when outside India: `start` counts every row.
            place = india_location(target_offices(offices)) if row.get("jobLocation") == "India" else offices
            if row.get("jobLocation") == "India" and not place:
                place = f"{offices}, India".lstrip(", ")
            jobs.append({"id": str(row["jobSeq"]), "title": row["jobTitle"].strip(), "location": place,
                         "posting_date": "", "application_url": f"{self.page_url}#detail/job/{row['jobSeq']}"})
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        job_id = re.search(r"#detail/job/(\d+)$", application_url)[1]
        job = self._json("GET", "candidatejobdetail", timeout, params={
            "token": self.token, "jobSeq": job_id, "source": "CAREERSITE", "lang": "en"}).get("jobVO") or {}
        body = " ".join(filter(None, (text(job.get("jobSkills")), text(job.get("jobDesc")))))
        if not body:
            raise RateLimitError("RippleHire job description missing")
        try:
            posted = datetime.strptime((job.get("jobPostingDate") or "").strip(), "%d-%b-%Y").date().isoformat()
        except ValueError:
            posted = ""
        return body, posted
