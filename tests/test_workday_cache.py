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


def test_throttled_detail_does_not_renew_previous_body(monkeypatch, tmp_path):
    import json
    import time
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    path = workday_cache.cache_file("", JOB)
    import _gcc_workday_html as public
    monkeypatch.setattr(public, "published_detail", Mock(side_effect=ValueError()))
    for age in (7, 25):
        original = json.dumps([time.time() - age * 3600, "Python", ""])
        path.write_text(original)
        f = board()
        f.fetch_job_description.side_effect = RuntimeError("429")
        result = find_matching_jobs(CFG, f)
        assert bool(result[1]) == (age == 7)
        assert path.read_text() == original


def test_throttle_keeps_later_inline_and_cached_candidates(monkeypatch, tmp_path, capsys):
    import matcher
    import _gcc_workday_html as public
    monkeypatch.setenv("WORKDAY_DETAIL_CACHE", str(tmp_path))
    monkeypatch.setattr(matcher.time, "sleep", lambda _: None)
    monkeypatch.setattr(public, "published_detail", Mock(side_effect=ValueError()))
    rows = [dict(JOB, id=str(i), application_url=JOB["application_url"] + str(i)) for i in range(8)]
    rows[6]["description"] = "Python"
    workday_cache.write(workday_cache.cache_file("", rows[7]), "Python", "")
    f = board()
    f.fetch_jobs.side_effect = [rows, []]
    f.fetch_job_description.side_effect = RuntimeError("HTTP 429")
    _, matched = find_matching_jobs(CFG, f)
    assert {j["id"] for j in matched} == {"6", "7"}
    assert f.fetch_job_description.call_count == 5
    assert "deferring 1 remaining" in capsys.readouterr().out
