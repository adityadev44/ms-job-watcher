"""Zoho Recruit career pages: the full inventory is embedded in the page."""
import json
import re

from bs4 import BeautifulSoup

from deferred_source_http import get
from gcc_public_boards import Board, RateLimitError, india_location, target_offices, text


class ZohoCareers(Board):
    def __init__(self, site):
        super().__init__()
        self.url = site.rstrip("/") + "/jobs/Careers"

    def load(self, timeout):
        soup = BeautifulSoup(get(self.url, timeout).text, "html.parser")
        inventory = None
        for field in soup.select('input[type="hidden"][value^="["]'):
            rows = json.loads(field["value"], strict=False)
            # Other hidden fields hold form metadata, which has no job titles.
            if rows and all(isinstance(row, dict) and "Posting_Title" in row for row in rows):
                inventory = rows
                break
        if inventory is None:
            raise RateLimitError("Zoho careers inventory missing")
        jobs = []
        for row in inventory:
            if row.get("Country") != "India" or not row.get("Publish"):
                continue
            city = re.sub(r"\s+and\s+|,\s*", " | ", row.get("City") or "")
            # The state can name an excluded region for a multi-city posting.
            location = india_location(f"{target_offices(city)}, India".lstrip(", "))
            body = " ".join(filter(None, (text(row.get("Job_Description")), row.get("Required_Skills"))))
            jobs.append(self.entry(row["id"], row["Posting_Title"], location, f"{self.url}/{row['id']}",
                                   body, str(row.get("Date_Opened") or "")[:10]))
        return jobs
