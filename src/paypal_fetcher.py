"""Public PayPal Eightfold India jobs, keyed by original Workday requisition."""
from datetime import datetime, timezone
import re

from gcc_public_boards import Board, RateLimitError, get, text

_BASE = "https://paypal.eightfold.ai"


class PayPalBoard(Board):
    def load(self, timeout):
        jobs = {}
        offset = 0
        for _ in range(100):
            data = get(_BASE + "/api/pcsx/search", timeout, params={
                "domain": "paypal.com", "location": "India", "start": offset, "num": 10,
            }).json()["data"]
            rows, total = data["positions"], data["count"]
            if not isinstance(rows, list) or type(total) is not int or total < 0:
                raise RateLimitError("Invalid PayPal inventory")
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
            offset += len(rows)
            if len(jobs) == total:
                return list(jobs.values())
            if not rows or offset >= total:
                break
        raise RateLimitError("PayPal India inventory did not reconcile")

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
