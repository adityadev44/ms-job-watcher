import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

"""Regression coverage for the Candidate V2 listing and separate job detail."""
from unittest.mock import Mock
import pytest
from _darwinbox_public import CandidateBoard, RateLimitError


@pytest.fixture(params=["airtel", "vhr", "hcahr", "latentview", "porter", "sonataone", "perfios", "dbx", "upgrad", "rapido", "unacademy", "toyotaconnected", "ashokleyland"])
def board(request):
    return CandidateBoard(request.param, "a61cb038c35a54" if request.param == "ashokleyland" else "main")


def role(key, **fields):
    return dict({"id": key, "title": "Software Engineer", "country": "India"}, **fields)


def test_pages_and_detail(board):
    board.request = Mock(side_effect=[
        {"job_counts": 2, "data": [role("a", tool_tip_locations=["Hyderabad, India"], posted_on=1791417600)]},
        {"job_counts": 2, "data": [role("b")]},
        {"message": {"job": [{"id": "a", "jd": "&lt;p&gt;C# and ASP.NET&lt;/p&gt;"}]}},
    ])
    first, = board.fetch_jobs("python", "India", num=1)
    assert first["location"] == "Hyderabad, India"
    assert first["application_url"] == board.base + "jobDetails/a?from=all"
    assert first["posting_date"] == "2026-10-08"
    assert board.fetch_jobs("dotnet", "India", start=1)[0]["id"] == "b"
    for _ in range(2):
        assert board.fetch_job_description(first["application_url"])[0] == "C# and ASP.NET"
    assert board.request.call_count == 3
    assert board.request.call_args_list[1].args[2]["page"] == 2


def test_foreign_or_missing_country(board):
    board.request = Mock(return_value={"job_counts": 2, "data": [role("a", country="US"), role("b", country="")]})
    assert board.fetch_jobs("", "India") == []


@pytest.mark.parametrize("second", [[], [role("a")]])
def test_incomplete_or_repeated_inventory_stays_failed(board, second):
    board.request = Mock(side_effect=[{"job_counts": 2, "data": [role("a")]}, {"job_counts": 2, "data": second}])
    for _ in range(2):
        with pytest.raises(RateLimitError):
            board.fetch_jobs("", "India")
    assert board.request.call_count == 2


@pytest.mark.parametrize("detail", [[], [{"id": "b", "jd": "wrong job"}], [{"id": "a", "jd": ""}], [{"id": "a", "jd": "Please enter job description"}]])
def test_unavailable_detail(board, detail):
    board.request = Mock(return_value={"message": {"job": detail}})
    with pytest.raises(RateLimitError):
        board.fetch_job_description(board.base + "jobDetails/a?from=all")


def test_no_automatic_preview_required(monkeypatch):
    import _darwinbox_public as public
    driver = Mock()
    monkeypatch.setattr(public, "sync_playwright", lambda: driver)
    board = CandidateBoard("porter")
    page = driver.start.return_value.firefox.launch.return_value.new_page.return_value
    page.goto.return_value.ok = True
    page.url = board.base + "allJobs"
    page.evaluate.return_value = {"status": "success", "job_counts": 1, "data": [role("a")]}
    assert board.load(10)[0]["id"] == "a"
    page.expect_response.assert_not_called()
    path, payload, _, company = page.evaluate.call_args.args[1]
    assert (path, payload["page"], payload["limit"], company) == ("alljobs", 1, 50, "main")
    board.close()


@pytest.mark.parametrize("status,correct_site", [(403, True), (429, True), (200, False)])
def test_do_not_request_inventory_on_denial_or_redirect(monkeypatch, status, correct_site):
    import _darwinbox_public as public
    driver = Mock()
    monkeypatch.setattr(public, "sync_playwright", lambda: driver)
    board = CandidateBoard("porter")
    page = driver.start.return_value.firefox.launch.return_value.new_page.return_value
    page.goto.return_value.status = status
    page.goto.return_value.ok = status == 200
    page.url = board.base + "allJobs" if correct_site else "https://example.org/"
    with pytest.raises(RateLimitError):
        board.load(10)
    page.evaluate.assert_not_called()
    board.close()


def test_network_retry_stays_on_same_board(monkeypatch):
    import _darwinbox_public as public
    monkeypatch.setattr(public.time, "sleep", lambda _: None)
    board = CandidateBoard("porter")
    board.page = Mock(url=board.base + "allJobs")
    board.page.evaluate.side_effect = [
        public.Error("NetworkError when attempting to fetch resource."),
        {"status": "success"},
    ]
    assert board.request("alljobs", 10, {"page": 1})["status"] == "success"
    assert board.page.evaluate.call_count == 2
    board.page.evaluate.reset_mock()
    board.page.evaluate.side_effect = public.Error("Darwinbox HTTP 403")
    with pytest.raises(RateLimitError):
        board.request("alljobs", 10)
    board.page.evaluate.assert_called_once()


def test_preview_only_for_complete_matching_tenant():
    board = CandidateBoard("sonataone")
    board.page = Mock()
    response = Mock(url="https://sonataone.darwinbox.in/ms/candidateapi/job/alljobs?companyId=main")
    response.request.method = "POST"
    body = dict(companyId="main", page=1, limit=10, sort_option="new")
    response.request.post_data_json = dict(body, companyId="other")
    board._capture_preview(response)
    assert board.preview is None
    response.request.post_data_json = body
    response.json.return_value = {"status": "success", "job_counts": 1, "data": [role("x")]}
    board._capture_preview(response)
    assert board.load(10)[0]["id"] == "x"
    board.page.evaluate.assert_not_called()
    response.json.return_value["job_counts"] = 50
    board.page.evaluate.return_value = {"status":"success", "job_counts":0, "data":[]}
    assert board.load(10) == []
    board.page.evaluate.assert_called_once()


def test_native_resume_after_network_interruption(board):
    network = RateLimitError("NetworkError when attempting to fetch resource.")
    board.preview = Mock()
    board.preview.json.return_value = {"status": "success", "job_counts": 11,
                                       "data": [role(str(i)) for i in range(10)]}
    board.request = Mock(side_effect=[network, {"job_counts": 11, "data": [role("10")]}])
    assert len(board.fetch_jobs("", "India")) == 11
    query = board.request.call_args.args[2]
    assert query["limit"] == 10 and query["page"] == 2


def test_interruption_retains_jobs_and_reports_gap(board):
    network = RateLimitError("NetworkError when attempting to fetch resource.")
    board.request = Mock(side_effect=[{"job_counts": 2, "data": [role("a")]}, network])
    assert board.fetch_jobs("", "India")[0]["id"] == "a"
    with pytest.raises(RateLimitError, match="interrupted"):
        board.fetch_jobs("", "India", start=1)


@pytest.mark.parametrize("status", [400, 403, 404, 429])
def test_native_query_after_large_page_rejected(status):
    board = CandidateBoard("porter")
    board.preview = Mock()
    board.preview.json.return_value = {"status": "success", "job_counts": 11,
                                        "data": [role(str(i)) for i in range(10)]}
    board.request = Mock(side_effect=[RateLimitError(f"Darwinbox HTTP {status}"),
                                      {"job_counts": 11, "data": [role("10")]}])
    if status in (400, 404):
        assert len(board.fetch_jobs("", "India")) == 11
        assert board.request.call_args.args[2]["limit"] == 10
    else:
        with pytest.raises(RateLimitError):
            board.fetch_jobs("", "India")
        board.request.assert_called_once()


def test_native_404_without_preview(board):
    failed = RateLimitError("Darwinbox HTTP 404")
    board.request = Mock(side_effect=[failed, {"status": "success", "job_counts": 1,
                                               "data": [role("abc")]}])
    assert board.load(10)[0]["id"] == "abc"
    assert board.request.call_args.args[2]["limit"] == 10
    board.request = Mock(side_effect=[failed, {"status": "success", "job_counts": 0, "data": []}])
    with pytest.raises(RateLimitError, match="404"):
        board.load(10)


@pytest.mark.parametrize("reason", ["NetworkError when attempting to fetch resource", "Darwinbox HTTP 400"])
def test_lost_preview_only_retries_active_public_board(board, reason):
    board.page = Mock(url="https://example.org/error")
    failed = RateLimitError(reason)
    board.request = Mock(side_effect=[failed])
    with pytest.raises(RateLimitError):
        board.load(10)
    board.request.assert_called_once()
    board.page.url = board.base + "allJobs"
    board.request = Mock(side_effect=[failed, {"status": "success", "job_counts": 1,
                                              "data": [role("abc")]}])
    assert board.load(10)[0]["id"] == "abc"
    assert board.request.call_args.args[2]["limit"] == 10


def test_late_native_preview_avoids_competing_search(monkeypatch):
    import _darwinbox_public as public
    driver = Mock()
    monkeypatch.setattr(public, "sync_playwright", lambda: driver)
    board = CandidateBoard("dbx")
    page = driver.start.return_value.firefox.launch.return_value.new_page.return_value
    page.url = board.base + "allJobs"
    preview = Mock(url="https://dbx.darwinbox.in/ms/candidateapi/job/alljobs?companyId=main")
    preview.request.method = "POST"
    preview.request.post_data_json = dict(companyId="main", page=1, limit=10, sort_option="new")
    preview.json.return_value = {"status": "success", "job_counts": 1, "data": [role("a")]}
    page.wait_for_timeout.side_effect = lambda _: board._capture_preview(preview)
    assert board.load(10)[0]["id"] == "a"
    page.wait_for_timeout.assert_called_once_with(250)
    page.evaluate.assert_not_called()
    board.close()


def test_redirect_during_preview_wait_blocks_request(monkeypatch):
    import _darwinbox_public as public
    driver = Mock()
    monkeypatch.setattr(public, "sync_playwright", lambda: driver)
    board = CandidateBoard("dbx")
    page = driver.start.return_value.firefox.launch.return_value.new_page.return_value
    page.url = board.base + "allJobs"
    page.wait_for_timeout.side_effect = lambda _: setattr(page, "url", "https://example.org/")
    with pytest.raises(RateLimitError, match="left the public board"):
        board.load(10)
    page.evaluate.assert_not_called()
    board.close()
