from unittest.mock import Mock

import pytest

import _bank_radancy as bank
import hartford_fetcher as hartford


@pytest.mark.parametrize("key", ["261015029", "JR-0000136488"])
def test_bank_enrichment_preserves_workday_id_and_resolves_locations(key):
    board = bank.BankIndia("citi", "jobs.citi.com", 287)
    data = dict(identifier={"value": key}, description="<p>Engineering</p>",
                jobLocation=[{"address": {"addressCountry": "IN", "addressLocality": "Chennai"}},
                             {"address": {"addressCountry": "US", "addressLocality": "Dallas"}}])
    board._detail = Mock(return_value=data)
    job = board.enrich_candidate(dict(id="other", application_url="url"))
    assert job["id"] == key
    assert job["location"] == "Chennai, India"
    assert job["description"] == "Engineering"
    data["jobLocation"] = data["jobLocation"][1:]
    with pytest.raises(bank.RateLimitError):
        board.enrich_candidate(job)


def test_bank_rejects_foreign_inventory(monkeypatch):
    board = bank.BankIndia("citi", "jobs.citi.com", 287)
    monkeypatch.setattr(bank, "get", Mock(return_value=Mock(content=b'<div id="search-results"></div>')))
    with pytest.raises(bank.RateLimitError):
        board.fetch_jobs("", "India")


def test_hartford_recovers_overlap_by_category(monkeypatch):
    def response(key):
        return Mock(content=f"""<h2>Found <strong>2</strong></h2>
            <a href="/job/{key}/"><h3>Engineer</h3><dl>
            <dt>Location:</dt><dd>Hyderabad, IN</dd>
            <dt>Job Ref:</dt><dd>{key}-333</dd></dl></a>""".encode())
    get = Mock(side_effect=[response("R1"), response("R2")])
    monkeypatch.setattr(hartford, "get", get)
    jobs, count = hartford._inventory.__wrapped__(20)
    assert count == 2
    assert [j["id"] for j in jobs] == ["R1", "R2"]
    assert "information-technology" in get.call_args.args[0]


def test_hartford_marks_partial_after_last_available_page(monkeypatch):
    monkeypatch.setattr(hartford, "_inventory", lambda timeout: ([{"id": "R1"}], 2))
    assert hartford.fetch_jobs("", "India") == [{"id": "R1"}]
    with pytest.raises(hartford.RateLimitError):
        hartford.fetch_jobs("", "India", start=1)


def test_citi_accepts_literal_tabs_only_on_matching_job(monkeypatch):
    import _amgen_sanofi
    from _bank_radancy import BankIndia
    from types import SimpleNamespace

    html = '''<section data-selector-name="jobdetails" data-job-id="123"></section>
    <script type="application/ld+json">{"@type":"JobPosting","identifier":{"value":"456"},
    "description":"Build\tapplications","jobLocation":{"address":{"addressCountry":"IN",
    "addressLocality":"Chennai"}}}</script>'''
    monkeypatch.setattr(_amgen_sanofi, "get", lambda *_: SimpleNamespace(text=html))
    bank = BankIndia("citi", "jobs.citi.com", 287)
    result = bank.enrich_candidate({"application_url": "https://jobs.citi.com/job/123"})
    assert result["id"] == "456" and "Chennai" in result["location"]
    assert "applications" in result["description"]
