"""Python and AI/ML titles match on their own, but a passing mention of Python does not."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

import matcher

PYTHON = "Build backend services in Python on AWS."


def run(title, description, location="Mumbai, India"):
    config = matcher.load_config(ROOT / "config.yaml")
    config["search"] = {**config["riveron_search"], "keywords": ["x"], "inter_page_delay": 0}
    job = {"id": "1", "title": title, "location": location, "posting_date": "", "application_url": "https://x/1"}
    fetcher = SimpleNamespace(
        RateLimitError=matcher.RateLimitError,
        fetch_jobs=lambda *a, start=0, **k: [] if start else [dict(job)],
        fetch_job_description=lambda *a, **k: (description, ""))
    return [j["tags"] for j in matcher.find_matching_jobs(config, fetcher, source_label="X")[1]]


@pytest.mark.parametrize("title", [
    "Python Developer", "Senior Software Engineer (Python)", "AI/ML Engineer", "Machine Learning Engineer",
    "AI Engineer", "Software Engineer 2- MLOps"])
def test_python_and_ai_titles_match(title):
    assert run(title, PYTHON) == [["AI / ML / Python"]]


@pytest.mark.parametrize("title,description", [
    ("Software Engineer", PYTHON),
    ("Maintenance Software Engineer", PYTHON),
    ("HTML Developer", PYTHON),
    ("AI Engineer", "Build models in Scala with TypeScript tools."),
    ("Python Developer", PYTHON + " 12+ years of experience required."),
])
def test_other_jobs_still_do_not_match(title, description):
    assert run(title, description) == []


def test_excluded_city_still_wins():
    assert run("Python Developer", PYTHON, "Pune, India") == []


def test_tags_are_not_repeated_and_dotnet_is_kept():
    assert run("AI Engineer", PYTHON + " Uses LangChain.") == [["AI / ML / Python"]]
    assert run("AI Engineer", PYTHON + " Also C# services.") == [[".NET / C#", "AI / ML / Python"]]


def test_title_matches_pass_an_employers_own_description_filter():
    import run_company
    spec = SimpleNamespace(requires_tech_in_description=True, source="X")
    jobs = [{"id": "1", "title": "Python Developer", "description": PYTHON, "title_match": True},
            {"id": "2", "title": "Software Engineer", "description": PYTHON, "title_match": False}]
    kept = run_company._apply_description_filter(jobs, {"require_tech_in_description": [".NET"]}, spec)
    assert [job["id"] for job in kept] == ["1"]


def test_every_company_excludes_coimbatore():
    import run_company
    from company_registry import COMPANY_REGISTRY
    config = run_company.load_config(ROOT / "config.yaml")
    for slug, spec in COMPANY_REGISTRY.items():
        assert "Coimbatore" in run_company._pipeline_config(config, spec)["search"]["exclude_locations"], slug
    assert run("Python Developer", PYTHON, "Coimbatore, India") == []
