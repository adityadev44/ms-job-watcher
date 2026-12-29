"""thyssenkrupp group India jobs, from its public job sitemap.

The search page states how many jobs each country and city has. The sitemap must
contain exactly that many Indian postings, otherwise the read is incomplete.
Titles come from the posting addresses, which drop punctuation.
"""
import json
import re
from urllib.parse import unquote
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, text

_BASE = "https://jobs.thyssenkrupp.com"
_STATES = re.compile(
    r", (?:Andhra Pradesh|Assam|Bihar|Chandigarh|Chhattisgarh|Delhi|Goa|Gujarat|Haryana|Himachal Pradesh|"
    r"Jharkhand|Karnataka|Kerala|Madhya Pradesh|Maharashtra|Odisha|Punjab|Rajasthan|Tamil Nadu|Telangana|"
    r"Uttar Pradesh|Uttarakhand|West Bengal|India)$")


def _facet(page, name):
    marker = f'"data.locations.{name}":'
    start = page.find(marker)
    if start < 0:
        raise RateLimitError(f"thyssenkrupp {name} totals missing")
    return json.JSONDecoder().raw_decode(page[start + len(marker):])[0]


def _slug(value):
    return re.sub(r"[\s-]+", "-", value.strip())


class ThyssenkruppBoard(Board):
    def load(self, timeout):
        page = get(_BASE + "/en", timeout).text.replace("\\", "")
        countries = _facet(page, "country")
        if not countries:
            raise RateLimitError("thyssenkrupp country totals empty")
        total = countries.get("India", 0)
        if not total:
            return []
        cities = {place.split(", ")[0]: place for place in _facet(page, "cityState") if _STATES.search(place)}
        root = ElementTree.fromstring(get(_BASE + "/sitemap.xml", timeout).content)
        jobs = {}
        for node in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
            match = re.fullmatch(re.escape(_BASE) + r"/en/job/(.+)/([\w-]+)", unquote(node.text.strip()))
            city = match and next((c for c in cities if match[1].endswith("-" + _slug(c))), None)
            if city:
                title = match[1][:-len(_slug(city)) - 1].replace("-", " ")
                jobs[match[2]] = {
                    "id": match[2], "title": " ".join(title.split()), "location": f"{cities[city]}, India",
                    "application_url": node.text.strip(), "posting_date": ""}
        if len(jobs) != total:
            raise RateLimitError(f"thyssenkrupp sitemap has {len(jobs)} of {total} India jobs")
        return list(jobs.values())

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for node in soup.select('script[type="application/ld+json"]'):
            data = json.loads(node.string)
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                if body := text(data.get("description")):
                    return body, (data.get("datePosted") or "")[:10]
        raise RateLimitError("thyssenkrupp job description missing")


_board = ThyssenkruppBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
