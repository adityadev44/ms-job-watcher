"""Zwayam career sites: one full India inventory, descriptions read per posting."""
import base64
import json
import re
import time
from datetime import datetime, timezone

import requests

from closed_posting import check_zwayam_closure
from deferred_source_http import HEADERS
from gcc_public_boards import Board, RateLimitError, india_location, target_offices, text

_API = "https://public.zwayam.com"


def _post(path, timeout, **kwargs):
    for attempt in range(3):
        try:
            response = requests.post(_API + path, headers=HEADERS, timeout=timeout, **kwargs)
            if path != "/jobs/search":
                check_zwayam_closure(response)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                raise RateLimitError(f"Zwayam request failed: {exc}") from exc
            time.sleep(2 ** attempt)


class ZwayamBoard(Board):
    def __init__(self, company_id, site):
        super().__init__()
        self.company_id = company_id
        self.site = site.rstrip("/")
        self.domain = self.site.split("/")[2]

    def _page(self, offset, timeout):
        criteria = {"paginationStartNo": offset, "selectedCall": "sort", "anyOfTheseWords": "",
                    "sortCriteria": {"name": "modifiedDate", "isAscending": False}}
        payload = _post("/jobs/search", timeout, data={
            "companyId": base64.b64encode(self.company_id.encode()).decode(),
            "domain": self.domain, "filterCri": json.dumps(criteria)})
        data = payload["data"]
        if not isinstance(data["data"], list) or type(data["totalCount"]) is not int:
            raise RateLimitError("Invalid Zwayam inventory")
        return data["data"], data["totalCount"]

    def load(self, timeout):
        jobs, seen, offset = [], set(), 0
        while offset < 3000:
            rows, total = self._page(offset, timeout)
            if not rows and offset < total:
                raise RateLimitError("Zwayam inventory ended before its total")
            for row in rows:
                source = row["_source"]
                job_id = str(source["id"])
                if job_id in seen:
                    continue
                seen.add(job_id)
                # `city` can be stale. `location` matches the public posting.
                location = india_location(target_offices(source.get("location") or ""))
                slug = source.get("jobUrl") or ""
                if location and re.fullmatch(r"[A-Za-z0-9_-]+", slug):
                    jobs.append({"id": job_id, "title": source["jobTitle"].strip(), "location": location,
                                 "posting_date": "", "application_url": f"{self.site}/jobview/{slug}"})
            offset += len(rows)
            if offset >= total:
                if len(seen) < total * 0.95:
                    raise RateLimitError(f"Zwayam returned {len(seen)} unique postings of {total}")
                return jobs
        raise RateLimitError("Zwayam inventory exceeded the safety limit")

    def fetch_job_description(self, application_url, timeout=20):
        data = _post("/jobs-service/v1/jobs/careersite", timeout, json={
            "jobUrl": application_url.rsplit("/", 1)[-1], "externalSource": "CAREERSITE",
            "campusUrl": "empty", "companyId": self.company_id})
        body = text(data.get("longDescription"))
        if not body or body == "Not Available":
            raise RateLimitError("Zwayam posting has no description")
        skills = [data.get(key) for key in ("skillSet", "desiredSkill")]
        created = data.get("createDate") or ""
        try:
            posted = datetime.strptime(created, "%d-%b-%Y").date().isoformat()
        except (TypeError, ValueError):
            posted = (datetime.fromtimestamp(created / 1000, timezone.utc).date().isoformat()
                      if isinstance(created, (int, float)) else "")
        return " ".join([body, *(s for s in skills if isinstance(s, str))]).strip(), posted
