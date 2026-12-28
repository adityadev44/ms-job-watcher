"""Employer-specific Workday boards. Resolve ambiguous locations before filtering."""
import re
import time

from gcc_public_boards import Board, RateLimitError, country_facets, get, india_location, post, text


class Directory(Board):
    place = staticmethod(india_location)

    def __init__(self, host, tenant, site):
        super().__init__()
        self.api = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
        self.public = f"https://{host}.myworkdayjobs.com/en-US/{site}"

    def _info(self, path, timeout):
        return get(self.api + path, timeout).json()["jobPostingInfo"]

    def india_filter(self, facets):
        """Return the applied facets that restrict this board to India."""
        facet = next(country_facets(facets), None)
        return {facet[0]: [facet[1]]} if facet else {}

    def unresolved(self, facet, places):
        """Name a posting whose offices are not recognisably Indian."""
        return ""

    def load(self, timeout):
        body = dict(appliedFacets={}, limit=20, offset=0, searchText="")
        page = post(self.api + "/jobs", body, timeout)
        facet = self.india_filter(page.get("facets") or [])
        if facet is None:
            return []
        if facet:
            body["appliedFacets"] = facet
            page = post(self.api + "/jobs", body, timeout)
        total = page["total"]
        if type(total) is not int or not 0 <= total <= 3000:
            raise RateLimitError("Invalid Workday directory total")
        jobs, paths = {}, set()
        while True:
            rows = page["jobPostings"]
            if not isinstance(rows, list) or (not rows and len(paths) < total):
                raise RateLimitError("Incomplete Workday directory")
            for row in rows:
                path = row["externalPath"]
                if not path.startswith("/job/") or path in paths:
                    raise RateLimitError("Repeated or invalid Workday path")
                paths.add(path)
                location = row.get("locationsText") or ""
                key = path.rsplit("_", 1)[-1]
                url = self.public + path
                if not location or re.fullmatch(r"\d+ Locations?", location, re.I) or (facet and not self.place(location)):
                    info = self._info(path, timeout)
                    places = [info.get("location") or ""] + (info.get("additionalLocations") or [])
                    location = "; ".join(filter(None, map(self.place, places)))
                    location = location or self.unresolved(facet, places)
                    if not location and (facet or not any(places)):
                        raise RateLimitError("Unresolved Workday location")
                    key = info["jobReqId"]
                    if description := text(info.get("jobDescription")):
                        self.descriptions[url] = description, (info.get("startDate") or "")[:10]
                location = self.place(location)
                if not location:
                    continue
                if not key or key in jobs or not row.get("title"):
                    raise RateLimitError("Duplicate or missing Workday requisition")
                jobs[key] = dict(id=key, title=row["title"], location=location,
                                 posting_date="", application_url=url)
            if len(paths) == total:
                return list(jobs.values())
            if len(paths) > total:
                raise RateLimitError("Workday directory changed while paging")
            body["offset"] = len(paths)
            time.sleep(0.5)
            page = post(self.api + "/jobs", body, timeout)

    def fetch_job_description(self, application_url, timeout=20):
        if not application_url.startswith(self.public + "/job/"):
            raise RateLimitError("Invalid Workday posting link")
        if application_url in self.descriptions:
            return self.descriptions[application_url]
        info = self._info(application_url[len(self.public):], timeout)
        return text(info.get("jobDescription")), (info.get("startDate") or "")[:10]


class IndiaOffices(Directory):
    """Boards read through a country facet or, without one, their Indian offices.

    `may_be_empty` is for employers confirmed to list no Indian office at times.
    Their office list must still be present before it counts as no openings.
    """

    def __init__(self, host, tenant, site, may_be_empty=False):
        super().__init__(host, tenant, site)
        self.may_be_empty = may_be_empty

    def unresolved(self, facet, places):
        # The employer's own country filter vouches for smaller towns.
        known = "; ".join(filter(None, places))
        return f"{known}, India" if known and facet and "locations" not in facet else ""

    def india_filter(self, facets):
        if country := super().india_filter(facets):
            return country
        listed = False
        groups = [*facets, *(value for facet in facets for value in facet.get("values") or [])]
        for facet in groups:
            if facet.get("facetParameter") == "locations":
                listed = listed or bool(facet.get("values"))
                offices = [value["id"] for value in facet.get("values") or []
                           if value.get("id") and self.place(value.get("descriptor") or "")]
                if offices:
                    return {"locations": offices}
        if listed and self.may_be_empty:
            return None
        # Never fall back to resolving every worldwide posting.
        raise RateLimitError("Workday India office facets missing")
