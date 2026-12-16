from unittest.mock import Mock

import pytest

import navi_fetcher as navi
import saplabs_fetcher as sap


def reply(data):
    result = Mock()
    result.json.return_value = data
    return result


def test_navi_public_careerpage(monkeypatch):
    monkeypatch.setattr(navi, "_cache_filled", False)
    monkeypatch.setattr(navi, "_cache_error", None)
    monkeypatch.setattr(navi, "_job_cache", [])
    monkeypatch.setattr(navi, "_detail_cache", {})
    job = {"JobId": "abc", "JobTitle": "Developer", "JobIdObfuscated": "x%2Fy",
           "JobDescV2": "teaser", "Location": '[{"Address":"Delhi, India"}]'}
    get = Mock(side_effect=[Mock(status_code=403), reply({"access_token": "public"}),
                            reply({"JobId": "wrong", "JobDescriptionV2": "Wrong"}),
                            reply({"JobId": "abc", "JobDescriptionV2": "<p>Full role</p>"})])
    post = Mock(return_value=reply({"Total": 1, "Result": [job]}))
    monkeypatch.setattr(navi.requests, "get", get)
    monkeypatch.setattr(navi.requests, "post", post)
    row, = navi.fetch_jobs("", "India")
    assert row["id"] == "abc" and row["location"] == "Delhi, India"
    assert post.call_args.kwargs["params"]["pageType"] == 0
    with pytest.raises(navi.RateLimitError, match="mismatched"):
        navi.fetch_job_description(row["application_url"])
    assert navi.fetch_job_description(row["application_url"])[0] == "Full role"
    assert "tkn=x%2Fy&" in get.call_args.args[0]


def test_sap_embedded_role_only(monkeypatch):
    section = {"text": "Benefits and boilerplate."}
    data = {"jobAd": {"sections": {"companyDescription": section}}}
    monkeypatch.setattr(sap, "get", Mock(return_value=reply(data)))
    with pytest.raises(sap.RateLimitError):
        sap.fetch_job_description("https://example.org/1")
    section["text"] += "<strong>Build</strong>AI<strong>Bring</strong>Python<strong>Belong</strong>Benefits"
    assert sap.fetch_job_description("https://example.org/1")[0] == "AI Bring Python"
