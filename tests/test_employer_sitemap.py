import json
from unittest.mock import Mock

import pytest

import _employer_sitemap as sitemap


def test_throttle_recovery_requires_verified_india_and_marks_gap(monkeypatch):
    public = "https://example.org/jobs"
    urls = [public + "/job/Mumbai/Role_JR123-1", public + "/job/Pune/Role_JR124",
            "https://elsewhere.example/job/Mumbai/Role_JR125"]
    xml = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"

    def page(key, country):
        data = {"@type": "JobPosting", "title": "Engineer", "description": "<p>Full JD</p>",
                "identifier": {"value": key}, "jobLocation": {"address": {"addressCountry": country}}}
        return Mock(status_code=200, text=f'<script type="application/ld+json">{json.dumps(data)}</script>')

    get = Mock(side_effect=[Mock(content=xml.encode()), page("JR123", "India"), page("JR124", "USA")])
    monkeypatch.setattr(sitemap.requests, "get", get)
    monkeypatch.setattr(sitemap.time, "sleep", lambda _: None)
    provider = Mock(side_effect=RuntimeError("429"))
    wrapped = sitemap.recover_on_throttle(provider, public, RuntimeError)
    recovered = wrapped("", "India")
    assert recovered.total is None
    assert [job["id"] for job in recovered] == ["JR123"]
    assert recovered[0]["description"] == "Full JD"
    with pytest.raises(RuntimeError, match="coverage incomplete"):
        wrapped("software", "India", start=1)
    assert provider.call_count == 1 and get.call_count == 3


def test_throttle_empty_sitemap_does_not_clear_failure(monkeypatch):
    monkeypatch.setattr(sitemap.time, "sleep", lambda _: None)
    monkeypatch.setattr(sitemap.requests, "get", Mock(return_value=Mock(content=b"<urlset/>")))
    wrapped = sitemap.recover_on_throttle(Mock(side_effect=RuntimeError("429")), "https://example.org", RuntimeError)
    with pytest.raises(RuntimeError, match="429"):
        wrapped("", "India")
