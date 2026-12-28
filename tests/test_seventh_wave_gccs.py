"""Seventh GCC wave: adapter identity, India scoping and hard failures."""
import importlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import _workday_directory as directory
import renesas_fetcher
import tigeranalytics_fetcher as tiger
from company_registry import get_company
from gcc_public_boards import RateLimitError

WAVE = ("point72", "eudia", "orioninnovation", "acronaviation", "riveron", "renesas", "zebra", "syneoshealth",
        "generalmills", "crowe", "kla", "agilent", "regeneron", "bms")


@pytest.mark.parametrize("slug", WAVE)
def test_wave_is_registered_with_its_own_board(slug):
    module = importlib.import_module(f"{slug}_fetcher")
    assert module.fetch_jobs.__self__ is module._board
    assert get_company(slug).supports_keyword_filter is False


@pytest.mark.parametrize("slug,token", [
    ("point72", "point72"), ("eudia", "eudia"), ("orioninnovation", "orioninnovation"),
    ("acronaviation", "acronaviation"), ("riveron", "riveron")])
def test_board_tokens(slug, token):
    assert importlib.import_module(f"{slug}_fetcher")._board.token == token


ZEBRA_FACETS = [
    {"facetParameter": "timeType", "values": [{"descriptor": "Full time", "id": "ft"}]},
    {"facetParameter": "locationMainGroup", "values": [{"facetParameter": "locations", "values": [
        {"descriptor": "Bengaluru, India", "id": "blr"}, {"descriptor": "Lincolnshire, Illinois", "id": "us"},
        {"descriptor": "Pune, India", "id": "pnq"}]}]},
]


def test_zebra_applies_every_indian_office_and_only_those(monkeypatch):
    bodies = []

    def post(url, body, timeout):
        bodies.append(json.loads(json.dumps(body)))
        if not body["appliedFacets"]:
            return {"total": 250, "jobPostings": [], "facets": ZEBRA_FACETS}
        return {"total": 1, "jobPostings": [
            {"externalPath": "/job/Bengaluru/Engineer_JR1", "title": "Engineer", "locationsText": "Bengaluru, India"}]}
    monkeypatch.setattr(directory, "post", post)
    job, = directory.IndiaOffices("zebra.wd501", "zebra", "zebra_careers").load(5)
    assert bodies[1]["appliedFacets"] == {"locations": ["blr", "pnq"]}
    assert (job["id"], job["location"]) == ("JR1", "Bengaluru, India")


def test_zebra_without_office_facets_fails_instead_of_reporting_zero(monkeypatch):
    monkeypatch.setattr(directory, "post", lambda *a: {"total": 250, "jobPostings": [], "facets": []})
    with pytest.raises(RateLimitError, match="facets missing"):
        directory.IndiaOffices("zebra.wd501", "zebra", "zebra_careers").load(5)


def test_renesas_rejects_foreign_rows(monkeypatch):
    row = {"id": "1", "name": "Engineer", "location": {"country": "jp", "city": "Tokyo"}}
    monkeypatch.setattr(renesas_fetcher, "get", Mock(return_value=Mock(
        json=lambda: {"totalFound": 1, "content": [row]})))
    with pytest.raises(RateLimitError):
        renesas_fetcher.RenesasBoard().load(5)


def _tiger_page(*links):
    return "".join(f'<div class="all-jobs-list-wrap"><div class="jobs-title">Engineer</div>'
                   f'<div class="jobs-apply"><a href="{link}">Apply</a></div></div>' for link in links).encode()


def _load_tiger(monkeypatch, *links):
    monkeypatch.setattr(tiger, "_india_cache", [])
    monkeypatch.setattr(tiger.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=_tiger_page(*links)))
    return tiger.fetch_jobs("", "India")


TIGER = "https://careers.tigeranalytics.com/#!/job-view/"


def test_tiger_skips_probe_rows_and_keeps_real_jobs(monkeypatch):
    real = TIGER + "ml-engineer-hyderabad-2026081216034989"
    jobs = _load_tiger(monkeypatch, TIGER, TIGER, TIGER + "http://probe.example/prod-l", real)
    assert [job["application_url"] for job in jobs] == [real]


def test_tiger_still_rejects_repeats_and_all_invalid_feeds(monkeypatch):
    real = TIGER + "ml-engineer-hyderabad-2026081216034989"
    with pytest.raises(tiger.RateLimitError, match="Repeated"):
        _load_tiger(monkeypatch, real, real)
    with pytest.raises(tiger.RateLimitError, match="no valid"):
        _load_tiger(monkeypatch, TIGER)


def _datarobot_page(rows):
    payload = 'x:["$",{"data":{"jobs":' + json.dumps(rows) + '}}]'
    half = len(payload) // 2
    return "".join(f"<script>self.__next_f.push([1,{json.dumps(part)}])</script>"
                   for part in (payload[:half], payload[half:]))


def test_datarobot_reads_embedded_jobs_split_across_chunks(monkeypatch):
    import datarobot_fetcher
    rows = [{"id": str(n), "url": f"/careers/open-positions/job/{n}", "title": 'AI "Engineer"', "locationText": place}
            for n, place in ((1, "Remote Japan | Tokyo, Japan"), (2, "Boston | Bengaluru, India"))]
    monkeypatch.setattr(datarobot_fetcher, "get", Mock(return_value=Mock(text=_datarobot_page(rows))))
    job, = datarobot_fetcher.DataRobotBoard().load(5)
    assert (job["id"], job["location"]) == ("2", "Bengaluru, India")
    monkeypatch.setattr(datarobot_fetcher, "get", Mock(return_value=Mock(text="<html></html>")))
    with pytest.raises(RateLimitError, match="missing"):
        datarobot_fetcher.DataRobotBoard().load(5)


def test_india_offices_prefers_a_country_facet():
    facets = [*ZEBRA_FACETS, {"facetParameter": "Country", "values": [{"descriptor": "India", "id": "in"}]}]
    assert directory.IndiaOffices("x", "x", "x").india_filter(facets) == {"Country": ["in"]}


def test_india_offices_reads_top_level_offices_and_skips_indiana():
    facets = [{"facetParameter": "locations", "values": [
        {"descriptor": "Hyderabad", "id": "hyd"}, {"descriptor": "Remote - Indiana", "id": "us"},
        {"descriptor": "Indianapolis IN USA", "id": "ind"}]}]
    assert directory.IndiaOffices("x", "x", "x").india_filter(facets) == {"locations": ["hyd"]}
