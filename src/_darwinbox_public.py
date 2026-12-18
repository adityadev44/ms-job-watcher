"""Read public candidate boards. Listing summaries no longer contain full descriptions."""
import atexit
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from playwright.sync_api import Error, TimeoutError as BrowserTimeout, sync_playwright

from _playwright_startup import STARTUP_LOCK
from gcc_public_boards import Board, RateLimitError, text


class CandidateBoard(Board):
    def __init__(self, tenant, company="main"):
        super().__init__()
        self.company = company
        self.base = f"https://{tenant}.darwinbox.in/ms/candidatev2/{company}/careers/"
        self.driver = None
        self.page = None
        self.preview = None
        self.shortfall = None

    def close(self):
        if self.driver:
            self.driver.stop()
            self.driver = self.page = None

    def _capture_preview(self, response):
        # Only use a complete native first page from this exact employer.
        origin = urlsplit(self.base)
        target = urlsplit(response.url)
        if ((target.scheme, target.netloc, target.path) !=
                (origin.scheme, origin.netloc, "/ms/candidateapi/job/alljobs")
                or response.request.method != "POST" or not response.ok):
            return
        try:
            query = response.request.post_data_json
            if query == dict(companyId=self.company, page=1, limit=10, sort_option="new"):
                self.preview = response
        except (Error, ValueError):
            return

    def _open_board(self, timeout):
        with STARTUP_LOCK:
            self.driver = sync_playwright().start()
            atexit.register(self.close)
            browser = self.driver.firefox.launch()
        page = browser.new_page()
        for attempt in range(2):
            try:
                self.preview = None
                page.on("response", self._capture_preview)
                response = page.goto(self.base + "allJobs", wait_until="domcontentloaded",
                                     timeout=timeout * 1000)
                break
            except BrowserTimeout:
                if attempt:
                    raise
                page.close()
                page = browser.new_page()
        if response is None or not response.ok:
            status = response.status if response is not None else "no response"
            raise RateLimitError(f"Public job board returned {status}")
        if not page.url.startswith(self.base):
            raise RateLimitError("Darwinbox public board unavailable")
        # The site's own first search often starts *after* load. Let its
        # response handler run before issuing a competing inventory request.
        try:
            page.wait_for_load_state("load", timeout=4000)
        except BrowserTimeout:
            pass
        for _ in range(12):
            if self.preview is not None:
                break
            page.wait_for_timeout(250)
        if not page.url.startswith(self.base):
            raise RateLimitError("Darwinbox left the public board during startup")
        self.page = page

    def request(self, path, timeout, body=None):
        try:
            if not self.page:
                self._open_board(timeout)
            if path == "alljobs" and body and body["page"] == 1 and self.preview is not None:
                try:
                    data = self.preview.json()
                    if (data.get("status") == "success" and isinstance(data.get("data"), list)
                            and len(data["data"]) == data.get("job_counts")):
                        return data
                except (Error, ValueError, AttributeError):
                    pass
            script = """async ([path, body, timeout, company]) => {
                const options = {signal: AbortSignal.timeout(timeout)};
                if (body) Object.assign(options, {method: 'POST', headers: {'Content-Type':'application/json'},
                                                   body: JSON.stringify(body)});
                const r = await fetch('/ms/candidateapi/job/' + path + '?companyId=' + company, options);
                if (!r.ok) throw Error('Darwinbox HTTP ' + r.status);
                return r.json();
            }"""
            args = [path, body, timeout * 1000, self.company]
            try:
                result = self.page.evaluate(script, args)
            except Error as exc:
                # A navigation finishing in parallel can interrupt the first
                # read. Retry once on the same page, never on an HTTP denial.
                if "NetworkError when attempting to fetch resource" not in str(exc):
                    raise
                time.sleep(2)
                if not self.page.url.startswith(self.base):
                    raise RateLimitError("Darwinbox left the public board") from exc
                result = self.page.evaluate(script, args)
        except Error as exc:
            raise RateLimitError(f"Darwinbox public request failed: {exc}") from exc
        if result.get("status") != "success":
            raise RateLimitError("Darwinbox returned unsuccessful status")
        return result

    def fetch_jobs(self, *args, **kwargs):
        page = super().fetch_jobs(*args, **kwargs)
        if not page and self.shortfall:
            raise RateLimitError(self.shortfall)
        return page

    def load(self, timeout):
        seen, jobs = set(), []
        limit = 50
        for number in range(1, 101):
            try:
                data = self.request("alljobs", timeout, {"companyId": self.company, "page": number,
                                                         "sort_option": "new", "limit": limit})
            except RateLimitError as exc:
                # A rejected 50-row query may still have a valid native
                # ten-row preview. A denial must never trigger more calls.
                if not any(reason in str(exc) for reason in (
                    "NetworkError when attempting to fetch resource", "Darwinbox HTTP 400",
                    "Darwinbox HTTP 404"
                )):
                    raise
                if jobs:
                    self.shortfall = f"Darwinbox interrupted after {len(seen)} rows: {exc}"
                    return jobs
                if number != 1:
                    raise
                # Only the validated native preview uses ten-row offsets.
                # Never mix it with pages from the fifty-row sequence.
                limit = 10
                if self.preview is not None:
                    try:
                        data = self.preview.json()
                    except (Error, ValueError) as parse_error:
                        raise exc from parse_error
                elif "Darwinbox HTTP 404" in str(exc) or (
                        self.page is not None and self.page.url.startswith(self.base)):
                    # A network interruption can also lose the preview. Try the public
                    # board's native page size once on the same endpoint.
                    data = self.request("alljobs", timeout, {"companyId": self.company,
                                        "page": 1, "sort_option": "new", "limit": limit})
                else:
                    raise
                if (data.get("status") != "success" or not isinstance(data.get("data"), list)
                        or type(data.get("job_counts")) is not int or data["job_counts"] <= 0
                        or len(data["data"]) != min(limit, data["job_counts"])):
                    raise exc
            total, rows = data["job_counts"], data["data"]
            if type(total) is not int or total < 0 or not isinstance(rows, list):
                raise RateLimitError("Invalid Darwinbox inventory")
            for row in rows:
                key = row["id"]
                if not key or key in seen or not row["title"].strip():
                    raise RateLimitError("Invalid or repeated Darwinbox role")
                seen.add(key)
                locations = row.get("tool_tip_locations") or row.get("officelocations_without_area") or []
                india = [place.replace("\r", "").strip() for place in locations if "india" in place.lower()]
                if not india and row.get("country") != "India":
                    continue
                date = datetime.fromtimestamp(int(row["posted_on"]), timezone.utc).date() if row.get("posted_on") else ""
                jobs.append({"id": key, "title": row["title"].strip(), "location": "; ".join(india) or "India",
                             "posting_date": str(date), "application_url": f"{self.base}jobDetails/{key}?from=all"})
            if len(seen) == total:
                return jobs
            if not rows or len(seen) > total:
                break
        raise RateLimitError("Incomplete Darwinbox inventory")

    def fetch_job_description(self, application_url, timeout=20):
        if application_url not in self.descriptions:
            key = urlsplit(application_url).path.rsplit("/", 1)[-1]
            rows = self.request(key, timeout)["message"]["job"]
            if not rows or rows[0]["id"] != key or not (body := text(rows[0].get("jd"))):
                raise RateLimitError("Missing or mismatched Darwinbox detail")
            if body.strip().casefold() == "please enter job description":
                raise RateLimitError("Darwinbox supplied a placeholder description")
            self.descriptions[application_url] = body, ""
        return self.descriptions[application_url]
