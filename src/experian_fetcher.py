"""Experian's public Attrax careers site, scoped to its India location facet."""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board, text

_BASE = "https://jobs.experian.com"
_INDIA_FACET = "422"


class ExperianBoard(Board):
    def load(self, timeout):
        jobs = []
        seen = set()
        for page in range(1, 101):
            response = get(f"{_BASE}/jobs", timeout, params={"options": _INDIA_FACET, "page": page})
            soup = BeautifulSoup(response.text, "html.parser")
            facet = soup.select_one(f'[data-option-id="{_INDIA_FACET}"] [aria-label="India"]')
            total_node = soup.select_one(".attrax-pagination__total-results-hero")
            if not facet or not total_node:
                raise RateLimitError("Experian India facet or results count missing")
            total = int(total_node.get_text(strip=True).split()[0].replace(",", ""))
            for tile in soup.select(".attrax-vacancy-tile"):
                link = tile.select_one(".attrax-vacancy-tile__title")
                if not link:
                    continue
                url = urljoin(_BASE, link["href"])
                identity = re.fullmatch(r"https://jobs\.experian\.com/job/.+-jid-(\d+)", url)
                place = tile.select_one(".attrax-vacancy-tile__location-freetext")
                location = place.get_text(" ", strip=True).removeprefix("Location").strip() if place else ""
                if not identity or "attrax-vacancy-tile--india" not in tile.get("class", []):
                    raise RateLimitError("Experian returned a job outside its verified India inventory")
                job_id = identity[1]
                if job_id in seen:
                    raise RateLimitError("Experian repeated a listing during pagination")
                if not re.search(r"\bindia\b", location, re.I):
                    raise RateLimitError("Experian listing lacks its India location")
                seen.add(job_id)
                jobs.append({"id": job_id, "title": link.get_text(" ", strip=True),
                             "location": location, "application_url": url, "posting_date": ""})
            if len(seen) == total:
                return jobs
            if not soup.select_one(".attrax-pagination__next") or len(seen) > total:
                raise RateLimitError("Experian did not return its advertised India inventory")
        raise RateLimitError("Experian pagination exceeded the page limit")

    def fetch_job_description(self, application_url, timeout=20):
        if not application_url.startswith(f"{_BASE}/job/"):
            raise RateLimitError("Invalid Experian job URL")
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        for node in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(node.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return text(data.get("description")), (data.get("datePosted") or "")[:10]
        raise RateLimitError("Experian job detail has no JobPosting data")


_board = ExperianBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
