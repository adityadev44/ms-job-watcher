"""Officeworks India GCC jobs via Talent500."""
from _talent500_full import RateLimitError, fetch_company_description, fetch_company_jobs


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return fetch_company_jobs("officeworks", num=num, start=start, timeout=timeout)


def fetch_job_description(application_url, timeout=20):
    return fetch_company_description("officeworks", application_url, timeout)
