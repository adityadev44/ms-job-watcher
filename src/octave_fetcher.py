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

        self.incomplete = None

        def detail(url):
            page = BeautifulSoup(get(url, timeout).text, "html.parser")
            posting = page.select_one(".jobDisplayShell[itemtype$=JobPosting]")
            if posting is None:
                if page.select_one(".jobErrMsg"):
                    return None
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
        unavailable = 0
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(detail, url) for url in urls]
            for future in futures:
                try:
                    result = future.result()
                except RateLimitError:
                    unavailable += 1
                    continue
                if result and result[0] not in jobs:
                    jobs[result[0]] = self.entry(*result)
        if unavailable:
            self.incomplete = f"Octave unavailable pages: {unavailable} of {len(urls)}"
            if not jobs:
                raise RateLimitError(self.incomplete)
            print(f"[warn] {self.incomplete}")
        return list(jobs.values())

    def fetch_jobs(self, *args, **kwargs):
        page = super().fetch_jobs(*args, **kwargs)
        if not page and self.incomplete:
            raise RateLimitError(self.incomplete)
        return page


_board = OctaveBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
