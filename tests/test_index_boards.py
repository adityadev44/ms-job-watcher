"""Eighth GCC wave: shared board adapters, India scoping and hard failures."""
import importlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import _index_boards as boards
import _workday_directory as directory
import candescent_fetcher
import simplifyalpha_fetcher
import westernunion_fetcher
from gcc_public_boards import RateLimitError


def page(payload):
    body = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(text=body, content=body.encode(), json=lambda: json.loads(body))


def serve(monkeypatch, module, *payloads):
    answers = iter(payloads)
    monkeypatch.setattr(module, "get", lambda *a, **k: page(next(answers)))
    monkeypatch.setattr(boards.time, "sleep", lambda _: None)


def load(board):
    return board.fetch_jobs("", "India", num=100)


def test_collect_reads_every_page():
    pages = {0: ([{"id": "1"}], 3, ["1", "2"]), 2: ([{"id": "3"}], 3, ["3"])}
    assert [job["id"] for job in boards._collect(pages.get)] == ["1", "3"]


@pytest.mark.parametrize("pages,message", [
    ({0: ([], 3, ["1", "2"]), 2: ([], 3, ["2"])}, "2 distinct postings of 3"),
    ({0: ([], 3, ["1"]), 1: ([], 3, [])}, "ended at 1 of 3"),
    ({0: ([], None, [])}, "Invalid inventory total")])
def test_collect_rejects_overlapping_short_or_untotalled_pages(pages, message):
    with pytest.raises(RateLimitError, match=message):
        boards._collect(pages.get)


def test_places_keep_target_offices_and_name_the_country():
    assert boards._places(["Pune", "Hyderabad"]) == "Hyderabad, India"
    assert boards._places([""]) == "India"


def oracle(rows, total):
    return {"items": [{"TotalJobsCount": total, "requisitionList": rows}]}


def test_oracle_keeps_india_offices_including_secondary_ones(monkeypatch):
    serve(monkeypatch, boards, oracle([
        {"Id": 1, "Title": "Engineer", "PrimaryLocation": "Austin, TX, United States",
         "secondaryLocations": [{"Name": "Hyderabad, TS, India"}]},
        {"Id": 2, "Title": "Clerk", "PrimaryLocation": "Gary, Indiana, United States"}], 2))
    assert [(j["id"], j["location"]) for j in load(boards.OracleSite("x.fa", "CX"))] == [("1", "Hyderabad, TS, India")]


def test_smartrecruiters_rejects_an_ignored_country_filter(monkeypatch):
    serve(monkeypatch, boards, {"totalFound": 1, "content": [
        {"id": "1", "name": "Engineer", "location": {"country": "us", "city": "Austin"}}]})
    with pytest.raises(RateLimitError, match="ignored the India filter"):
        load(boards.SmartRecruiters("x"))


ROW = ('<tr class="data-row"><td><a class="jobTitle-link" href="/job/a/{0}/">Engineer {0}</a></td>'
       '<td class="colLocation"><span class="jobLocation">{1}</span></td></tr>')


def test_successfactors_table_separates_india_from_indiana(monkeypatch):
    serve(monkeypatch, boards, '<span class="paginationLabel">Results 1 – 3 of 3</span>' + ROW.format(
        1, "Bengaluru, KA, IN, 560048") + ROW.format(2, "Fort Wayne, IN, US, 46801") + ROW.format(3, "Mumbai, IN"))
    assert [(j["id"], j["location"]) for j in load(boards.SuccessFactorsPage("https://x"))] == [
        ("1", "Bengaluru, KA, India, 560048"), ("3", "Mumbai, India")]


def test_successfactors_tiles_use_the_multilocation_field(monkeypatch):
    serve(monkeypatch, boards, 'jobRecordsFound: parseInt("1") <li class="job-tile">'
          '<a class="jobTitle-link" href="/job/a/9/">Tester</a>'
          '<div id="job-9-desktop-section-multilocation-value">Whitefield Bangalore, IN, 560048</div></li>')
    assert load(boards.SuccessFactorsPage("https://x"))[0]["location"] == "Whitefield Bangalore, India, 560048"


def test_successfactors_no_results_ignores_suggested_foreign_jobs(monkeypatch):
    serve(monkeypatch, boards, '<div id="noresults">None</div>' + ROW.format(1, "Perth, AU"))
    assert load(boards.SuccessFactorsPage("https://x")) == []


def test_successfactors_page_without_a_total_fails(monkeypatch):
    serve(monkeypatch, boards, ROW.format(1, "Mumbai, IN"))
    with pytest.raises(RateLimitError, match="total missing"):
        load(boards.SuccessFactorsPage("https://x"))


def test_successfactors_search_asks_for_a_fixed_order(monkeypatch):
    sent = []

    def post(url, json, **kwargs):
        sent.append(json)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"totalJobs": 1, "jobSearchResult": [
            {"response": {"id": "7", "unifiedStandardTitle": "R&amp;D Engineer", "urlTitle": "R&amp;D-Engineer",
                          "brandUrl": "blue", "jobLocationShort": ["Hyderabad, IND ", "Austin, USA "]}}]})

    session = Mock(post=post, headers={})
    session.get.return_value = _stream(b'var CSRFToken = "abc";')
    monkeypatch.setattr(boards.requests, "Session", lambda: session)
    job = load(boards.SuccessFactorsSearch("https://x"))[0]
    assert sent[0]["sortBy"] == "date" and sent[0]["location"] == "India"
    assert (job["title"], job["location"], job["application_url"]) == (
        "R&D Engineer", "Hyderabad, India", "https://x/blue/job/R&D-Engineer/7-en_US")


class _stream:
    def __init__(self, *chunks):
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        yield from self.chunks


def test_postings_are_read_only_up_to_the_footer(monkeypatch):
    def endless():
        yield b'<p itemprop="description">Build</p><p itemprop="description">APIs</p><div id="footer">'
        raise AssertionError("read past the footer")

    response = _stream()
    response.iter_content = lambda size: endless()
    monkeypatch.setattr(boards, "get", lambda *a, **k: response)
    assert boards._successfactors_description("https://x/job/1", 5)[0] == "Build APIs"


def test_slow_pages_are_abandoned(monkeypatch):
    clock = iter([0, 61])
    monkeypatch.setattr(boards.time, "monotonic", lambda: next(clock))
    with pytest.raises(RateLimitError, match="too long"):
        boards._read_until(_stream(b"x"), rb"never")


def radancy(total, *ids):
    links = "".join(f'<li><a data-job-id="{i}" href="/job/x/{i}"><h2>Engineer</h2></a>'
                    '<span class="job-location">Bengaluru</span></li>' for i in ids)
    return (f'<section id="search-results" data-facet-term="1269750" data-current-page="1" '
            f'data-total-job-results="{total}" data-records-per-page="15">{links}</section>')


def test_radancy_checks_its_india_total(monkeypatch):
    serve(monkeypatch, boards, radancy(1, 5), radancy(2, 5), radancy(0), "<html></html>")
    assert load(boards.RadancyIndia("https://x", "1"))[0]["location"] == "Bengaluru, India"
    with pytest.raises(RateLimitError, match="Read 1 of 2"):
        load(boards.RadancyIndia("https://x", "1"))
    assert load(boards.RadancyIndia("https://x", "1")) == []
    with pytest.raises(RateLimitError, match="page 1 missing"):
        load(boards.RadancyIndia("https://x", "1"))


def test_eightfold_drops_foreign_rows(monkeypatch):
    row = {"name": "Engineer", "postedTs": 1796128381}
    serve(monkeypatch, boards, {"status": 200, "data": {"count": 2, "positions": [
        {**row, "id": 1, "locations": ["Ahmedabad, India"]}, {**row, "id": 2, "locations": ["Chicago, USA"]}]}})
    assert [j["id"] for j in load(boards.EightfoldSearch("https://x", "x.com"))] == ["1"]


RSS = ('<rss xmlns:tt="https://teamtailor.com/locations"><channel><link>https://x</link><item><title>Engineer</title>'
       '<description>Build</description><pubDate>Tue, 22 Dec 2026 08:53:03 +0000</pubDate><link>https://x/jobs/1</link>'
       '<guid>g1</guid><tt:locations><tt:location><tt:city>Bengaluru</tt:city><tt:country>{}</tt:country>'
       '</tt:location></tt:locations></item></channel></rss>')


def test_teamtailor_reads_india_items_and_rejects_a_broken_feed(monkeypatch):
    serve(monkeypatch, boards, RSS.format("India"), RSS.format("Spain"), "<html>oops")
    assert load(boards.TeamtailorFeeds("a", "b"))[0]["posting_date"] == "2026-12-22"
    with pytest.raises(RateLimitError, match="not valid XML"):
        load(boards.TeamtailorFeeds("a"))


def test_comeet_reads_embedded_positions(monkeypatch):
    row = {"uid": "D1", "name": "Backend Developer - .NET", "url_comeet_hosted_page": "https://x/D1",
           "location": {"country": "IN", "city": "Gurgaon"}, "time_updated": "2026-12-28T00:00:00Z",
           "custom_fields": {"details": [{"value": "<p>C#</p>"}]}}
    serve(monkeypatch, boards, f"COMPANY_POSITIONS_DATA = {json.dumps([row])};", "<html></html>")
    board = boards.Comeet("x", "F")
    assert load(board)[0]["location"] == "Gurgaon, India"
    assert board.fetch_job_description("https://x/D1") == ("C#", "2026-12-28")
    with pytest.raises(RateLimitError, match="positions missing"):
        load(boards.Comeet("x", "F"))


def test_workable_follows_its_page_token_and_checks_the_total(monkeypatch):
    row = {"shortcode": "A", "title": "Engineer", "locations": [{"countryCode": "IN", "city": "Bengaluru"}]}
    answers = [{"total": 2, "results": [row], "nextPage": "t"},
               {"total": 2, "results": [{"shortcode": "B", "title": "X", "locations": [{"countryCode": "US"}]}]},
               {"total": 5, "results": [row]}]
    calls = []
    monkeypatch.setattr(boards, "post", lambda url, body, timeout: calls.append(body) or answers[len(calls) - 1])
    assert [j["id"] for j in load(boards.Workable("x"))] == ["A"]
    assert calls[1]["token"] == "t"
    with pytest.raises(RateLimitError, match="1 of 5"):
        load(boards.Workable("x"))


def test_breezy_bamboo_trakstar_and_rippling_keep_only_india(monkeypatch):
    serve(monkeypatch, boards,
          [{"id": "1", "name": "A", "url": "https://x/1", "location": {"country": {"id": "IN"}, "city": "Mumbai"}},
           {"id": "2", "name": "B", "url": "https://x/2", "location": {"country": {"id": "US"}}}],
          {"meta": {"totalCount": 2}, "result": [{"id": "3"}, {"id": "4"}]},
          {"result": {"jobOpening": {"jobOpeningName": "C", "description": "SAS",
                                     "location": {"addressCountry": "India", "city": "Bangalore"}}}},
          {"result": {"jobOpening": {"jobOpeningName": "D", "location": {"addressCountry": "Israel"}}}},
          '<a href="/jobs/k1/"><h3 class="js-job-list-opening-name">E</h3><span class="meta-job-location-city">'
          'Bengaluru</span><span class="meta-job-location-country">India</span></a><a href="/jobs/k2/">'
          '<span class="meta-job-location-country">Poland</span></a>',
          [{"uuid": "u", "name": "F", "url": "https://x/u", "workLocation": {"label": "Hyderabad, Telangana"}},
           {"uuid": "v", "name": "G", "url": "https://x/v", "workLocation": {"label": "Houston, TX"}}])
    found = [load(board) for board in (
        boards.Breezy("x"), boards.BambooHR("x"), boards.Trakstar("x"), boards.RipplingBoard("x"))]
    assert [[(j["id"], j["title"]) for j in jobs] for jobs in found] == [
        [("1", "A")], [("3", "C")], [("k1", "E")], [("u", "F")]]


@pytest.mark.parametrize("board,payload", [
    (boards.Breezy("x"), {}), (boards.RipplingBoard("x"), {}), (boards.Trakstar("x"), "<html></html>"),
    (boards.BambooHR("x"), {"meta": {"totalCount": 3}, "result": []})])
def test_changed_responses_are_failures_not_empty_boards(monkeypatch, board, payload):
    serve(monkeypatch, boards, payload)
    with pytest.raises(RateLimitError):
        load(board)


def test_simplify_alpha_reads_india_postings_and_notices_layout_changes(monkeypatch):
    listing = '<a href="/current-openings/dev">Apply</a>'
    posting = ('<h2>.NET Developer</h2><div class="job-meta"><div>June 29, 2026</div><div>|</div>'
               '<div>Hyderabad, India</div></div><div class="w-richtext">C#</div>')
    serve(monkeypatch, simplifyalpha_fetcher, listing, posting, listing, "<h2>x</h2>", "<html></html>")
    job = load(simplifyalpha_fetcher.SimplifyAlphaBoard())[0]
    assert (job["location"], job["posting_date"]) == ("Hyderabad, India", "2026-06-29")
    for message in ("layout changed", "openings missing"):
        with pytest.raises(RateLimitError, match=message):
            load(simplifyalpha_fetcher.SimplifyAlphaBoard())


def test_western_union_confirms_that_an_empty_answer_is_real(monkeypatch):
    empty, live = {"totalHits": 0, "searchResults": []}, {"totalHits": 78, "searchResults": []}
    serve(monkeypatch, westernunion_fetcher, empty, live, empty, empty)
    assert load(westernunion_fetcher.WesternUnionBoard()) == []
    with pytest.raises(RateLimitError, match="inventory missing"):
        load(westernunion_fetcher.WesternUnionBoard())


US_ONLY = [{"facetParameter": "locations", "values": [{"descriptor": "Waterloo, Canada", "id": "ca"}]}]


def test_only_opted_in_workday_boards_may_have_no_india_office():
    assert directory.IndiaOffices("x.wd1", "x", "S", may_be_empty=True).india_filter(US_ONLY) is None
    with pytest.raises(RateLimitError):
        directory.IndiaOffices("x.wd1", "x", "S").india_filter(US_ONLY)
    with pytest.raises(RateLimitError):
        directory.IndiaOffices("x.wd1", "x", "S", may_be_empty=True).india_filter([])


def test_candescent_office_labels():
    board = candescent_fetcher.CandescentBoard("x.wd1", "x", "S")
    facets = [{"facetParameter": "locations", "values": [
        {"descriptor": "IN - Bengaluru - Office", "id": "b"}, {"descriptor": "US - Georgia - Virtual", "id": "g"}]}]
    assert board.india_filter(facets) == {"locations": ["b"]}
    assert board.place("IN - Telangana - Virtual") == "Telangana, India"


def phenom(total, *rows):
    return {"refineSearch": {"status": 200, "totalHits": total, "data": {"jobs": [
        {"jobSeqNo": key, "title": "Engineer", "country": country, "cityStateCountry": f"Hyderabad, {country}"}
        for key, country in rows]}}}


def phenom_board(monkeypatch, *answers):
    replies = iter(answers)
    monkeypatch.setattr(boards, "post", lambda *a: next(replies))
    return boards.PhenomSearch("https://x", "R", "us", "en")


def test_phenom_search_keeps_india_and_checks_its_filter(monkeypatch):
    assert [j["id"] for j in load(phenom_board(monkeypatch, phenom(2, ("a", "India"), ("c", "IND"))))] == ["a", "c"]
    with pytest.raises(RateLimitError, match="foreign jobs"):
        load(phenom_board(monkeypatch, phenom(2, ("a", "India"), ("b", "Peru"))))


def test_phenom_search_confirms_an_empty_answer(monkeypatch):
    assert load(phenom_board(monkeypatch, phenom(0), phenom(9, ("b", "Peru")))) == []
    with pytest.raises(RateLimitError, match="inventory missing"):
        load(phenom_board(monkeypatch, phenom(0), phenom(0)))


def test_dayforce_keeps_india_addresses(monkeypatch):
    rows = [{"jobPostingId": n, "jobTitle": "Engineer", "jobDescription": "C#",
             "postingStartTimestampUTC": "2026-12-22T18:30:00+00:00",
             "postingLocations": [{"isoCountryCode": code, "formattedAddress": place}]}
            for n, code, place in ((1, "IN", "Bengaluru, Karnataka, India"), (2, "US", "Gary, IN, USA"))]
    replies = {"get": {"csrfToken": "t"}, "post": {"maxCount": 2, "jobPostings": rows}}
    answer = {name: SimpleNamespace(raise_for_status=lambda: None, json=lambda name=name: replies[name])
              for name in replies}
    monkeypatch.setattr(boards.requests, "Session", lambda: Mock(
        headers={}, get=lambda *a, **k: answer["get"], post=lambda *a, **k: answer["post"]))
    assert [(j["id"], j["location"]) for j in load(boards.Dayforce("x", "S"))] == [
        ("1", "Bengaluru, Karnataka, India")]
    replies["post"] = {"maxCount": 3, "jobPostings": rows}
    monkeypatch.setattr(boards.time, "sleep", lambda _: None)
    with pytest.raises(RateLimitError, match="distinct postings"):
        load(boards.Dayforce("x", "S"))


def test_smartrecruiters_zero_needs_a_live_company(monkeypatch):
    empty = {"totalFound": 0, "content": []}
    serve(monkeypatch, boards, empty, {"totalFound": 9}, empty, {"totalFound": 0})
    assert load(boards.SmartRecruiters("x")) == []
    with pytest.raises(RateLimitError, match="inventory missing"):
        load(boards.SmartRecruiters("x"))


def test_radancy_never_guesses_a_missing_location(monkeypatch):
    serve(monkeypatch, boards, radancy(1, 5).replace("Bengaluru", ""))
    with pytest.raises(RateLimitError, match="no location"):
        load(boards.RadancyIndia("https://x", "1"))


def test_workday_country_filter_vouches_for_small_towns():
    board = directory.IndiaOffices("x.wd1", "x", "S")
    assert board.unresolved({"locationCountry": ["in"]}, ["Vapi Plant"]) == "Vapi Plant, India"
    assert board.unresolved({"locations": ["1"]}, ["Vapi Plant"]) == ""
    assert board.unresolved({"locationCountry": ["in"]}, [""]) == ""
