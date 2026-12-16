import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import affine_fetcher as affine


URL = "https://talintel.affineanalytics.ai/careers/72a34c4f-c1d4-4d42-bb24-48649196eea9"


def test_affine_listing_and_details(monkeypatch):
    role = dict(code="SEN00107", title="DevOps Engineer", applyUrl=URL)
    get = Mock()
    monkeypatch.setattr(affine, "get", get)
    get.return_value.json.return_value = {
        "source": "talintel", "jobs": [
            dict(role, location="Chicago, IL"),
            dict(role, location="Bengaluru, Hyderabad, Gurugram"),
        ]}
    board = affine.Affine()
    assert board.fetch_jobs("", "") == [
        dict(id="SEN00107", title="DevOps Engineer", application_url=URL,
             posting_date="", location="Bengaluru, Hyderabad, Gurugram, India")]
    assert board.fetch_jobs("", "", start=1) == []
    assert get.call_count == 1
    get.return_value.text = "<main><article><h2>Job Description</h2>Cloud</article>Form</main>"
    assert affine.fetch_job_description(URL) == ("Job Description Cloud", "")
    get.return_value.text = "<main>Expired</main>"
    with pytest.raises(affine.RateLimitError):
        affine.fetch_job_description(URL)


def test_affine_source_change_is_visible(monkeypatch):
    get = Mock()
    monkeypatch.setattr(affine, "get", get)
    get.return_value.json.return_value = {"other": []}
    with pytest.raises(affine.RateLimitError):
        affine.Affine().fetch_jobs("", "")
