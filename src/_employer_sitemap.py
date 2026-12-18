"""Recover confirmed India postings on four employer boards during CXS outages."""
from functools import wraps
import html
import json
import re
import time
from xml.etree import ElementTree

from bs4 import BeautifulSoup
import requests

from gcc_public_boards import text
from workday_inventory import WorkdayPage


def _recover(public, timeout, path_id):
    # These employer sitemaps expose at most 100 global jobs without next links.
    response = requests.get(public + "/siteMap.xml", timeout=timeout)
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    jobs = {}
    deadline = time.monotonic() + 60
    for node in root.findall("./{*}url/{*}loc")[:100]:
        url = node.text or ""
        if not url.startswith(public + "/job/"):
            continue
        place = url[len(public + "/job/"):].partition("/")[0]
        if not re.search(r"^(?:IN---|IND-)|india|mumbai|bangalore|bengaluru|pune|hyderabad|chennai|gurgaon|gurugram|noida", place, re.I):
            continue
        if time.monotonic() >= deadline:
            break
        time.sleep(1)
        try:
            response = requests.get(url, timeout=timeout)
            if response.status_code == 429:
                break
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            for script in soup.select('script[type="application/ld+json"]'):
                data = json.loads(script.get_text())
                if not isinstance(data, dict) or data.get("@type") != "JobPosting":
                    continue
                locations = data.get("jobLocation") or []
                if isinstance(locations, dict):
                    locations = [locations]
                addresses = [p["address"] for p in locations]
                cities = [a.get("addressLocality") or "India" for a in addresses
                          if a.get("addressCountry") in ("India", "IN")]
                key = data["identifier"]["value"]
                suffix = url.rsplit("_", 1)[-1]
                if not cities or not key or not re.fullmatch(re.escape(key) + r"(?:-\d+)?", suffix):
                    continue
                key = suffix if path_id else key
                description = text(data["description"])
                if description and data["title"]:
                    jobs[key] = dict(id=key, title=html.unescape(data["title"]),
                                     location="; ".join(cities) + ", India",
                                     application_url=url, description=description,
                                     posting_date=(data.get("datePosted") or "")[:10])
        except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
            continue
    return list(jobs.values())


def recover_on_throttle(fetch, public, error, *, path_id=False):
    rows = None
    reason = ""

    @wraps(fetch)
    def wrapped(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        nonlocal rows, reason
        if rows is None:
            try:
                return fetch(keyword, location, num=num, start=start, sort_by=sort_by, timeout=timeout)
            except error as exc:
                if not re.search("429|rate limited", str(exc), re.I):
                    raise
                reason = f"{exc}. Employer sitemap coverage incomplete"
                rows = []
                try:
                    hint = getattr(exc, "retry_after", "")
                    if hint and (not hint.isdecimal() or int(hint) > 60):
                        raise error(reason) from exc
                    time.sleep(max(15, int(hint or 0)))
                    rows = _recover(public, min(timeout, 8), path_id)
                except (requests.RequestException, ElementTree.ParseError):
                    pass
                if start:
                    # Native offsets do not apply to a different source.
                    raise error(reason) from exc
        page = rows[start:start + num]
        if not page:
            # Signal the gap to matcher even after recovering usable rows.
            raise error(reason)
        # Never certify a sitemap as a complete India inventory.
        return WorkdayPage(page, {"jobPostings": page})
    return wrapped
