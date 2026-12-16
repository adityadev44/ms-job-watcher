"""Abercrombie & Fitch India GCC board linked from its corporate careers site."""
from _talent500_full import RateLimitError, fetch_company_description, fetch_company_jobs

_COMPANY = "abercrombie-gcc-india"


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return fetch_company_jobs(_COMPANY, num=num, start=start, timeout=timeout)


def fetch_job_description(application_url, timeout=20):
    return fetch_company_description(_COMPANY, application_url, timeout)
