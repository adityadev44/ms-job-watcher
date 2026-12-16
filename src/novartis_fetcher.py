"""Novartis's official India directory, including alternative Indian work sites."""
from datetime import datetime
from functools import lru_cache
import json
import re
import time

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get

_BASE = "https://www.novartis.com"
_SEARCH = _BASE + "/careers/career-search"
_JOB = re.compile(r"/careers/career-search/job/details/(req-\d+)-")


class Novartis(Board):
    @lru_cache(maxsize=128)
    def detail(self, url, timeout):
        soup = BeautifulSoup(get(url, timeout).content, "html.parser")
        match = _JOB.search(url)
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                schema = json.loads(script.get_text())
            except ValueError:
                continue
            for node in schema.get("@graph", []):
                if node.get("@type") != "JobPosting" or node.get("identifier") != match[1].upper():
                    continue
                body = " ".join(block.get_text(" ", strip=True) for block in soup.select(".job_description"))
                if body.strip():
                    places = [el.get_text(strip=True) for el in soup.select(".element_items")
                              if el.get_text(strip=True).endswith(", India")]
                    return body, node["datePosted"][:10], places
        raise RateLimitError("Novartis job identity or description missing")

    def load(self, timeout):
        jobs = {}
        target = 0
        # Drupal pagination can overlap on identical titles. Walk the reverse
        # ordering only when the unique IDs fall short of the advertised total.
        for direction in ("asc", "desc"):
            for page in range(60):
                params = {"country[0]": "LOC_IN", "sort": direction, "order": "Job Title", "page": page}
                soup = BeautifulSoup(get(_SEARCH, timeout, params=params).content, "html.parser")
                header = soup.select_one(".query-attribute")
                count = re.search(r"Showing ([\d,]+) results?", soup.get_text(" ", strip=True))
                if not header or not header.get_text(strip=True).startswith("India") or not count:
                    raise RateLimitError("Novartis India filter or total missing")
                target = max(target, int(count[1].replace(",", "")))
                for row in soup.select("tbody tr"):
                    link = row.select_one(".views-field-field-job-title a")
                    match = link and _JOB.match(link["href"])
                    if not match:
                        raise RateLimitError("Invalid Novartis job link")
                    key = match[1].upper()
                    if key in jobs:
                        continue
                    url = _BASE + link["href"]
                    country = row.select_one(".views-field-field-job-country").get_text(strip=True)
                    place = row.select_one(".views-field-field-job-work-location").get_text(strip=True)
                    if country == "India":
                        location = place + ", India"
                    else:
                        places = self.detail(url, timeout)[2]
                        if country.startswith("India"):
                            places = places + [place + ", India"]
                        if not places:
                            raise RateLimitError(f"No India site found for {key}")
                        location = "; ".join(places)
                    posted = row.select_one(".views-field-field-job-posted-date").get_text(strip=True)
                    jobs[key] = dict(id=key, application_url=url, title=link.get_text(strip=True),
                                     location=location, posting_date=datetime.strptime(posted, "%b %d, %Y").date().isoformat())
                if len(jobs) == target:
                    return list(jobs.values())
                if (page + 1) * 10 >= target or not soup.select_one('a[rel="next"], .pager__item--next a, .pager-next a'):
                    break
                time.sleep(0.15)
        raise RateLimitError(f"Novartis returned {len(jobs)} unique jobs of {target}")

    def fetch_job_description(self, application_url, timeout=20):
        return self.detail(application_url, timeout)[:2]


_board = Novartis()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
