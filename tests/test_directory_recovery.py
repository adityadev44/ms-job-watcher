from unittest.mock import Mock
import pytest
import fetcher
import _workday_directory as wd


def row(key, place="Bangalore, India"):
    return dict(title="Engineer", externalPath="/job/City/Engineer_"+key, locationsText=place)


def test_global_directory_filters_and_defers_details(monkeypatch):
    board = wd.Directory("dover.wd103", "dover", "Dover")
    monkeypatch.setattr(wd, "post", Mock(return_value=dict(
        total=2, jobPostings=[row("R1"), row("R2", "Indianapolis, Indiana")])) )
    info = Mock(return_value=dict(jobDescription="<p>Software</p>"))
    monkeypatch.setattr(board, "_info", info)
    job, = board.load(1)
    info.assert_not_called()
    assert job["id"] == "R1"
    assert board.fetch_job_description(job["application_url"], 1)[0] == "Software"


def test_directory_rejects_overlap(monkeypatch):
    board = wd.Directory("dover.wd103", "dover", "Dover")
    monkeypatch.setattr(wd, "post", Mock(return_value=dict(
        total=2, jobPostings=[row("R1"), row("R1")])))
    with pytest.raises(wd.RateLimitError):
        board.load(1)


@pytest.mark.parametrize("last,ok", [("1", False), ("2", True)])
def test_ms_location_inventory_requires_unique_ids(monkeypatch, last, ok):
    def response(key):
        r = Mock(status_code=200)
        r.json.return_value = {"data": {"count": 2, "positions": [
            dict(displayJobId=key, name="Engineer", locations=["Delhi, India"],
                 positionUrl="/careers/job/"+key)]}}
        return r
    monkeypatch.setattr(fetcher.requests, "get", Mock(side_effect=[response("1"),response(last)]))
    monkeypatch.setattr(fetcher.time, "sleep", lambda *_: None)
    assert bool(fetcher.microsoft_india_inventory(10, 0)) == ok
