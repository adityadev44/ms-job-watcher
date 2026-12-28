"""Presidio India jobs from its public UKG job board."""
import json
import re

from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, post, target_offices, text

_BOARD = "https://recruiting.ultipro.com/PRE1019PRSD/JobBoard/4c05f321-903e-43d5-a4c0-5d9dd55dc34d"
_PAGE = 50


class PresidioBoard(Board):
    def _page(self, offset, timeout):
        data = post(_BOARD + "/JobBoardView/LoadSearchResults", {
            "opportunitySearch": {"Top": _PAGE, "Skip": offset, "QueryString": "", "Filters": [], "OrderBy": [
                {"Value": "postedDateDesc", "PropertyName": "PostedDate", "Ascending": False}]},
            "matchCriteria": {"PreferredJobs": [], "Educations": [], "LicenseAndCertifications": [],
                              "Skills": [], "hasNoLicenses": False, "SkippedSkills": []}}, timeout)
        rows, total = data["opportunities"], data["totalCount"]
        if not isinstance(rows, list) or type(total) is not int or (not rows and offset < total):
            raise RateLimitError("Invalid or incomplete Presidio inventory")
        return rows, total

    def load(self, timeout):
        jobs, seen, offset = [], set(), 0
        while offset < 2000:
            rows, total = self._page(offset, timeout)
            for row in rows:
                if row["Id"] in seen:
                    continue
                seen.add(row["Id"])
                addresses = [place.get("Address") or {} for place in row["Locations"]]
                cities = [a.get("City") or "Remote" for a in addresses
                          if (a.get("Country") or {}).get("Code") == "IND"]
                if cities:
                    jobs.append({"id": row["Id"], "title": row["Title"].strip(),
                                 "location": target_offices(";".join(cities)) + ", India",
                                 "posting_date": (row.get("PostedDate") or "")[:10],
                                 "application_url": f"{_BOARD}/OpportunityDetail?opportunityId={row['Id']}"})
            offset += len(rows)
            if offset >= total:
                if len(seen) != total:
                    raise RateLimitError(f"Presidio returned {len(seen)} unique postings of {total}")
                return jobs
        raise RateLimitError("Presidio inventory exceeded the safety limit")

    def fetch_job_description(self, application_url, timeout=20):
        page = get(application_url, timeout).text
        match = re.search(r"CandidateOpportunityDetail\(", page)
        try:
            job = json.JSONDecoder().raw_decode(page[match.end():])[0]
            body = text(job["Description"])
        except (AttributeError, KeyError, ValueError) as exc:
            raise RateLimitError("Presidio job description missing") from exc
        if not body:
            raise RateLimitError("Presidio job description missing")
        return body, (job.get("PostedDate") or "")[:10]


_board = PresidioBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
