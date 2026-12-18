"""Public PayPal Eightfold India jobs, keyed by original Workday requisition."""
from datetime import datetime, timezone
import re

from gcc_public_boards import RateLimitError, get, text

from _eightfold_boundaries import IndiaPositions

_BASE = "https://paypal.eightfold.ai"


class PayPalBoard(IndiaPositions):
    def load(self, timeout):
        rows = self.positions(get, _BASE, "paypal.com", timeout)
        jobs = {}
        for row in rows:
            key, path = row["displayJobId"], row["positionUrl"]
            places = [loc for loc in row["locations"] if re.search(r"\bIndia$", loc, re.I)]
            if (not re.fullmatch(r"R\d+", key) or row["atsJobId"] != key
                    or not str(row["id"]).isdigit() or path != f"/careers/job/{row['id']}"
                    or not places or not row["name"]):
                raise RateLimitError("Invalid PayPal India vacancy")
            jobs[key] = dict(id=key, title=row["name"], location="; ".join(places),
                             posting_date=datetime.fromtimestamp(row["postedTs"], timezone.utc).date().isoformat(),
                             application_url=_BASE + path)
        if len(jobs) != len(rows):
            self.shortfall = "PayPal repeated a requisition across distinct positions"
        return list(jobs.values())

    def fetch_job_description(self, application_url, timeout=20):
        key = next((j["id"] for j in self.jobs or [] if j["application_url"] == application_url), None)
        if not key:
            raise RateLimitError("Unknown PayPal vacancy")
        identifier = application_url.rsplit("/", 1)[-1]
        data = get(_BASE + "/api/apply/v2/jobs/" + identifier, timeout,
                   params={"domain": "paypal.com"}).json()
        if (str(data["id"]) != identifier or data["display_job_id"] != key
                or data.get("isPrivate") or not (body := text(data["job_description"]))):
            raise RateLimitError("Missing or mismatched PayPal job")
        return body, ""


_board = PayPalBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
