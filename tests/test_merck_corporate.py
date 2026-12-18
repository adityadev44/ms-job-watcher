from unittest.mock import Mock
import pytest
import merck_fetcher as m


@pytest.mark.parametrize("incomplete,identifier", [(None, "R123"), ("short", "R123"), (None, "R456")])
def test_msd_identity_and_total(monkeypatch, incomplete, identifier):
    url = m._directory.job_base + "/MSD1GBR123ENGB"
    row = dict(id=identifier, application_url=url)
    monkeypatch.setattr(m._directory, "inventory", Mock(return_value=[row]))
    monkeypatch.setattr(m._directory, "incomplete", incomplete)
    m._published.cache_clear()
    try:
        if incomplete or identifier != "R123":
            assert not m._published()
        else:
            assert m.fetch_jobs("", "India") == [row]
            assert m.fetch_jobs("", "India", start=1) == []
            monkeypatch.setattr(m._directory, "fetch_job_description", Mock(return_value=("Python", "")))
            assert m.fetch_job_description(url) == ("Python", "")
    finally:
        m._published.cache_clear()
