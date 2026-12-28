"""Zwayam, Zoho, RippleHire, Phenom, tile-search and own-page GCC boards."""
import html
import importlib
import json
from types import SimpleNamespace

import pytest

import _ripplehire
import _zoho_careers
import _zwayam_board
import marelli_fetcher
import presidio_fetcher
import simaai_fetcher
import testingxperts_fetcher as tx
from company_registry import get_company
from gcc_public_boards import RateLimitError, target_offices

BOARDS = ("kpipartners", "rsystems", "marelli", "brevanhoward", "testingxperts",
          "altimetrik", "tazapay", "simaai", "aeries", "mindzvue", "presidio")


def page(body):
    return lambda *a, **k: SimpleNamespace(text=body)


@pytest.mark.parametrize("slug", BOARDS)
def test_registered_with_its_own_board(slug):
    module = importlib.import_module(f"{slug}_fetcher")
    assert module.fetch_jobs.__self__ is module._board
    # RippleHire returns nothing for a blank search, so it must receive keywords.
    assert get_company(slug).supports_keyword_filter is (slug == "altimetrik")


@pytest.mark.parametrize("raw,kept", [
    ("Hyderabad, Telangana, India;Pune, Maharashtra, India", "Hyderabad, Telangana, India"),
    ("Chandigarh/Noida/Hyderabad", "Noida; Hyderabad"), ("Pune", "Pune"),
    ("Coimbatore; Bengaluru", "Bengaluru"), ("Coimbatore", "Coimbatore, Tamil Nadu"),
    ("Pune | Nagpur", "Pune; Nagpur"), ("", "")])
def test_target_offices(raw, kept):
    assert target_offices(raw) == kept


def zwayam_rows(*ids):
    return [{"_source": {"id": i, "jobTitle": "Engineer", "city": "Pune, India", "jobUrl": f"engineer-{i}",
                         "location": "Bengaluru, Karnataka, India"}} for i in ids]


def test_zwayam_pages_to_the_total_and_uses_current_location(monkeypatch):
    pages = {0: zwayam_rows(1, 2), 2: zwayam_rows(3)}
    monkeypatch.setattr(_zwayam_board, "_post", lambda path, timeout, data: {
        "data": {"data": pages[json.loads(data["filterCri"])["paginationStartNo"]], "totalCount": 3}})
    jobs = _zwayam_board.ZwayamBoard("1", "https://x.example/x").load(5)
    assert [j["id"] for j in jobs] == ["1", "2", "3"]
    assert jobs[0]["location"].startswith("Bengaluru")
    assert jobs[0]["application_url"] == "https://x.example/x/jobview/engineer-1"


@pytest.mark.parametrize("second", [[], zwayam_rows(1, 2)])
def test_zwayam_short_inventory_fails(monkeypatch, second):
    monkeypatch.setattr(_zwayam_board, "_post", lambda path, timeout, data: {"data": {
        "data": second if json.loads(data["filterCri"])["paginationStartNo"] else zwayam_rows(1, 2),
        "totalCount": 4}})
    with pytest.raises(RateLimitError):
        _zwayam_board.ZwayamBoard("1", "https://x.example/x").load(5)


def zoho_page(rows):
    fields = [[{"api_name": "Job_Description"}], rows]
    return "".join(f'<input type="hidden" value="{html.escape(json.dumps(f))}">' for f in fields)


def test_zoho_reads_published_india_rows(monkeypatch):
    row = {"id": "7", "Posting_Title": "Backend Engineer", "City": "Pune, Bangalore and Hyderabad",
           "Country": "India", "Publish": True, "Job_Description": "<p>Python</p>", "Date_Opened": "2026-12-01"}
    rows = [row, {**row, "id": "8", "Country": "Singapore"}, {**row, "id": "9", "Publish": False}]
    monkeypatch.setattr(_zoho_careers, "get", page(zoho_page(rows)))
    board = _zoho_careers.ZohoCareers("https://x.example")
    job, = board.fetch_jobs("", "")
    assert job["location"] == "Bangalore; Hyderabad, India"
    assert board.fetch_job_description(job["application_url"]) == ("Python", "2026-12-01")


def test_zoho_without_inventory_fails(monkeypatch):
    monkeypatch.setattr(_zoho_careers, "get", page(zoho_page([])))
    with pytest.raises(RateLimitError, match="inventory missing"):
        _zoho_careers.ZohoCareers("https://x.example").fetch_jobs("", "")


def ripple(monkeypatch, **data):
    board = _ripplehire.RippleHire("x", "t")
    monkeypatch.setattr(board, "_json", lambda *a, **k: {"errorStatus": "success", **data})
    return board


def test_ripplehire_keeps_foreign_rows_so_offsets_stay_aligned(monkeypatch):
    rows = [{"jobSeq": "1", "jobTitle": "A", "jobLocation": "India", "locations": "Pune, Bangalore"},
            {"jobSeq": "2", "jobTitle": "B", "jobLocation": "USA", "locations": "New York City"}]
    jobs = ripple(monkeypatch, jobVoList=rows, totalJobCount=2).fetch_jobs("engineer", "India")
    assert [j["location"] for j in jobs] == ["Bangalore, India", "New York City"]


def test_ripplehire_early_end_and_blank_keyword_fail(monkeypatch):
    board = ripple(monkeypatch, jobVoList=[], totalJobCount=30)
    with pytest.raises(RateLimitError, match="before their total"):
        board.fetch_jobs("engineer", "India", start=20)
    with pytest.raises(RateLimitError, match="needs a keyword"):
        board.fetch_jobs("", "India")


def marelli_page(total, *rows):
    return f'jobRecordsFound: parseInt("{total}")' + "".join(
        f'<li class="job-tile" data-url="/job/x/{i}/"><a class="jobTitle-link">Architect</a>'
        f'<div id="job-{i}-desktop-section-location-value">{place}</div></li>' for i, place in rows)


def test_marelli_reads_india_tiles(monkeypatch):
    monkeypatch.setattr(marelli_fetcher, "get", page(marelli_page(
        2, (1, "BENGALURU, KA, IN, 560045"), (2, "Milano, MI, IT, 20100"))))
    job, = marelli_fetcher.MarelliBoard().load(5)
    assert (job["id"], job["location"]) == ("1", "BENGALURU, KA, India, 560045")


@pytest.mark.parametrize("body", ["<html></html>", marelli_page(5, (1, "BENGALURU, KA, IN, 560045"))])
def test_marelli_partial_or_changed_page_fails(monkeypatch, body):
    monkeypatch.setattr(marelli_fetcher, "get", page(body))
    with pytest.raises(RateLimitError):
        marelli_fetcher.MarelliBoard().load(5)


@pytest.mark.parametrize("module,board", [(tx, tx.TestingXpertsBoard), (simaai_fetcher, simaai_fetcher.SimaBoard)])
def test_page_without_openings_fails(monkeypatch, module, board):
    monkeypatch.setattr(module, "get", page("<html></html>"))
    with pytest.raises(RateLimitError):
        board().load(5)


def test_testingxperts_keeps_only_india(monkeypatch):
    card = ('<div class="job-box"><div class="role-box"><h4>QA</h4></div><div><h4>Location</h4><p>{}</p></div>'
            '<a href="https://www.testingxperts.com/job-openings/{}/"></a></div>')
    monkeypatch.setattr(tx, "get", page(card.format("Chandigarh/ Noida", "qa") + card.format("USA", "us")))
    job, = tx.TestingXpertsBoard().load(5)
    assert (job["id"], job["location"]) == ("qa", "Noida, India")


def presidio_row(i, *countries):
    return {"Id": i, "Title": "Architect", "PostedDate": "2026-12-01T00:00:00Z", "Locations": [
        {"Address": {"City": city, "Country": {"Code": code}}} for city, code in countries]}


def test_presidio_keeps_target_india_offices(monkeypatch):
    rows = [presidio_row("a", ("Chennai", "IND"), ("Hyderabad", "IND")), presidio_row("b", ("Dallas", "USA"))]
    monkeypatch.setattr(presidio_fetcher, "post", lambda *a: {"opportunities": rows, "totalCount": 2})
    job, = presidio_fetcher.PresidioBoard().load(5)
    assert (job["id"], job["location"]) == ("a", "Hyderabad, India")


def test_presidio_repeated_page_fails(monkeypatch):
    rows = [presidio_row("a", ("Hyderabad", "IND"))]
    monkeypatch.setattr(presidio_fetcher, "post", lambda *a: {"opportunities": rows, "totalCount": 2})
    with pytest.raises(RateLimitError, match="unique postings"):
        presidio_fetcher.PresidioBoard().load(5)
