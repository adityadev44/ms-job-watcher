import json
from unittest.mock import Mock

import pytest

import arctera_fetcher as ar


@pytest.mark.parametrize("title,count", [("Arctera Engineer", 1), ("Citrix Engineer", 0)])
def test_parent_identity_and_count(monkeypatch, title, count):
    link = ar._BASE + "test"
    page = f"""<li data-filter="country_code" data-value="india" data-count="1">
        <input value="IN" checked></li><a href="{link}">test</a>"""
    data = {"@type": "JobPosting", "jobLocation": [{"address": {"addressCountry": "IN"}}],
            "description": "Engineer. About Us: Arctera", "title": title, "datePosted": "2026-01-01"}
    detail = f'Req ID: R123 <script type="application/ld+json">{json.dumps(data)}</script>'
    monkeypatch.setattr(ar, "get", Mock(side_effect=[
        Mock(content=page), Mock(content=detail), Mock(content=page.replace('count="1"', 'count="2"'))]))
    board = ar.Arctera("test", "test", "test")
    jobs = board.corporate(10)
    assert len(jobs) == count
    if count:
        assert jobs[0]["id"] == "R123"
        assert board.fetch_job_description(link)[0] == data["description"]
    with pytest.raises(ar.RateLimitError):
        board.corporate(10)
