"""Sapiens HiBob careers board. Read the job ads loaded by the public page."""
from _playwright_startup import STARTUP_LOCK
from playwright.sync_api import Error, sync_playwright

from gcc_public_boards import Board, RateLimitError, text

_BASE = "https://sapiens.careers.hibob.com"


class SapiensBoard(Board):
    def load(self, timeout):
        playwright = None
        try:
            with STARTUP_LOCK:
                playwright = sync_playwright().start()
                browser = playwright.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(timeout * 1000)
            with page.expect_response(_BASE + "/api/job-ad") as response:
                page.goto(_BASE + "/jobs", wait_until="domcontentloaded")
            if not response.value.ok:
                raise RateLimitError(f"HiBob job-ad returned HTTP {response.value.status}")
            rows = response.value.json().get("jobAdDetails")
        except Error as exc:
            raise RateLimitError(f"Sapiens careers page failed: {exc}") from exc
        finally:
            if playwright:
                playwright.stop()
        return self.parse(rows)

    def parse(self, rows):
        jobs, seen = [], set()
        if not isinstance(rows, list):
            raise RateLimitError("Invalid Sapiens inventory")
        for row in rows:
            places = [loc for loc in row.get("postingLocations", []) if loc["country"] == "India"]
            if not places and row.get("country") != "India":
                continue
            cities = sorted({loc["city"] for loc in places if loc.get("city")})
            location = ", ".join(cities + ["India"])
            identifier = row["id"]
            if identifier in seen:
                raise RateLimitError("Duplicate Sapiens posting")
            seen.add(identifier)
            description = " ".join(text(row.get(field) or "") for field in
                                   ("description", "responsibilities", "requirements")).strip()
            jobs.append(self.entry(identifier, row["title"], location, f"{_BASE}/jobs/{identifier}",
                                   description, row["publishedAt"][:10]))
        return jobs


_board = SapiensBoard()
fetch_jobs = _board.fetch_jobs
fetch_job_description = _board.fetch_job_description
