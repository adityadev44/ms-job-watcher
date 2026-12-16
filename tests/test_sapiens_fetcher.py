"""Sapiens public HiBob ads and inline descriptions."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from sapiens_fetcher import SapiensBoard, RateLimitError


@pytest.fixture
def ad():
    return dict(id="abc", title="Developer", country="India", publishedAt="2026-11-12T00:00Z",
                postingLocations=[dict(country="India", city="Bengaluru")],
                description="<p>Build</p>", requirements="Python", responsibilities="Code")


def test_ad(ad):
    board = SapiensBoard()
    job, = board.parse([ad])
    assert job["location"] == "Bengaluru, India"
    assert job["application_url"] == "https://sapiens.careers.hibob.com/jobs/abc"
    assert board.fetch_job_description(job["application_url"]) == ("Build Code Python", "2026-11-12")


def test_foreign_job(ad):
    assert SapiensBoard().parse([dict(ad, country="France", postingLocations=[])]) == []


@pytest.mark.parametrize("key", ["title", "id"])
def test_required_fields(ad, key):
    with pytest.raises(RateLimitError):
        SapiensBoard().parse([dict(ad, **{key: ""})])


@pytest.mark.parametrize("rows", [None, {}, "bad"])
def test_bad_inventory(rows):
    with pytest.raises(RateLimitError):
        SapiensBoard().parse(rows)


def test_no_duplicates(ad):
    with pytest.raises(RateLimitError):
        SapiensBoard().parse([ad, ad])


def test_empty_description(ad):
    with pytest.raises(RateLimitError):
        SapiensBoard().parse([dict(ad, description="", requirements="", responsibilities="")])
