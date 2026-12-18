"""Arctera-specific openings on Cloud Software Group's corporate directory."""
import json
import re

from bs4 import BeautifulSoup
from gcc_public_boards import Workday, RateLimitError, get, text

_BASE = "https://careers.cloud.com/jobs/"


class Arctera(Workday):
    def load(self, timeout):
        try:
            return self.corporate(timeout)
        except (RateLimitError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"[Arctera] Corporate inventory unavailable, using Workday: {exc}")
            return super().load(timeout)

    def corporate(self, timeout):
        page = get(_BASE + "search", timeout, params={"country_codes[]": "IN"})
        soup = BeautifulSoup(page.content, "html.parser")
        facet = soup.select_one('li[data-filter="country_code"][data-value="india"]')
        if not facet or not facet.select_one('input[value="IN"][checked]'):
            raise RateLimitError("Missing active India filter")
        links = {a["href"] for a in soup.select('a[href]') if a["href"].startswith(_BASE)}
        if not links or len(links) != int(facet["data-count"]):
            raise RateLimitError("Incomplete parent inventory")

        jobs, seen = [], set()
        for url in sorted(links):
            detail = BeautifulSoup(get(url, timeout).content, "html.parser")
            script = detail.select_one('script[type="application/ld+json"]')
            data = json.loads(script.string)
            match = re.search(r"Req ID:\s*(R\d+)\b", detail.get_text(" ", strip=True))
            locations = [p["address"].get("addressLocality") or "India" for p in data["jobLocation"]
                         if p["address"]["addressCountry"] == "IN"]
            description = text(data["description"])
            if (data["@type"] != "JobPosting" or not locations or not description
                    or not match or match[1] in seen or not data["title"]):
                raise RateLimitError("Invalid Cloud Software Group posting")
            seen.add(match[1])
            role = re.split(r"\bAbout Us\s*:", description, maxsplit=1, flags=re.I)[0]
            if re.search(r"\bArctera\b", data["title"] + " " + role, re.I):
                jobs.append(self.entry(match[1], data["title"], "; ".join(locations) + ", India",
                                       url, description, data["datePosted"][:10]))
        print(f"[Arctera] Verified {len(seen)} parent India postings, {len(jobs)} Arctera roles")
        return jobs


_board = Arctera('tibco.wd5.myworkdayjobs.com', 'tibco', 'Cloud_Software_Group', employer='Arctera')
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
