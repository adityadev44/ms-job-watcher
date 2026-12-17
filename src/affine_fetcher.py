"""Affine's careers page publishes its Talintel inventory at /data/jobs.json."""
import re

from bs4 import BeautifulSoup
from closed_posting import ClosedPosting

from gcc_public_boards import Board, RateLimitError, get, india_location


_DETAIL = re.compile(r"https://talintel\.affineanalytics\.ai/careers/[a-f0-9-]{36}")


class Affine(Board):
    def load(self, timeout):
        data = get("https://affine.ai/data/jobs.json", timeout).json()
        if data.get("source") != "talintel" or not isinstance(data.get("jobs"), list):
            raise RateLimitError("Unexpected Affine inventory")
        jobs = []
        for row in data["jobs"]:
            location = india_location(row["location"])
            if not location:
                continue
            url = row["applyUrl"]
            if not _DETAIL.fullmatch(url) or not row["code"] or not row["title"].strip():
                raise RateLimitError("Invalid Affine listing")
            jobs.append({"id": row["code"], "title": row["title"].strip(),
                         "location": location, "application_url": url, "posting_date": ""})
        return jobs


fetch_jobs = Affine().fetch_jobs


def fetch_job_description(application_url, timeout=20):
    if not _DETAIL.fullmatch(application_url):
        raise RateLimitError("Invalid Talintel URL")
    try:
        response = get(application_url, timeout)
    except RateLimitError as exc:
        response = getattr(exc.__cause__, "response", None)
        if response is not None and response.status_code == 404 and response.url == application_url:
            page = BeautifulSoup(response.text, "html.parser")
            if "This role is no longer open" in page.stripped_strings:
                raise ClosedPosting("Affine confirmed the role is closed") from exc
        raise
    soup = BeautifulSoup(response.text, "html.parser")
    article = soup.select_one("main article")
    if not article or "Job Description" not in article.get_text():
        raise RateLimitError("Missing Affine job description")
    return article.get_text(" ", strip=True), ""
