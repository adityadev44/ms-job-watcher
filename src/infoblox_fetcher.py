"""Infoblox public Oracle Cloud candidate site, India inventory."""
from urllib.parse import quote

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, india_location, text

_BASE = "https://efpv.fa.us6.oraclecloud.com"
_API = _BASE + "/hcmRestApi/resources/latest"
_CAREERS = _BASE + "/hcmUI/CandidateExperience/en/sites/CX_1/job/"
_INDIA = "300000000228786"


class InfobloxBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset, total = 0, None
        while total is None or offset < total:
            response = get(_API + "/recruitingCEJobRequisitions", timeout, params={
                "onlyData": "true",
                "expand": "requisitionList.workLocation,requisitionList.secondaryLocations",
                "finder": f"findReqs;siteNumber=CX_1,facetsList=LOCATIONS,limit=20,offset={offset},selectedLocationsFacet={_INDIA}",
            }).json()["items"][0]
            count = response["TotalJobsCount"]
            rows = response["requisitionList"]
            if not isinstance(count, int) or not isinstance(rows, list):
                raise RateLimitError("Infoblox inventory shape changed")
            if (total is not None and total != count) or (not rows and count):
                raise RateLimitError("Infoblox inventory is incomplete")
            total = count
            for row in rows:
                job_id = str(row["Id"])
                if job_id in seen:
                    raise RateLimitError("Infoblox repeated a requisition across pages")
                seen.add(job_id)
                raw_locations = [row.get("PrimaryLocation") or ""]
                raw_locations.extend(entry.get("Name") or "" for entry in row.get("secondaryLocations") or [])
                locations = list(dict.fromkeys(filter(None, map(india_location, raw_locations))))
                if locations:
                    jobs.append({"id": job_id, "title": row["Title"], "location": "; ".join(locations),
                                 "application_url": _CAREERS + quote(job_id, safe=""),
                                 "posting_date": (row.get("PostedDate") or "")[:10]})
            offset += len(rows)
        if len(seen) != total:
            raise RateLimitError("Infoblox inventory disagrees with advertised count")
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        job_id = application_url.removeprefix(_CAREERS)
        if not job_id.isdecimal():
            raise RateLimitError("Invalid Infoblox requisition URL")
        response = get(_API + "/recruitingCEJobRequisitionDetails", timeout, params={
            "onlyData": "true", "expand": "all", "finder": f'ById;Id="{job_id}",siteNumber=CX_1',
        }).json()["items"][0]
        description = " ".join(filter(None, (text(response.get(key)) for key in (
            "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr",
        ))))
        return description, (response.get("ExternalPostedStartDate") or "")[:10]


_board = InfobloxBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
