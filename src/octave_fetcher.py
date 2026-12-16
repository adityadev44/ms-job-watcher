"""Octave's public official careers sitemap and job detail pages."""
import re
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, india_location

_BASE = "https://careers.octave.com"


class OctaveBoard(Board):
    def load(self, timeout):
        try:
            sitemap = ElementTree.fromstring(get(_BASE + "/sitemap.xml", timeout).text)
        except ElementTree.ParseError as exc:
            raise RateLimitError("Octave sitemap could not be parsed") from exc
        urls = [node.text for node in sitemap.findall("{*}url/{*}loc")]
        if not urls or len(urls) > 500 or not all(
            re.fullmatch(re.escape(_BASE) + r"/job/[^/]+/\d+/", url or "") for url in urls
        ):
            raise RateLimitError("Octave sitemap shape changed")

        def detail(url):
            page = BeautifulSoup(get(url, timeout).text, "html.parser")
            posting = page.select_one(".jobDisplayShell[itemtype$=JobPosting]")
            if posting is None:
                raise RateLimitError("Octave vacancy page missing")
            fields = {}
            for label in posting.select(".joblayouttoken-label"):
                value = label.find_next_sibling("span")
                if value:
                    fields[label.get_text(strip=True).rstrip(":")] = value.get_text(" ", strip=True)
            location = fields.get("Job Location (Short)")
            if not location:
                raise RateLimitError("Octave vacancy has no location")
            if not india_location(location):
                return None
            title = posting.select_one("[itemprop=title]")
            description = posting.select_one("[itemprop=description]")
            if not title or not description:
                raise RateLimitError("Octave title or description missing")
            return (fields.get("Req Id"), title.get_text(" ", strip=True),
                    india_location(location), url, description.get_text(" ", strip=True), "")

        jobs = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            for result in pool.map(detail, urls):
                if result and result[0] not in jobs:
                    jobs[result[0]] = self.entry(*result)
        return list(jobs.values())


_board = OctaveBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
