"""Workday India listing API with public HTML job details."""
import json
import re

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, post, text


class IndiaWorkdayHTML(Board):
    def __init__(self, tenant, host, site):
        super().__init__()
        self.base = f"https://{host}.myworkdayjobs.com"
        self.api = f"{self.base}/wday/cxs/{tenant}/{site}/jobs"
        self.public = f"{self.base}/en-US/{site}"

    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        declared_total = None
        while offset < 1000:
            page = post(self.api, {
                "appliedFacets": {"locationCountry": ["c4f78be1a8f14da0ab49ce1162348a5e"]},
                "limit": 20, "offset": offset, "searchText": "",
            }, timeout)
            rows = page["jobPostings"]
            total = page["total"]
            if not isinstance(rows, list) or type(total) is not int or total < 0:
                raise RateLimitError("Invalid Workday inventory")
            if declared_total is None:
                declared_total = total
            for row in rows:
                path = row["externalPath"]
                if not path.startswith("/job/") or path in seen:
                    raise RateLimitError("Invalid or repeated Workday detail path")
                seen.add(path)
                url = self.public + path
                location = row.get("locationsText") or ""
                if not location or re.fullmatch(r"\d+ Locations?", location):
                    location = self._detail(url, timeout)[2]
                if not location:
                    continue
                jobs.append({
                    "id": path.rsplit("_", 1)[-1], "title": row["title"],
                    "location": location if re.search(r"\bindia\b", location, re.I) else location + ", India",
                    "posting_date": "", "application_url": url,
                })
            offset += len(rows)
            if offset >= declared_total:
                return jobs
            if not rows:
                raise RateLimitError("Workday India list ended before its total")
        raise RateLimitError("Workday India inventory exceeded the safety limit")

    def _detail(self, url, timeout):
        if url in self.descriptions:
            return self.descriptions[url]
        soup = BeautifulSoup(get(url, timeout).text, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if not isinstance(data, dict) or data.get("@type") != "JobPosting":
                continue
            places = data.get("jobLocation") or []
            if isinstance(places, dict):
                places = [places]
            cities = []
            for place in places:
                address = place.get("address") or {}
                if address.get("addressCountry", "").casefold() in ("india", "in"):
                    cities.append(address.get("addressLocality") or "India")
            description = text(data.get("description"))
            if not description:
                break
            result = description, (data.get("datePosted") or "")[:10], "; ".join(cities)
            self.descriptions[url] = result
            return result
        raise RateLimitError("Workday public page lacks a usable job description")

    def fetch_job_description(self, application_url, timeout=20):
        description, date, location = self._detail(application_url, timeout)
        if not location:
            raise RateLimitError("Workday public detail did not confirm India")
        return description, date


def published_detail(application_url, timeout):
    """Read an India JobPosting from the public link when a CXS detail is throttled."""
    from urllib.parse import urlsplit

    parts = urlsplit(application_url)
    match = re.fullmatch(r"([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com", parts.netloc)
    path = re.fullmatch(r"/(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)(/job/.+)", parts.path)
    if not match or not path or parts.scheme != "https":
        raise RateLimitError("Unsupported Workday posting URL")
    board = IndiaWorkdayHTML(match[1], f"{match[1]}.{match[2]}", path[1])
    return board.fetch_job_description(board.public + path[2].removesuffix("/apply"), timeout)
