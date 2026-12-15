"""WirelessCar's official India Teamtailor board."""
import json
import re

from bs4 import BeautifulSoup

from gcc_public_boards import Board, RateLimitError, get, text

_BASE = "https://career.wirelesscar.com"


class WirelessCarBoard(Board):
    def load(self, timeout):
        soup = BeautifulSoup(get(_BASE + "/jobs?country=India", timeout).text, "html.parser")
        count = next((match for heading in soup.select("h2")
                      if (match := re.fullmatch(r"(\d+) jobs?(?: \(out of \d+\))?",
                                               heading.get_text(" ", strip=True)))), None)
        urls = {
            match[1]: link["href"]
            for link in soup.select("a[href]")
            if (match := re.fullmatch(re.escape(_BASE) + r"/jobs/(\d+)-[^/?]+", link["href"]))
        }
        if count is None or len(urls) != int(count[1]):
            raise RateLimitError("WirelessCar board count could not be confirmed")
        jobs = []
        for job_id, url in urls.items():
            detail = BeautifulSoup(get(url, timeout).text, "html.parser")
            for script in detail.select('script[type="application/ld+json"]'):
                data = json.loads(script.get_text())
                if isinstance(data, dict) and data.get("@type") == "JobPosting":
                    break
            else:
                raise RateLimitError("WirelessCar job details missing")
            cities = [address["addressLocality"]
                      for loc in data.get("jobLocation", [])
                      if (address := loc.get("address", {})).get("addressCountry") == "IN"
                      and address.get("addressLocality")]
            if not cities:
                raise RateLimitError("WirelessCar India board returned a job without India location")
            jobs.append(self.entry(job_id, data.get("title"), ", ".join(cities + ["India"]),
                                   url, text(data.get("description")), (data.get("datePosted") or "")[:10]))
        return jobs


_board = WirelessCarBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
