"""Short-lived public descriptions only. Inventory and seen history stay independent."""
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

TTL = 6 * 3600


def cache_file(source, job):
    directory = os.getenv("WORKDAY_DETAIL_CACHE")
    url = job.get("application_url") or ""
    if not directory:
        return None
    parts = urlsplit(url)
    guidewire = (parts.netloc == "wd5.myworkdaysite.com"
                 and parts.path.startswith("/recruiting/guidewire/external/job/"))
    microsoft = (source == "Microsoft" and parts.netloc == "apply.careers.microsoft.com"
                 and parts.path.startswith("/careers/job/"))
    rippling = (source == "Rippling" and parts.netloc == "ats.rippling.com"
                and parts.path == "/rippling/jobs/" + str(job["id"]))
    if parts.scheme != "https" or not (rippling or microsoft or guidewire or (parts.hostname or "").endswith(".myworkdayjobs.com")):
        return None
    identity = [source, url, job["id"], job["title"], job["location"], job["posting_date"]]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    return Path(directory) / (key + ".json")


def read(path, *, throttled=False):
    if path is None:
        return None
    try:
        stamp, body, date = json.loads(path.read_text(encoding="utf-8"))
        if (type(stamp) in (int, float) and 0 <= time.time() - stamp < (86400 if throttled else TTL)
                and isinstance(body, str) and body.strip() and isinstance(date, str)):
            return body, date
    except (OSError, ValueError, TypeError):
        pass
    return None


def write(path, body, date):
    if path is None or not isinstance(body, str) or not body.strip():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([time.time(), body, date or ""]), encoding="utf-8")
    except OSError:
        pass
