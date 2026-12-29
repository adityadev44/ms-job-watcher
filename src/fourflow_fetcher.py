"""4flow India jobs from its public job sitemap.

Only a posting's own page names its office, and most of the board is European
consulting. Pages are opened only for titles in the watcher's title family;
other titles could never match, so they are left out.
"""
import json
import re
import time
from pathlib import Path
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from _index_boards import _job, _places
from gcc_public_boards import Board, RateLimitError, get, text
from matcher import load_config, passes_title_family_check

_BASE = "https://careers.4flow.com"
_CONFIG = Path(__file__).parent.parent / "config.yaml"


class FourflowBoard(Board):
    def _posting(self, url, timeout):
        soup = BeautifulSoup(get(url, timeout).content, "html.parser")
        for node in soup.select('script[type="application/ld+json"]'):
            data = json.loads(node.string)
            for item in data.get("@graph", [data]) if isinstance(data, dict) else data:
                if item.get("@type") == "JobPosting":
                    return item
        raise RateLimitError("4flow job details missing")

    def load(self, timeout):
        root = ElementTree.fromstring(get(_BASE + "/sitemap-jobs.xml", timeout).content)
        listed = {node.text.strip() for node in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
        soup = BeautifulSoup(get(_BASE + "/search", timeout).content, "html.parser")
        titles = {link["href"]: link.get_text(" ", strip=True)
                  for link in soup.select(f'a[href^="{_BASE}/jobs/"]') if link.get_text(strip=True)}
        if not listed or set(titles) != listed:
            raise RateLimitError(f"4flow lists {len(titles)} jobs but its sitemap has {len(listed)}")
        family = load_config(_CONFIG)["matching"]["title_family"]
        jobs = []
        for url, title in titles.items():
            if not passes_title_family_check({"title": title}, family):
                continue
            item = self._posting(url, timeout)
            places = item.get("jobLocation") or []
            places = [place["address"] for place in (places if isinstance(places, list) else [places])]
            if not places:
                raise RateLimitError("4flow job location missing")
            # The site gives country names in German.
            india = [place["addressLocality"] for place in places
                     if re.fullmatch(r"India|Indien|IN", place.get("addressCountry") or "")]
            if india:
                job = _job(url.rsplit("/", 1)[-1], title, _places(india), url, (item.get("datePosted") or "")[:10])
                self.entry(job["id"], title, job["location"], url, text(item.get("description")), job["posting_date"])
                jobs.append(job)
            time.sleep(0.2)
        return jobs


_board = FourflowBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
