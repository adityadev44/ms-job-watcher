"""Marriott Tech Accelerator India GCC jobs via Talent500."""
from _talent500_full import RateLimitError, fetch_company_description, fetch_company_jobs


def fetch_jobs(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
    return fetch_company_jobs("marriott-tech-accelerator", num=num, start=start, timeout=timeout)


def fetch_job_description(application_url, timeout=20):
    return fetch_company_description("marriott-tech-accelerator", application_url, timeout)
