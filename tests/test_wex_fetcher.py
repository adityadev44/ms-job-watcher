import pytest

import franklintempleton_fetcher
import wex_fetcher


@pytest.mark.parametrize("module, ref, host", [
    (wex_fetcher, "R123", "careers.wexinc.com"),
    (franklintempleton_fetcher, "870443", "careers.franklintempleton.com"),
])
def test_official_phenom_boards_preserve_requisition_and_country(module, ref, host, monkeypatch):
    rows = [{"jobSeqNo": "S1", "jobId": ref, "title": "Engineer", "country": "India"},
            {"jobSeqNo": "S2", "country": "United States", "location": "Indianapolis"}]
    board = type(module._board)(module._board.url, module._board.params)
    board.job_base = module._board.job_base
    monkeypatch.setattr(board, "page", lambda offset, timeout: (rows, 2))
    assert board.url == f"https://{host}/us/en/search-results"
    assert board.params["keywords"] == "India"
    job, = board.fetch_jobs("software", "India")
    assert job["id"] == ref and job["location"] == "India"
    assert job["application_url"] == f"https://{host}/us/en/job/S1"
    assert not board.fetch_jobs("", "India", start=1)
