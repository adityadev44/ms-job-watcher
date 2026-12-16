from types import SimpleNamespace
from unittest.mock import Mock
import workday_cache
from matcher import find_matching_jobs
from workday_inventory import WorkdayPage

JOB = dict(id="1", application_url="https://a.wd1.myworkdayjobs.com/x/job/test",
           title="Engineer", location="Delhi, India", posting_date="2026-12-15")
CFG = {"search": {"keywords": ["abc"], "exclude_locations": ["Pune"], "inter_page_delay": 0},
       "matching": {"title_family": ["Engineer"], "skills": ["python"]}}


def board():
    return SimpleNamespace(fetch_jobs=Mock(side_effect=[[JOB.copy()], []]),
                           fetch_job_description=Mock(return_value=("Python", "")),
                           RateLimitError=RuntimeError)


def test_fresh_listings_reuse_public_details_only(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    first = board()
    expected = find_matching_jobs(CFG, first)
    second = board()
    assert find_matching_jobs(CFG, second) == expected
    assert second.fetch_jobs.call_count == 2
    second.fetch_job_description.assert_not_called()
    assert not workday_cache.read(workday_cache.cache_file("", dict(JOB, title="different")))
    assert not workday_cache.read(workday_cache.cache_file("other", JOB))
    monkeypatch.setattr(workday_cache, "TTL", 0)
    third = board()
    find_matching_jobs(CFG, third)
    third.fetch_job_description.assert_called_once()


def test_raw_offset_even_if_no_india_jobs_on_page_one():
    f = board()
    f.fetch_jobs.side_effect = [WorkdayPage([], dict(jobPostings=[{}, {}], total=3)),
                                WorkdayPage([JOB.copy()], dict(jobPostings=[{}], total=0))]
    assert find_matching_jobs(CFG, f)[0] == 1
    assert [c.kwargs["start"] for c in f.fetch_jobs.call_args_list] == [0, 2]


def test_enriched_identity_and_exclusions():
    for field in (dict(id="known"), dict(location="Pune, India")):
        f = board()
        f.enrich_candidate = Mock(return_value=dict(JOB, **field))
        assert find_matching_jobs(CFG, f, known_ids={"known"}) == (1, [])
        f.fetch_job_description.assert_not_called()
