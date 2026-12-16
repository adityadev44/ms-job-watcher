"""Amgen and Sanofi now publish their India inventory on official Radancy sites."""
from types import SimpleNamespace

import pytest

import _amgen_sanofi as radancy


def results(page, identifier, location):
    return SimpleNamespace(text=f"""
        <section id="search-results" data-current-page="{page}" data-facet-term="1269750"
                 data-total-job-results="2" data-records-per-page="1">
            <a href="/en/job/city/title/87/{identifier}" data-job-id="{identifier}">
                <h3>Python Developer</h3><span class="job-location">{location}</span>
            </a>
        </section>
    """)


def test_cross_page_slice_and_multiple_locations(monkeypatch):
    board = radancy.IndiaJobs("amgen", "careers.amgen.com", 87)
    url = "https://careers.amgen.com/en/job/city/title/87/12"
    pages = {
        board.url: results(1, "11", "India - Hyderabad"),
        board.url + "/2": results(2, "12", "Multiple locations"),
        url: SimpleNamespace(text="""
            <section data-selector-name="jobdetails" data-job-id="12"></section>
            <script type="application/ld+json">
            {"@type":"JobPosting","datePosted":"2026-12-12","description":"<p>C# development</p>",
             "jobLocation":[{"address":{"addressCountry":"India","addressLocality":"Bengaluru"}},
                            {"address":{"addressCountry":"Malaysia","addressLocality":"Kuala Lumpur"}}]}
            </script>
        """),
    }
    monkeypatch.setattr(radancy, "get", lambda url, timeout: pages[url])
    jobs = board.fetch_jobs("", "India", num=20)
    assert [job["id"] for job in jobs] == ["amgen-11", "amgen-12"]
    assert jobs[1]["location"] == "Bengaluru, India"
    assert board.fetch_jobs("", "India", start=1) == jobs[1:]
    assert board.fetch_jobs("", "India", start=2) == []
    assert board.fetch_job_description(url) == ("C# development", "2026-12-12")


def test_repeated_page_or_non_india_inventory_fails_loudly(monkeypatch):
    board = radancy.IndiaJobs("sanofi", "jobs.sanofi.com", 2649)
    monkeypatch.setattr(radancy, "get", lambda *args: results(1, "10", "Hyderabad, India"))
    with pytest.raises(radancy.RateLimitError, match="incorrect India"):
        board.fetch_jobs("", "India")
    monkeypatch.setattr(radancy, "get", lambda *args: results(1, "10", "Indianapolis"))
    with pytest.raises(radancy.RateLimitError, match="incomplete"):
        board.fetch_jobs("", "India", timeout=5)


def test_detail_requires_matching_listing_id(monkeypatch):
    board = radancy.IndiaJobs("sanofi", "jobs.sanofi.com", 2649)
    monkeypatch.setattr(radancy, "get", lambda *args: results(1, "10", "Hyderabad, India"))
    with pytest.raises(radancy.RateLimitError, match="mismatched"):
        board.fetch_job_description("https://jobs.sanofi.com/en/job/city/title/2649/11")
