"""Small adapters for the public job systems used by GCC Index employers.

Each reads a complete inventory once. A partial or changed response raises, so
it can never look like an employer with no openings.
"""
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urljoin
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from deferred_source_http import HEADERS, get
from _phenom_india import IndiaCareers
from gcc_public_boards import Board, RateLimitError, india_location, post, target_offices, text


def _places(names):
    """Join office names, keep the target offices and mark them as India."""
    names = [" ".join(name.split()).strip(" ,") for name in names if name and name.strip(" ,")]
    joined = target_offices("; ".join(dict.fromkeys(names)))
    return india_location(joined) or f"{joined}, India".lstrip(", ")


def _job(job_id, title, location, url, date=""):
    if not job_id or not title or not title.strip() or not url:
        raise RateLimitError("Missing job identity")
    return {"id": str(job_id), "title": " ".join(title.split()), "location": location,
            "application_url": url, "posting_date": date}


def _collect(read, limit=60):
    """Follow `read(offset) -> (jobs, total, ids on this page)` until every posting is seen."""
    jobs, seen, offset = {}, set(), 0
    for _ in range(limit):
        rows, total, ids = read(offset)
        if type(total) is not int or total < 0:
            raise RateLimitError("Invalid inventory total")
        jobs.update((row["id"], row) for row in rows)
        seen.update(ids)
        offset += len(ids)
        if offset >= total:
            if len(seen) != total:
                # Overlapping pages hide postings, so this read is not complete.
                raise RateLimitError(f"Read {len(seen)} distinct postings of {total}")
            return list(jobs.values())
        if not ids:
            raise RateLimitError(f"Inventory ended at {offset} of {total}")
        time.sleep(0.2)
    raise RateLimitError("Inventory exceeded the page limit")


def _with_retries(method, url, timeout, system, **kwargs):
    for attempt in range(3):
        try:
            response = method(url, timeout=timeout, **kwargs)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt == 2:
                raise RateLimitError(f"{system} search failed: {exc}") from exc
            time.sleep(2 ** attempt)


def _required(body):
    if not body or not body.strip():
        raise RateLimitError("Job description missing")
    return body.strip()


class OracleSite(Board):
    def __init__(self, host, site, india=None):
        """`india` is the site's own location ID for India, for very large sites."""
        super().__init__()
        self.site = site
        self.india = india
        self.api = f"https://{host}.oraclecloud.com/hcmRestApi/resources/latest/"
        self.public = f"https://{host}.oraclecloud.com/hcmUI/CandidateExperience/en/sites/{site}/job/"

    def _page(self, offset, timeout):
        finder = f"findReqs;siteNumber={self.site},limit=100,offset={offset},sortBy=POSTING_DATES_DESC"
        if self.india:
            finder += f",selectedLocationsFacet={self.india}"
        item = get(self.api + "recruitingCEJobRequisitions", timeout, params={
            "onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder}).json()["items"][0]
        rows = []
        for row in item["requisitionList"]:
            names = [row.get("PrimaryLocation") or ""]
            names += [place.get("Name") or "" for place in row.get("secondaryLocations") or []]
            india = [name for name in names if re.search(r"\bIndia\b", name)]
            if india:
                rows.append(_job(row["Id"], row["Title"], _places(india), f"{self.public}{row['Id']}",
                                 (row.get("PostedDate") or "")[:10]))
        return rows, item["TotalJobsCount"], [row["Id"] for row in item["requisitionList"]]

    def load(self, timeout):
        return _collect(lambda offset: self._page(offset, timeout))

    def fetch_job_description(self, application_url, timeout=20):
        job_id = application_url.rsplit("/", 1)[-1]
        items = get(self.api + "recruitingCEJobRequisitionDetails", timeout, params={
            "onlyData": "true", "expand": "all",
            "finder": f'ById;Id="{job_id}",siteNumber={self.site}'}).json().get("items") or [{}]
        job = items[0]
        body = " ".join(text(job.get(key)) for key in (
            "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
        return _required(body), str(job.get("ExternalPostedStartDate") or "")[:10]


class SmartRecruiters(Board):
    def __init__(self, company):
        super().__init__()
        self.api = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
        self.public = f"https://jobs.smartrecruiters.com/{company}/"

    def _page(self, offset, timeout):
        data = get(self.api, timeout, params={"country": "in", "limit": 100, "offset": offset}).json()
        rows = []
        for row in data["content"]:
            if row["location"]["country"].lower() != "in":
                raise RateLimitError("SmartRecruiters ignored the India filter")
            rows.append(_job(row["id"], row["name"], _places([row["location"].get("city")]),
                             self.public + str(row["id"]), (row.get("releasedDate") or "")[:10]))
        return rows, data["totalFound"], [row["id"] for row in data["content"]]

    def load(self, timeout):
        jobs = _collect(lambda offset: self._page(offset, timeout))
        # An unknown company also answers with zero postings.
        if not jobs and not get(self.api, timeout, params={"limit": 1}).json()["totalFound"]:
            raise RateLimitError("SmartRecruiters inventory missing")
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        job = get(f"{self.api}/{application_url.rsplit('/', 1)[-1]}", timeout).json()
        sections = job["jobAd"]["sections"]
        return _required(" ".join(text((sections.get(key) or {}).get("text")) for key in (
            "jobDescription", "qualifications", "additionalInformation"))), (job.get("releasedDate") or "")[:10]


def _read_until(response, marker, limit=60):
    """Read a page only as far as needed; some sites send a very slow, heavy footer."""
    started, page = time.monotonic(), b""
    try:
        with response:
            for chunk in response.iter_content(16384):
                page += chunk
                if re.search(marker, page):
                    break
                if time.monotonic() - started > limit:
                    raise RateLimitError("Career page took too long to load")
    except requests.RequestException as exc:
        raise RateLimitError(f"Career page download failed: {exc}") from exc
    return page


def _successfactors_description(url, timeout):
    soup = BeautifulSoup(_read_until(get(url, timeout, stream=True), rb'id="footer'), "html.parser")
    # Long postings are split into several description blocks.
    blocks = soup.select('[itemprop="description"]') or soup.select(".jobdescription") or soup.select(".jobDisplay")
    return _required(" ".join(block.get_text(" ", strip=True) for block in blocks)), ""


class SuccessFactorsPage(Board):
    """Career sites that render search results as table rows or tiles."""

    def __init__(self, base):
        super().__init__()
        self.base = base

    def _page(self, offset, timeout):
        page = get(self.base + "/search/", timeout, params={
            "q": "", "locationsearch": "India", "startrow": offset}).text
        soup = BeautifulSoup(page, "html.parser")
        # With no match the site lists its newest jobs worldwide instead.
        if soup.select_one(".noresults, #noresults"):
            if offset:
                raise RateLimitError("SuccessFactors results ended early")
            return [], 0, []
        label = soup.select_one(".paginationLabel")
        total = (re.search(r"\bof\s+([\d,]+)", label.get_text(" ", strip=True)) if label else None) or re.search(
            r'jobRecordsFound:\s*parseInt\("(\d+)"\)', page)
        if not total:
            raise RateLimitError("SuccessFactors search total missing")
        cards = soup.select("tr.data-row, li.job-tile")
        rows, ids = [], []
        for card in cards:
            link = card.select_one("a.jobTitle-link")
            path = link["href"]
            ids.append(path)
            place = card.select_one('td.colLocation, [id$="-section-location-value"], '
                                    '[id$="-section-multilocation-value"], .jobLocation')
            location = place.get_text(" ", strip=True)
            # Country is the "IN" before an optional postcode. Indiana is "IN, US".
            if not re.search(r",\s*IN(?:,\s*[\d ]+)?(?:\s*\+.*)?$|\bIndia\b", location):
                continue
            location = re.sub(r",\s*IN(?=,|\s|$)", ", India", location)
            rows.append(_job(path.rstrip("/").rsplit("/", 1)[-1], link.get_text(" ", strip=True),
                             _places([location]), urljoin(self.base, path)))
        return rows, int(total[1].replace(",", "")), ids

    def load(self, timeout):
        return _collect(lambda offset: self._page(offset, timeout))

    def fetch_job_description(self, application_url, timeout=20):
        return _successfactors_description(application_url, timeout)


class SuccessFactorsSearch(Board):
    """Newer career sites that load results from their own search service."""

    def __init__(self, base, locale="en_US"):
        super().__init__()
        self.base = base
        self.locale = locale

    def load(self, timeout):
        session = requests.Session()
        session.headers.update(HEADERS)
        pattern = rb'CSRFToken\s*=\s*"([^"]+)"'
        token = re.search(pattern, _read_until(self._send(session.get, "/search/", timeout, stream=True), pattern))
        if not token:
            raise RateLimitError("SuccessFactors search token missing")
        return _collect(lambda offset: self._page(session, token[1].decode(), offset, timeout))

    def _send(self, method, path, timeout, **kwargs):
        return _with_retries(method, self.base + path, timeout, "SuccessFactors", **kwargs)

    # Without a fixed order this service reshuffles its results between pages.
    def _page(self, session, token, offset, timeout):
        data = self._send(session.post, "/services/recruiting/v1/jobs", timeout, headers={
            "x-csrf-token": token}, json={
            "locale": self.locale, "pageNumber": offset // 10, "sortBy": "date", "keywords": "", "location": "India",
            "facetFilters": {}, "brand": "", "skills": [], "categoryId": 0, "alertId": "", "rcmCandidateId": ""}).json()
        rows = []
        for entry in data["jobSearchResult"]:
            row = entry["response"]
            places = [text(place) for place in row.get("jobLocationShort") or []]
            india = [re.sub(r"\bIND\b", "India", place) for place in places if re.search(r"\bIND\b|\bIndia\b", place)]
            if places and not india:
                continue
            slug = quote(text(row.get("urlTitle") or "job"), safe="%-&")
            brand = f"/{row['brandUrl']}" if row.get("brandUrl") else ""
            rows.append(_job(row["id"], text(row["unifiedStandardTitle"]), _places(india or ["India"]),
                             f"{self.base}{brand}/job/{slug}/{row['id']}-{self.locale}"))
        return rows, data["totalJobs"], [entry["response"]["id"] for entry in data["jobSearchResult"]]

    def fetch_job_description(self, application_url, timeout=20):
        return _successfactors_description(application_url, timeout)


class RadancyIndia(Board):
    """Radancy (TalentBrew) sites, through their India location page."""

    def __init__(self, base, org):
        super().__init__()
        self.base = base
        self.url = f"{base}/location/india-jobs/{org}/1269750/2"

    def load(self, timeout):
        jobs, page = {}, 1
        while page <= 60:
            url = self.url if page == 1 else f"{self.url}/{page}"
            soup = BeautifulSoup(get(url, timeout).content, "html.parser")
            results = soup.select_one('#search-results[data-facet-term="1269750"]')
            if not results or results.get("data-current-page") != str(page):
                raise RateLimitError(f"India results page {page} missing")
            total, size = int(results["data-total-job-results"]), int(results["data-records-per-page"])
            for link in results.select('a[data-job-id][href*="/job/"]'):
                selector = '[class*="job-location"], .location'
                place = link.select_one(selector) or link.parent.select_one(selector)
                location = place.get_text(" ", strip=True).removeprefix("Location:").strip() if place else ""
                if not location:
                    raise RateLimitError("India posting has no location")
                jobs[link["data-job-id"]] = _job(
                    link["data-job-id"], link.select_one("h2, h3").get_text(" ", strip=True),
                    _places([location]) if "multiple" not in location.lower() else "India",
                    urljoin(self.base, link["href"]))
            if page * size >= total:
                if len(jobs) != total:
                    raise RateLimitError(f"Read {len(jobs)} of {total} India postings")
                return list(jobs.values())
            page += 1
            time.sleep(0.2)
        raise RateLimitError("India results exceeded the page limit")

    def fetch_job_description(self, application_url, timeout=20):
        soup = BeautifulSoup(get(application_url, timeout).content, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text(), strict=False)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return _required(text(data.get("description"))), (data.get("datePosted") or "")[:10]
        body = soup.select_one(".ats-description, .job-description")
        return _required(body.get_text(" ", strip=True) if body else ""), ""


class EightfoldSearch(Board):
    def __init__(self, base, domain):
        super().__init__()
        self.base = base
        self.domain = domain

    def _data(self, path, timeout, **params):
        payload = get(f"{self.base}/api/pcsx/{path}", timeout, params={"domain": self.domain, **params}).json()
        if payload.get("status") != 200:
            raise RateLimitError("Eightfold search failed")
        return payload["data"]

    def _page(self, offset, timeout):
        data = self._data("search", timeout, query="", location="India", start=offset)
        rows = []
        for row in data["positions"]:
            india = [place for place in row.get("locations") or [] if re.search(r"\bIndia\b", place)]
            if india:
                rows.append(_job(row["id"], row["name"], _places(india), f"{self.base}/careers/job/{row['id']}",
                                 datetime.fromtimestamp(row["postedTs"], timezone.utc).date().isoformat()))
        return rows, data["count"], [row["id"] for row in data["positions"]]

    def load(self, timeout):
        return _collect(lambda offset: self._page(offset, timeout))

    def fetch_job_description(self, application_url, timeout=20):
        data = self._data("position_details", timeout, position_id=application_url.rsplit("/", 1)[-1], hl="en")
        return _required(text(data.get("jobDescription"))), ""


class TeamtailorFeeds(Board):
    """One or more Teamtailor sites, through their public RSS feeds."""

    _NS = {"tt": "https://teamtailor.com/locations"}

    def __init__(self, *sites):
        super().__init__()
        self.sites = sites

    def load(self, timeout):
        jobs = []
        for site in self.sites:
            try:
                channel = ElementTree.fromstring(get(f"https://{site}/jobs.rss", timeout).content).find("channel")
            except ElementTree.ParseError as exc:
                raise RateLimitError(f"{site} feed is not valid XML") from exc
            if channel is None or channel.find("link") is None:
                raise RateLimitError(f"{site} feed missing")
            for item in channel.findall("item"):
                places = [(p.findtext("tt:city", "", self._NS) or p.findtext("tt:name", "", self._NS))
                          for p in item.findall(".//tt:location", self._NS)
                          if p.findtext("tt:country", "", self._NS) == "India"]
                if places:
                    date = parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
                    link = item.findtext("link")
                    jobs.append(self.entry(item.findtext("guid"), item.findtext("title"), _places(places), link,
                                           text(item.findtext("description")), date))
        return jobs


class Comeet(Board):
    """Comeet publishes every position, with its details, in the hosted page."""

    def __init__(self, company, uid):
        super().__init__()
        self.url = f"https://www.comeet.com/jobs/{company}/{uid}"

    def load(self, timeout):
        page = get(self.url, timeout).text
        marker = re.search(r"COMPANY_POSITIONS_DATA\s*=\s*(?=\[)", page)
        if not marker:
            raise RateLimitError("Comeet positions missing")
        jobs = []
        for row in json.JSONDecoder().raw_decode(page[marker.end():])[0]:
            place = row.get("location") or {}
            if place.get("country") != "IN":
                continue
            details = (row.get("custom_fields") or {}).get("details") or []
            body = " ".join(text(part.get("value")) for part in details)
            jobs.append(self.entry(row["uid"], row["name"], _places([place.get("city") or place.get("name")]),
                                   row["url_comeet_hosted_page"], body, (row.get("time_updated") or "")[:10]))
        return jobs


class Workable(Board):
    def __init__(self, account):
        super().__init__()
        self.account = account
        self.api = f"https://apply.workable.com/api/v3/accounts/{account}/jobs"

    def load(self, timeout):
        jobs, seen, token = [], 0, None
        for _ in range(50):
            body = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
            data = post(self.api, {**body, "token": token} if token else body, timeout)
            for row in data["results"]:
                india = [p.get("city") or "India" for p in row.get("locations") or [row["location"]]
                         if p.get("countryCode") == "IN"]
                if india:
                    jobs.append(_job(row["shortcode"], row["title"], _places(india),
                                     f"https://apply.workable.com/{self.account}/j/{row['shortcode']}/",
                                     (row.get("published") or "")[:10]))
            seen += len(data["results"])
            token = data.get("nextPage")
            if not token:
                if seen != data["total"]:
                    raise RateLimitError(f"Workable returned {seen} of {data['total']} jobs")
                return jobs
        raise RateLimitError("Workable inventory exceeded the page limit")

    def fetch_job_description(self, application_url, timeout=20):
        code = application_url.rstrip("/").rsplit("/", 1)[-1]
        job = get(f"https://apply.workable.com/api/v2/accounts/{self.account}/jobs/{code}", timeout).json()
        return _required(" ".join(text(job.get(key)) for key in ("description", "requirements"))), (
            job.get("published") or "")[:10]


class Breezy(Board):
    def __init__(self, company):
        super().__init__()
        self.url = f"https://{company}.breezy.hr/json"

    def load(self, timeout):
        rows = get(self.url, timeout).json()
        if not isinstance(rows, list):
            raise RateLimitError("Breezy inventory missing")
        jobs = []
        for row in rows:
            places = [row.get("location") or {}, *(row.get("locations") or [])]
            india = [p.get("city") or "India" for p in places if (p.get("country") or {}).get("id") == "IN"]
            if india:
                jobs.append(_job(row["id"], row["name"], _places(india), row["url"], (row.get("published_date") or "")[:10]))
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        body = BeautifulSoup(get(application_url, timeout).text, "html.parser").select_one(".description")
        return _required(body.get_text(" ", strip=True) if body else ""), ""


class BambooHR(Board):
    def __init__(self, company):
        super().__init__()
        self.base = f"https://{company}.bamboohr.com/careers/"

    def _detail(self, job_id, timeout):
        return get(f"{self.base}{job_id}/detail", timeout).json()["result"]["jobOpening"]

    def load(self, timeout):
        data = get(self.base + "list", timeout).json()
        rows = data["result"]
        if not isinstance(rows, list) or data.get("meta", {}).get("totalCount", len(rows)) != len(rows):
            raise RateLimitError("Incomplete BambooHR inventory")
        jobs = []
        for row in rows:
            # The list omits the country, which only the posting itself carries.
            job = self._detail(row["id"], timeout)
            place = job.get("location") or {}
            if place.get("addressCountry") == "India":
                jobs.append(self.entry(row["id"], job["jobOpeningName"], _places([place.get("city")]),
                                       f"{self.base}{row['id']}", text(job.get("description")),
                                       (job.get("datePosted") or "")[:10]))
        return jobs


class Trakstar(Board):
    def __init__(self, company):
        super().__init__()
        self.base = f"https://{company}.hire.trakstar.com"

    def load(self, timeout):
        soup = BeautifulSoup(get(self.base + "/", timeout).text, "html.parser")
        links = soup.select('a[href^="/jobs/"]')
        if not links:
            raise RateLimitError("Trakstar openings missing")
        jobs = {}
        for link in links:
            country = link.select_one(".meta-job-location-country")
            if country and country.get_text(strip=True) == "India":
                city = link.select_one(".meta-job-location-city")
                job_id = link["href"].strip("/").rsplit("/", 1)[-1]
                jobs[job_id] = _job(job_id, link.select_one(".js-job-list-opening-name").get_text(" ", strip=True),
                                    _places([city.get_text(" ", strip=True) if city else ""]),
                                    self.base + link["href"])
        return list(jobs.values())

    def fetch_job_description(self, application_url, timeout=20):
        body = BeautifulSoup(get(application_url, timeout).text, "html.parser").select_one(".jobdesciption, .jobdescription")
        return _required(body.get_text(" ", strip=True) if body else ""), ""


class RipplingBoard(Board):
    """Employers hosting jobs on Rippling, through its public board API."""

    def __init__(self, company):
        super().__init__()
        self.api = f"https://api.rippling.com/platform/api/ats/v1/board/{company}/jobs"

    def load(self, timeout):
        rows = get(self.api, timeout).json()
        if not isinstance(rows, list):
            raise RateLimitError("Rippling inventory missing")
        jobs = {}
        for row in rows:
            place = (row.get("workLocation") or {}).get("label") or ""
            if location := india_location(place):
                known = jobs.get(row["uuid"])
                location = _places([known["location"], location] if known else [location])
                jobs[row["uuid"]] = _job(row["uuid"], row["name"], location, row["url"])
        return list(jobs.values())

    def fetch_job_description(self, application_url, timeout=20):
        job = get(f"{self.api}/{application_url.rsplit('/', 1)[-1]}", timeout).json()
        body = job.get("description") or {}
        parts = body.values() if isinstance(body, dict) else [body]
        return _required(" ".join(text(part) for part in parts)), (job.get("createdOn") or "")[:10]


class PhenomSearch(Board):
    """Phenom sites through their search service, which ignores the visitor's country."""

    # Employers name the country differently, and an unknown name matches nothing.
    INDIA = ("India", "IND", "IN")

    def __init__(self, base, ref, country, language):
        super().__init__()
        self.base = base
        self.public = f"{base}/{country}/{language}/job/"
        self.filters = {"country": list(self.INDIA)}
        self.request = {
            "lang": f"{language}_{country}", "deviceType": "desktop", "country": country,
            "pageName": "search-results", "ddoKey": "refineSearch", "jobs": True, "counts": True,
            "size": 500, "sortBy": "Most recent", "refNum": ref}

    def _search(self, offset, filters, timeout):
        data = post(self.base + "/widgets", {**self.request, "from": offset, "selected_fields": filters}, timeout)
        data = data["refineSearch"]
        if data["status"] != 200:
            raise RateLimitError("Phenom search failed")
        return data["data"]["jobs"], data["totalHits"]

    def _page(self, offset, timeout):
        rows, total = self._search(offset, self.filters, timeout)
        jobs = [_job(row["jobSeqNo"], row["title"], _places([row.get("cityStateCountry") or row.get("city")]),
                     self.public + row["jobSeqNo"], (row.get("postedDate") or "")[:10])
                for row in rows if row.get("country") in self.INDIA]
        if len(jobs) != len(rows):
            raise RateLimitError("Phenom country filter returned foreign jobs")
        return jobs, total, [row["jobSeqNo"] for row in rows]

    def load(self, timeout):
        jobs = _collect(lambda offset: self._page(offset, timeout))
        if not jobs and not self._search(0, {}, timeout)[1]:
            raise RateLimitError("Phenom inventory missing")
        return jobs

    def fetch_job_description(self, application_url, timeout=20):
        return IndiaCareers(self.base).fetch_job_description(application_url, timeout)


class Dayforce(Board):
    """Dayforce job boards, through the public search their own page uses."""

    HOST = "https://jobs.dayforcehcm.com"

    def __init__(self, company, site):
        super().__init__()
        self.company = company
        self.site = site

    def load(self, timeout):
        session = requests.Session()
        session.headers.update(HEADERS)
        token = self._send(session.get, "/api/auth/csrf", timeout).json()["csrfToken"]
        return _collect(lambda offset: self._page(session, token, offset, timeout))

    def _send(self, method, path, timeout, **kwargs):
        return _with_retries(method, self.HOST + path, timeout, "Dayforce", **kwargs)

    def _page(self, session, token, offset, timeout):
        data = self._send(session.post, f"/api/geo/{self.company}/jobposting/search", timeout, headers={
            "x-csrf-token": token}, json={
            "clientNamespace": self.company, "jobBoardCode": self.site, "cultureCode": "en-US",
            "distanceUnit": 0, "paginationStart": offset}).json()
        jobs = []
        for row in data["jobPostings"]:
            places = [place.get("formattedAddress") or "India" for place in row.get("postingLocations") or []
                      if place.get("isoCountryCode") == "IN"]
            if places:
                jobs.append(self.entry(
                    row["jobPostingId"], row["jobTitle"], _places(places),
                    f"{self.HOST}/en-US/{self.company}/{self.site}/jobs/{row['jobPostingId']}",
                    _required(text(row.get("jobDescription"))), (row.get("postingStartTimestampUTC") or "")[:10]))
        return jobs, data["maxCount"], [row["jobPostingId"] for row in data["jobPostings"]]
