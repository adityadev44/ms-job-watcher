"""Retrieve a throttled Workday detail via the employer's public Eightfold board."""
import re
from urllib.parse import urlsplit

from deferred_source_http import get, RateLimitError
from gcc_public_boards import text


def alternative_detail(host, application_url, timeout):
    match = re.search(r"_(JR\d+)(?:-\d+)?(?:/apply)?/?$", urlsplit(application_url).path)
    if not match:
        return None
    requisition = match[1]
    domain = host.split(".", 1)[1]
    base = "https://" + host
    try:
        rows = get(base + "/api/pcsx/search", timeout, params={
            "domain": domain, "query": requisition, "location": "India", "start": 0, "num": 10,
        }).json()["data"]["positions"]
        for row in rows:
            if row["displayJobId"] != requisition or not str(row["id"]).isdigit():
                continue
            if not any(re.search(r"(?:^|,\s*)IN$", loc) for loc in row["standardizedLocations"]):
                continue
            data = get(base + "/api/apply/v2/jobs/" + str(row["id"]), timeout,
                       params={"domain": domain}).json()
            if (str(data["id"]) == str(row["id"]) and data["display_job_id"] == requisition
                    and not data.get("isPrivate") and (body := text(data["job_description"]))):
                return body, ""
    except (RateLimitError, ValueError, TypeError, AttributeError, KeyError):
        # The caller preserves the original 429 and the shared backoff.
        return None
    return None
