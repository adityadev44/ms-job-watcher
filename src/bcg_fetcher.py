"""Boston Consulting Group India postings on the official Phenom board."""
from _phenom_india import IndiaCareers, RateLimitError

_board = IndiaCareers("https://careers.bcg.com/global/en/search-results", {"keywords": "India", "sortBy": "Most recent"})
_board.job_base = "https://careers.bcg.com/global/en/job"
fetch_jobs = _board.fetch_jobs


def fetch_job_description(application_url, timeout=20):
    """Read the role record even when the employer omits JobPosting markup."""
    import json
    import re
    from deferred_source_http import get
    from gcc_public_boards import text

    page = get(application_url, timeout).text
    marker = re.search(r"phApp\.ddo\s*=\s*", page)
    if marker:
        payload = json.JSONDecoder().raw_decode(page[marker.end():])[0]
        job = ((payload.get("jobDetail") or {}).get("data") or {}).get("job") or {}
        if job.get("jobSeqNo") == application_url.rsplit("/", 1)[-1]:
            description = text(job.get("description"))
            if description:
                return description, (job.get("postedDate") or "")[:10]
    return _board.fetch_job_description(application_url, timeout)
