"""Tests for the ninth GCC wave readers and the shared paging and blocking fixes."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import dspmutual_fetcher as dsp
import fourflow_fetcher as fourflow
import gcc_public_boards as boards
import thyssenkrupp_fetcher as tk

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def page(body):
    return SimpleNamespace(text=body, content=body.encode(), json=lambda: json.loads(body))


def sitemap(*urls):
    return page(f"<urlset {NS}>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")


def tk_board(monkeypatch, india, urls):
    facets = ('\\"data.locations.country\\":{\\"Germany\\":9' + (f',\\"India\\":{india}' if india else "") + "},"
              '\\"data.locations.cityState\\":{\\"Kiel, Schleswig-Holstein\\":9,\\"Thane West, Maharashtra\\":1,'
              '\\"Mumbai, Maharashtra\\":1}')
    monkeypatch.setattr(tk, "get", lambda url, *a, **k: sitemap(*urls) if "sitemap" in url else page(facets))
    return tk.ThyssenkruppBoard().load(5)


TK = "https://jobs.thyssenkrupp.com/en/job/"


def test_thyssenkrupp_reads_exactly_the_advertised_india_jobs(monkeypatch):
    jobs = tk_board(monkeypatch, 2, [
        TK + "Data-Scientist-Mumbai-Location-Thane-West/1", TK + "Cloud-Engineer-Mumbai/2", TK + "Welder-Kiel/3"])
    assert [(j["title"], j["location"]) for j in jobs] == [
        ("Data Scientist Mumbai Location", "Thane West, Maharashtra, India"),
        ("Cloud Engineer", "Mumbai, Maharashtra, India")]


def test_thyssenkrupp_rejects_a_short_sitemap_and_accepts_no_india_jobs(monkeypatch):
    with pytest.raises(tk.RateLimitError, match="1 of 2"):
        tk_board(monkeypatch, 2, [TK + "Cloud-Engineer-Mumbai/2"])
    assert tk_board(monkeypatch, 0, []) == []


def test_thyssenkrupp_missing_totals_are_not_zero_jobs(monkeypatch):
    monkeypatch.setattr(tk, "get", lambda *a, **k: page("<html></html>"))
    with pytest.raises(tk.RateLimitError):
        tk.ThyssenkruppBoard().load(5)


def test_dsp_places_nationwide_postings_in_india(monkeypatch):
    rows = [{"id": i, "uuid": f"u{i}", "title": "Engineer", "location": place}
            for i, place in enumerate(["None", None, "Mumbai"])]
    body = json.dumps({"status": "success", "data": rows, "meta": {"total_data_count": 3}})
    monkeypatch.setattr(dsp, "get", lambda *a, **k: page(body))
    assert [j["location"] for j in dsp.SkimaBoard().load(5)] == ["India", "India", "Mumbai, India"]


def fourflow_board(monkeypatch, listed, linked):
    base = "https://careers.4flow.com/jobs/"
    opened = []

    def get(url, *a, **k):
        if "sitemap" in url:
            return sitemap(*(base + u for u in listed))
        if url.endswith("/search"):
            return page("".join(f'<a href="{base}{u}">{t}</a>' for u, t in linked.items()))
        opened.append(url)
        country = "Indien" if "blr" in url else "Tschechien"
        return page('<script type="application/ld+json">' + json.dumps({
            "@type": "JobPosting", "description": "Build it", "datePosted": "2026-12-01",
            "jobLocation": {"address": {"addressLocality": "Bengaluru", "addressCountry": country}}}) + "</script>")

    monkeypatch.setattr(fourflow, "get", get)
    monkeypatch.setattr(fourflow.time, "sleep", lambda *_: None)
    return fourflow.FourflowBoard(), opened


def test_fourflow_opens_only_relevant_titles_and_keeps_india(monkeypatch):
    linked = {"a/blr": "Software Engineer", "b/pilsen": "Software Engineer", "c/x": "Freight Clerk"}
    board, opened = fourflow_board(monkeypatch, linked, linked)
    jobs = board.load(5)
    assert [(j["id"], j["location"]) for j in jobs] == [("blr", "Bengaluru, India")]
    assert len(opened) == 2
    assert board.fetch_job_description(jobs[0]["application_url"]) == ("Build it", "2026-12-01")


def test_fourflow_rejects_a_list_that_differs_from_its_sitemap(monkeypatch):
    board, _ = fourflow_board(monkeypatch, ["a/blr", "b/blr"], {"a/blr": "Software Engineer"})
    with pytest.raises(fourflow.RateLimitError, match="1 jobs"):
        board.load(5)


def test_reread_restarts_only_for_moved_results(monkeypatch):
    monkeypatch.setattr(boards.time, "sleep", lambda *_: None)
    outcomes = iter([boards.RepeatedPosting("moved"), ["job"]])

    def read():
        item = next(outcomes)
        if isinstance(item, Exception):
            raise item
        return item

    assert boards.reread(read) == ["job"]
    calls = []

    def always(error):
        calls.append(1)
        raise error

    with pytest.raises(boards.RepeatedPosting):
        boards.reread(lambda: always(boards.RepeatedPosting("moved")))
    assert len(calls) == 3
    with pytest.raises(boards.RateLimitError):
        boards.reread(lambda: always(boards.RateLimitError("broken")))
    assert len(calls) == 4


@pytest.mark.parametrize("headers,message", [
    ({"cf-mitigated": "challenge"}, "bot check"), ({}, "429")])
def test_post_names_a_bot_check(monkeypatch, headers, message):
    response = requests.Response()
    response.status_code = 429
    response.headers.update(headers)
    monkeypatch.setattr(boards.requests, "post", lambda *a, **k: response)
    monkeypatch.setattr(boards.time, "sleep", lambda *_: None)
    with pytest.raises(boards.RateLimitError, match=message):
        boards.post("https://x.example/jobs", {}, 5)
