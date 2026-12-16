"""McDonald's corporate India vacancies from its official SuccessFactors site."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from deferred_source_http import RateLimitError, get
from gcc_public_boards import Board

_BASE = "https://jobs.mcdonalds.com"


class McDonaldsBoard(Board):
    def load(self, timeout):
        jobs, seen = [], set()
        offset = 0
        recovery = iter((1, 3))
        while True:
            response = get(_BASE + "/search/", timeout, params={
                "locationsearch": "India", "startrow": offset,
            })
            soup = BeautifulSoup(response.text, "html.parser")
            label = soup.select_one(".paginationLabel")
            counts = re.search(r"of\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None
            if not counts:
                if soup.select_one("#searchresults") and "no results" in soup.get_text(" ", strip=True).lower():
                    return []
                raise RateLimitError("McDonald's advertised vacancy count missing")
            total = int(counts[1].replace(",", ""))
            rows = soup.select("#searchresults tr.data-row")
            for row in rows:
                link = row.select_one("a.jobTitle-link")
                loc = row.select_one("td.colLocation span.jobLocation")
                if not link or not loc:
                    raise RateLimitError("McDonald's vacancy identity missing")
                path = link["href"]
                identifier = path.rstrip("/").rsplit("/", 1)[-1]
                if not path.startswith("/job/") or not identifier.isdigit():
                    raise RateLimitError("Invalid or repeated McDonald's vacancy")
                place = loc.get_text(" ", strip=True)
                if not re.search(r"\bindia\b", place, re.I):
                    if not re.search(r"\bhyderabad\b|,\s*IN$", place, re.I):
                        raise RateLimitError("McDonald's India filter leaked foreign vacancy")
                    place = re.sub(r",\s*IN$", "", place, flags=re.I) + ", India"
                if identifier in seen:
                    continue
                seen.add(identifier)
                jobs.append({"id": identifier, "title": link.get_text(" ", strip=True),
                             "location": place, "posting_date": "", "application_url": urljoin(_BASE, path)})
            offset += len(rows)
            if len(seen) >= total:
                return jobs
            if offset >= total:
                # Recover jobs missed at moving page boundaries using shifted offsets.
                offset = next(recovery, None)
                if offset is None:
                    raise RateLimitError(f"mcdonalds returned {len(seen)} unique jobs of {total}")
            if not rows:
                raise RateLimitError("McDonald's vacancies ended before advertised count")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).text, "html.parser")
        description = soup.select_one("[itemprop=description].jobdescription")
        date = soup.select_one("[itemprop=datePosted]")
        if not description or not (body := description.get_text(" ", strip=True)):
            raise RateLimitError("McDonald's vacancy description missing")
        published = date.get("content", "") if date else ""
        # The employer's introductory paragraphs describe the centre, not the role.
        match = re.search(r"\b(?:Job Description|Job Overview)\b[:\s]*", body, re.I)
        if match:
            body = body[match.end():]
        return body, published[:10]


_board = McDonaldsBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
