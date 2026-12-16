"""
Tests for src/matcher.py.

All tests use fabricated or saved sample data — no live API calls.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


# ---------------------------------------------------------------------------
# Speed guard: prevent time.sleep from slowing the suite
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("matcher.time.sleep", lambda *_: None)

from matcher import (
    fetch_job_description,
    find_matching_jobs,
    is_india_job,
    matches_skills,
    passes_exclude_check,
    passes_title_family_check,
    _derive_tags,
    _normalize_text,
    _requires_excessive_experience,
    _strip_html,
    _strip_optional_sections,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

TITLE_FAMILY = [
    "software engineer",
    "software development engineer",
    "SDE",
    "SWE",
    "full stack engineer",
    "backend engineer",
    "full-stack developer",
    "backend developer",
    ".NET developer",
    "application developer",
    "application engineer",
]

SKILLS = [
    ".NET", ".NET Core", ".NET Framework", "dotnet",
    "C#", "ASP.NET", "Web API", "REST",
    "SQL Server", "T-SQL", "SQL", "Azure",
    "Angular", "TypeScript", "JavaScript", "React",
    "Entity Framework",
]

EXCLUDE = [
    "intern", "internship", "trainee", "apprentice", "fresher",
    "graduate", "new grad", "university",
    "head of", "engineering manager", "manager",
    "mechanical", "electrical", "industrial", "hardware",
    "firmware", "embedded", "datacenter technician",
    "network engineer", "sales engineer", "solutions engineer",
    "customer engineer", "support engineer",
]

# A job that should pass every filter
GOOD_JOB = {
    "id":               "200099001",
    "title":            "Senior Software Engineer",
    "location":         "India, Telangana, Hyderabad",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999001?domain=microsoft.com",
}
GOOD_DESCRIPTION = (
    "We are looking for a Senior Software Engineer to join our Azure team. "
    "You will work with C#, ASP.NET, and SQL Server to build scalable backend services."
)

# A job that should be rejected because the title contains 'intern'
INTERN_JOB = {
    "id":               "200099002",
    "title":            "Software Engineer Intern",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999002?domain=microsoft.com",
}

# A job whose title passes all filters but whose description never mentions our stack
OUT_OF_STACK_JOB = {
    "id":               "200099003",
    "title":            "Senior Software Engineer",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999003?domain=microsoft.com",
}
OUT_OF_STACK_DESCRIPTION = (
    "Join our machine-learning platform team. You will use Python, Java, "
    "TensorFlow, and Spark to build scalable data pipelines. Strong ML background preferred."
)

# A job that should pass via the AI/ML/Python track only
AI_JOB = {
    "id":               "200099004",
    "title":            "Machine Learning Engineer",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999004?domain=microsoft.com",
}
AI_DESCRIPTION = (
    "We are building a production retrieval augmented generation platform using "
    "LangChain and LangGraph, with a vector database (ChromaDB) backing our "
    "generative ai search experience. Strong Python skills required."
)

# Real production false positive (Citi, 2026-08-31): a genuinely Python/AI role
# was ALSO tagged [.NET / C#] purely because it mentioned "SQL Server" as its
# database -- SQL Server is usable from any language, not a .NET-specific
# signal. Regression guard for the fix (SQL Server/T-SQL/Web API demoted out
# of the .NET/C# primary_skills group, kept only in the broader `skills` list).
PYTHON_JOB_WITH_SQL_SERVER = {
    "id":               "200099007",
    "title":            "Senior Python Application Developer",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-08-31",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999007?domain=microsoft.com",
}
PYTHON_JOB_WITH_SQL_SERVER_DESCRIPTION = (
    "We are looking for a Senior Python Developer to build generative ai "
    "features. The service persists data in SQL Server. Strong Python and "
    "prompt engineering experience required."
)

# Deliberately mentions ONLY hard AI tool names -- no "Python"/"machine learning"/
# other soft `skills` term, and no .NET term either. Regression guard: `skills`
# and `primary_skills` are two INDEPENDENT checks (a job must pass both), so every
# primary_skills term must also be listed in `skills` or a pure-AI-tooling
# description like this one gets silently dropped by the broad `skills` gate
# even though it clearly qualifies.
AI_ONLY_JOB = {
    "id":               "200099006",
    "title":            "Machine Learning Engineer",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999006?domain=microsoft.com",
}
AI_ONLY_DESCRIPTION = (
    "Build a production RAG platform using LangChain and LangGraph with a "
    "ChromaDB vector database."
)

# Real production false positive (Citi, 2026-09-09): a Core Java/Spring Boot
# role got tagged [AI / ML / Python] purely because its "Nice to Have" section
# named "RAG (Retrieval-Augmented Generation)" as optional tooling exposure,
# not an actual job requirement. Regression guard for _strip_optional_sections.
JAVA_JOB_WITH_OPTIONAL_RAG_MENTION = {
    "id":               "200099008",
    "title":            "Senior Java Backend Developer- Assistant Vice President",
    "location":         "India, Maharashtra, Pune",
    "posting_date":     "2026-09-09",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999008?domain=microsoft.com",
}
JAVA_JOB_WITH_OPTIONAL_RAG_MENTION_DESCRIPTION = (
    "Design, develop, and maintain scalable applications using Core Java, "
    "Spring Boot, REST APIs, and Microservices. Required Qualifications: "
    "Strong hands-on experience in Core Java, Spring Boot, REST APIs, SQL. "
    "Nice to Have: Exposure to GenAI applications, LLM-powered solutions, "
    "RAG (Retrieval-Augmented Generation), and AI platform integrations."
)

# A job that genuinely spans both tracks and should carry both tags
HYBRID_JOB = {
    "id":               "200099005",
    "title":            "Senior Software Engineer",
    "location":         "India, Karnataka, Bangalore",
    "posting_date":     "2026-06-01",
    "application_url":  "https://apply.careers.microsoft.com/careers/job/1970393556999005?domain=microsoft.com",
}
HYBRID_DESCRIPTION = (
    "Migrating legacy .NET Core and C# services onto a modern LangChain-based "
    "RAG platform. ASP.NET backend experience required alongside hands-on "
    "LangGraph and vector database work."
)


# ---------------------------------------------------------------------------
# _strip_html
# ---------------------------------------------------------------------------

def test_strip_html_removes_tags():
    result = _strip_html("<b>Overview</b><br><div><p>Some text</p></div>")
    assert "<" not in result
    assert "Overview" in result
    assert "Some text" in result


def test_strip_html_decodes_entities():
    result = _strip_html("C&#35; &amp; ASP.NET")
    assert "&amp;" not in result
    assert "ASP.NET" in result


# ---------------------------------------------------------------------------
# _strip_optional_sections
# ---------------------------------------------------------------------------

def test_strip_optional_sections_cuts_at_nice_to_have():
    text = "Required: Core Java. Nice to Have: RAG, LangChain."
    result = _strip_optional_sections(text)
    assert "RAG" not in result
    assert "Core Java" in result


def test_strip_optional_sections_case_insensitive_heading():
    text = "Required: Core Java. NICE TO HAVE: RAG, LangChain."
    result = _strip_optional_sections(text)
    assert "RAG" not in result


def test_strip_optional_sections_leaves_preferred_qualifications_intact():
    """Deliberately narrow: 'Preferred Qualifications' is not treated as
    optional -- several real AI/.NET roles gate their core stack behind it."""
    text = "Required: SQL. Preferred Qualifications: LangChain, RAG."
    result = _strip_optional_sections(text)
    assert "LangChain" in result


def test_strip_optional_sections_no_marker_returns_full_text():
    text = "Required: Core Java, Spring Boot, REST APIs."
    assert _strip_optional_sections(text) == text


# ---------------------------------------------------------------------------
# _requires_excessive_experience (10+ YOE filter)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "description",
    [
        # Regression case: Booking.com "Senior Full Stack Application
        # Developer" JD. The qualifier ("professional") and the literal word
        # "experience" have "software development" inserted between them --
        # the original regex required the qualifier to sit immediately
        # before "experience" and missed this.
        "Required Technical Skills: 12+ years of professional software "
        "development experience building large-scale systems.",
        "Minimum 10 years of professional IT experience required.",
        "At least 10 years of relevant industry experience.",
        "10+ years of experience with distributed systems.",
        "minimum of 10 years of relevant experience in software engineering.",
    ],
)
def test_requires_excessive_experience_matches_10_plus_yoe(description):
    assert _requires_excessive_experience(description) is True


@pytest.mark.parametrize(
    "description",
    [
        # Below the 10-year threshold -- must not be dropped, even with a
        # qualifier immediately before "experience".
        "5 years of professional experience with unrelated technologies.",
        "3-5 years experience in Python.",
        "5+ years experience with C# and ASP.NET.",
        "2 years of customer service experience.",
        # "10 years" appears, but not as a YOE requirement -- unrelated use
        # of "years" and "experience" in the same sentence must not trip
        # the filter now that the qualifier gap is wider.
        "We have been in business for 10 years and have great experience "
        "serving customers across many industries with a passion for "
        "excellence.",
    ],
)
def test_requires_excessive_experience_does_not_match_below_threshold(description):
    assert _requires_excessive_experience(description) is False


# ---------------------------------------------------------------------------
# _normalize_text
# ---------------------------------------------------------------------------

def test_normalize_text_lowercase():
    assert _normalize_text("Software Engineer") == "software engineer"


def test_normalize_text_roman_ii_to_arabic():
    assert _normalize_text("Software Engineer II") == "software engineer 2"
    assert _normalize_text("SWE II") == "swe 2"


def test_normalize_text_roman_iii_to_arabic():
    assert _normalize_text("Software Engineer III") == "software engineer 3"


def test_normalize_text_arabic_numeral_unchanged():
    assert _normalize_text("Software Engineer 2") == "software engineer 2"


def test_normalize_text_roman_case_insensitive():
    assert _normalize_text("software engineer ii") == "software engineer 2"


def test_normalize_text_dotnet_variants():
    assert _normalize_text(".NET developer") == "dotnet developer"
    assert _normalize_text("dot net developer") == "dotnet developer"
    assert _normalize_text("dotnet developer") == "dotnet developer"


def test_normalize_text_aspnet_kept_separate():
    # ASP.NET must not become "ASPdotnet" — it gets its own canonical form
    assert _normalize_text("ASP.NET") == "aspnet"
    assert _normalize_text("asp.net") == "aspnet"


def test_normalize_text_csharp_variants():
    assert _normalize_text("C#") == "csharp"
    assert _normalize_text("C-Sharp") == "csharp"
    assert _normalize_text("CSharp") == "csharp"


def test_normalize_text_hyphen_to_space():
    assert _normalize_text("full-stack developer") == "full stack developer"


# ---------------------------------------------------------------------------
# Filter predicates — unit tests
# ---------------------------------------------------------------------------

def test_is_india_job_true():
    assert is_india_job(GOOD_JOB) is True


def test_is_india_job_false():
    assert is_india_job({**GOOD_JOB, "location": "United States, Washington, Redmond"}) is False


# --- passes_title_family_check ---

def test_title_family_senior_software_engineer():
    assert passes_title_family_check(GOOD_JOB, TITLE_FAMILY) is True


def test_title_family_case_insensitive():
    assert passes_title_family_check({**GOOD_JOB, "title": "senior software engineer"}, TITLE_FAMILY) is True


def test_title_family_software_engineer_2_arabic():
    """'Software Engineer 2' must match via the 'software engineer' family term."""
    assert passes_title_family_check({**GOOD_JOB, "title": "Software Engineer 2"}, TITLE_FAMILY) is True


def test_title_family_software_development_engineer_ii():
    """'Software Development Engineer II' must match (Roman numeral normalised to Arabic)."""
    assert passes_title_family_check(
        {**GOOD_JOB, "title": "Software Development Engineer II"}, TITLE_FAMILY
    ) is True


def test_title_family_sde2_nospace():
    """'SDE2' must match the 'SDE' family term (SDE is a prefix of SDE2)."""
    assert passes_title_family_check({**GOOD_JOB, "title": "SDE2 - Backend"}, TITLE_FAMILY) is True


def test_title_family_sde_arabic():
    assert passes_title_family_check({**GOOD_JOB, "title": "SDE 2"}, TITLE_FAMILY) is True


def test_title_family_full_stack_hyphenated():
    assert passes_title_family_check({**GOOD_JOB, "title": "Full-Stack Developer"}, TITLE_FAMILY) is True


def test_title_family_dotnet_developer():
    assert passes_title_family_check({**GOOD_JOB, "title": ".NET Developer"}, TITLE_FAMILY) is True


def test_title_family_principal_passes_both_checks():
    """Principal Software Engineer passes both title-family and exclude checks.

    'principal' was removed from exclude_terms in the Sep 5 precision pass —
    real IC roles at BlackRock/Atlassian/Goldman use it as a seniority band.
    The description skill gate still applies, so only roles with actual tech
    content reach alerts.
    """
    assert passes_title_family_check(
        {**GOOD_JOB, "title": "Principal Software Engineer"}, TITLE_FAMILY
    ) is True
    assert passes_exclude_check(
        {**GOOD_JOB, "title": "Principal Software Engineer"}, EXCLUDE
    ) is True


# --- passes_exclude_check ---

def test_passes_exclude_check_good_job():
    assert passes_exclude_check(GOOD_JOB, EXCLUDE) is True


def test_passes_exclude_check_rejects_intern():
    assert passes_exclude_check(INTERN_JOB, EXCLUDE) is False


def test_passes_exclude_check_director_now_passes():
    """director/VP/principal were removed from exclude_terms in the Sep 5
    precision pass — genuine IC roles at BlackRock/Citi/Atlassian use them
    as seniority bands, not people-management signals."""
    assert passes_exclude_check({**GOOD_JOB, "title": "Director of Engineering"}, EXCLUDE) is True
    assert passes_exclude_check({**GOOD_JOB, "title": "Principal Software Engineer"}, EXCLUDE) is True
    assert passes_exclude_check({**GOOD_JOB, "title": "VP - Software Engineering"}, EXCLUDE) is True


def test_passes_exclude_check_rejects_manager():
    assert passes_exclude_check({**GOOD_JOB, "title": "Engineering Manager"}, EXCLUDE) is False


# --- word-boundary fix regression tests (Batch Onboarding Wave 1/2 bug) ---
# "manager" is a real exclude_terms entry, but a plain substring check would
# also match it inside unrelated words. Fixed via word-boundary matching in
# passes_exclude_check. (VP/director previously demonstrated this bug too but
# were removed from exclude_terms in the Sep 5 precision pass.)

def test_passes_exclude_check_account_manager_excluded():
    """'Account Manager' contains 'manager' as a whole word — should be excluded."""
    assert passes_exclude_check({**GOOD_JOB, "title": "Account Manager, Software"}, EXCLUDE) is False


def test_passes_exclude_check_performance_not_excluded():
    """'performance' contains 'manager' nowhere — must pass."""
    assert passes_exclude_check({**GOOD_JOB, "title": "Performance Engineer"}, EXCLUDE) is True


# --- matches_skills ---

def test_matches_skills_true():
    assert matches_skills(GOOD_DESCRIPTION, SKILLS) is True


def test_matches_skills_false():
    assert matches_skills(OUT_OF_STACK_DESCRIPTION, SKILLS) is False


def test_matches_skills_case_insensitive():
    assert matches_skills("experience with c# and asp.net required", SKILLS) is True


def test_matches_skills_tsql_only():
    """A JD that mentions only T-SQL must pass — T-SQL is a valid skill match."""
    jd = (
        "The ideal candidate will have strong experience writing complex T-SQL queries, "
        "stored procedures, and performance-tuning database workloads."
    )
    assert matches_skills(jd, SKILLS) is True


def test_matches_skills_dotnet_alias():
    """'dotnet' in a JD must match the '.NET' skill via normalisation."""
    assert matches_skills("Strong dotnet background required.", SKILLS) is True


def test_matches_skills_csharp_alias():
    """'C-Sharp' in a JD must match the 'C#' skill via normalisation."""
    assert matches_skills("We need someone fluent in C-Sharp and WPF.", SKILLS) is True


def test_matches_skills_azure_standalone():
    """'Azure' alone in a JD must match — verifies normalisation didn't break plain words."""
    assert matches_skills("Experience with Azure cloud services required.", SKILLS) is True


def test_matches_skills_csharp_and_azure_combined():
    """Both 'C#' and 'Azure' in the same JD must match after normalisation."""
    jd = (
        "We are looking for a developer with strong C# skills who has worked "
        "extensively on the Azure platform with REST APIs and SQL Server."
    )
    assert matches_skills(jd, SKILLS) is True


def test_matches_skills_off_stack_still_false():
    """A Python/ML-only description must still return False (off-stack drop is correct)."""
    assert matches_skills(OUT_OF_STACK_DESCRIPTION, SKILLS) is False


# ---------------------------------------------------------------------------
# fetch_job_description — monkeypatched (no live API)
# ---------------------------------------------------------------------------

SAMPLE_DETAIL_FILE = Path(__file__).parent / "sample_job_detail.json"


def test_fetch_job_description_returns_plain_text(monkeypatch):
    with SAMPLE_DETAIL_FILE.open(encoding="utf-8") as f:
        detail_data = json.load(f)

    class _FakeResponse:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return detail_data

    monkeypatch.setattr("matcher.requests.get", lambda *a, **kw: _FakeResponse())

    text = fetch_job_description(GOOD_JOB["application_url"])
    assert isinstance(text, str)
    assert len(text) > 50
    assert "<" not in text, "HTML tags should be stripped"


# ---------------------------------------------------------------------------
# find_matching_jobs — end-to-end with all I/O monkeypatched
# ---------------------------------------------------------------------------

CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"


def _make_fake_fetch_jobs(*jobs):
    """Return a drop-in for fetch_jobs: one page of *jobs*, then empty (stops pagination)."""
    def _fake(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        return [] if start > 0 else list(jobs)
    return _fake


def test_find_matching_jobs_keeps_good_role(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    total, matched = find_matching_jobs(CONFIG_PATH)
    assert any(j["title"] == "Senior Software Engineer" for j in matched), (
        "A good Senior Software Engineer with .NET/C# should be in matched"
    )


def test_find_matching_jobs_rejects_intern(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(INTERN_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    assert all(j["id"] != INTERN_JOB["id"] for j in matched), (
        "Intern role must be excluded even if description matches the stack"
    )


def test_find_matching_jobs_rejects_out_of_stack(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(OUT_OF_STACK_JOB))
    monkeypatch.setattr("matcher.fetch_job_description",
                        lambda *a, **kw: OUT_OF_STACK_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    assert all(j["id"] != OUT_OF_STACK_JOB["id"] for j in matched), (
        "A Python/Java-only role must be excluded when none of our skills appear"
    )


def test_find_matching_jobs_deduplicates(monkeypatch):
    """Same job returned by two different keyword searches must only appear once."""
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    total, matched = find_matching_jobs(CONFIG_PATH)
    ids = [j["id"] for j in matched]
    assert len(ids) == len(set(ids)), "Duplicate job IDs found in matched results"


def test_known_candidate_skips_description_fetch(monkeypatch, capsys):
    """Seen IDs are pruned after cheap checks and before network-heavy details."""
    calls = []
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr(
        "matcher.fetch_job_description",
        lambda *a, **kw: calls.append(a) or GOOD_DESCRIPTION,
    )

    total, matched = find_matching_jobs(CONFIG_PATH, known_ids={GOOD_JOB["id"]})

    assert total == 1
    assert matched == []
    assert calls == []
    assert "already-seen candidate" in capsys.readouterr().out


def test_known_non_candidate_does_not_change_total(monkeypatch):
    """Fetched count retains its historical meaning even with early pruning."""
    monkeypatch.setattr(
        "matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB, INTERN_JOB)
    )
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    total, matched = find_matching_jobs(CONFIG_PATH, known_ids={INTERN_JOB["id"]})

    assert total == 2
    assert [job["id"] for job in matched] == [GOOD_JOB["id"]]


def test_find_matching_jobs_reports_total_search_failure(monkeypatch, capsys):
    """Failed searches must not be counted as a healthy empty board."""
    def _flaky_fetch(keyword, location, *, num=20, start=0, sort_by="date", timeout=20):
        raise ValueError("Expecting value: line 1 column 1 (char 0)")

    monkeypatch.setattr("matcher.fetch_jobs", _flaky_fetch)
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    with pytest.raises(RuntimeError, match="Every job search failed"):
        find_matching_jobs(CONFIG_PATH)
    assert "search fetch failed" in capsys.readouterr().out


def test_find_matching_jobs_drops_job_when_description_fetch_fails(monkeypatch):
    """If all fetch attempts for a description fail, the job is skipped.

    Unverifiable jobs were previously kept to avoid missing real roles, but they
    produce noisy [Unverified] alerts that are not actionable.
    """
    def _always_raise(*a, **kw):
        raise RuntimeError("simulated network error")

    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", _always_raise)

    _, matched = find_matching_jobs(CONFIG_PATH)
    assert not any(j["id"] == GOOD_JOB["id"] for j in matched), (
        "A job whose description could not be fetched must be dropped"
    )


def test_matches_skills_csharp_literal(monkeypatch):
    """Literal 'C#' (as it appears in real job descriptions) must match the C# skill."""
    assert matches_skills("Strong C# and ASP.NET experience required.", SKILLS) is True


def test_find_matching_jobs_drops_job_when_description_empty(monkeypatch):
    """An empty description (API body had no text) causes the job to be dropped."""
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: "")

    _, matched = find_matching_jobs(CONFIG_PATH)
    assert not any(j["id"] == GOOD_JOB["id"] for j in matched), (
        "A job with an empty description must be dropped"
    )


def test_find_matching_jobs_retries_after_empty_description(monkeypatch):
    """A transient empty-but-200 response (e.g. a bot-check page swapped in for
    the real one) must be retried, not accepted as final on the first attempt.

    Regression guard: the fetch loop used to `break` out of its retry loop on
    any call that didn't raise, even if the returned description was empty --
    so one bad response silently produced an [Unverified] alert instead of a
    real skill match. See PLAYBOOK.md's Disney [Unverified] investigation.
    """
    calls = {"n": 0}

    def _empty_then_good(*a, **kw):
        calls["n"] += 1
        return "" if calls["n"] == 1 else GOOD_DESCRIPTION

    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", _empty_then_good)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next(j for j in matched if j["id"] == GOOD_JOB["id"])
    assert calls["n"] == 2, "An empty first attempt must trigger a retry"
    assert job["tags"] == [".NET / C#"], (
        "The retry's real description must be used instead of falling back to Unverified"
    )


# ---------------------------------------------------------------------------
# _derive_tags — unit tests
# ---------------------------------------------------------------------------

GROUPS = {
    ".NET / C#": [".NET", "C#"],
    "AI / ML / Python": ["LangChain", "RAGAS"],
}


def test_derive_tags_single_group():
    assert _derive_tags(_normalize_text("Strong C# background required."), GROUPS) == [".NET / C#"]


def test_derive_tags_other_group():
    assert _derive_tags(_normalize_text("Experience with LangChain pipelines."), GROUPS) == ["AI / ML / Python"]


def test_derive_tags_both_groups():
    normed = _normalize_text("C# backend feeding a LangChain pipeline.")
    assert _derive_tags(normed, GROUPS) == [".NET / C#", "AI / ML / Python"]


def test_derive_tags_no_match():
    assert _derive_tags(_normalize_text("Java and Spring Boot only."), GROUPS) == []


# ---------------------------------------------------------------------------
# find_matching_jobs — tags on the matched dict (AI/ML/Python track + hybrid)
# ---------------------------------------------------------------------------

def test_find_matching_jobs_tags_dotnet_job(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: GOOD_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next(j for j in matched if j["id"] == GOOD_JOB["id"])
    assert job["tags"] == [".NET / C#"]


def test_find_matching_jobs_keeps_and_tags_ai_role(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(AI_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: AI_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next((j for j in matched if j["id"] == AI_JOB["id"]), None)
    assert job is not None, "A Machine Learning Engineer role with LangChain/RAG in the JD should match"
    assert job["tags"] == ["AI / ML / Python"]


def test_find_matching_jobs_does_not_mistag_python_role_via_sql_server(monkeypatch):
    """Regression guard for the real Citi false positive (2026-08-31): a
    Python/AI role that merely mentions 'SQL Server' as its database must be
    tagged ONLY AI / ML / Python, never also .NET / C# -- SQL Server is not
    .NET-specific and must not live in the .NET/C# primary_skills group."""
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(PYTHON_JOB_WITH_SQL_SERVER))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: PYTHON_JOB_WITH_SQL_SERVER_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next((j for j in matched if j["id"] == PYTHON_JOB_WITH_SQL_SERVER["id"]), None)
    assert job is not None
    assert job["tags"] == ["AI / ML / Python"], (
        f"SQL Server mention must not add a spurious .NET / C# tag, got {job['tags']}"
    )


def test_find_matching_jobs_keeps_ai_role_with_no_soft_skill_overlap(monkeypatch):
    """Regression guard: a description naming ONLY hard AI tools (LangChain/
    LangGraph/ChromaDB), with no 'Python'/'machine learning'/other soft `skills`
    term and no .NET term, must still match -- `skills` and `primary_skills`
    are independent checks, so every primary_skills term must also live in
    `skills` or this exact case is silently dropped."""
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(AI_ONLY_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: AI_ONLY_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next((j for j in matched if j["id"] == AI_ONLY_JOB["id"]), None)
    assert job is not None, (
        "A role naming only hard AI tools (no soft-skill/.NET overlap) must still match"
    )
    assert job["tags"] == ["AI / ML / Python"]


def test_find_matching_jobs_ignores_ai_term_in_nice_to_have_section(monkeypatch):
    """Regression guard for the real Citi false positive (2026-09-09): a Java/
    Spring Boot role whose ONLY AI/ML mention ("RAG") sits under a "Nice to
    Have" heading must not match at all -- it has no .NET term and no
    genuine primary AI/ML skill, only optional tooling exposure."""
    monkeypatch.setattr(
        "matcher.fetch_jobs", _make_fake_fetch_jobs(JAVA_JOB_WITH_OPTIONAL_RAG_MENTION)
    )
    monkeypatch.setattr(
        "matcher.fetch_job_description",
        lambda *a, **kw: JAVA_JOB_WITH_OPTIONAL_RAG_MENTION_DESCRIPTION,
    )

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next(
        (j for j in matched if j["id"] == JAVA_JOB_WITH_OPTIONAL_RAG_MENTION["id"]), None
    )
    assert job is None, (
        "A Java role naming RAG only under 'Nice to Have' must not match the "
        "AI / ML / Python track"
    )


def test_find_matching_jobs_tags_hybrid_role_with_both_tags(monkeypatch):
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(HYBRID_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", lambda *a, **kw: HYBRID_DESCRIPTION)

    _, matched = find_matching_jobs(CONFIG_PATH)
    job = next((j for j in matched if j["id"] == HYBRID_JOB["id"]), None)
    assert job is not None
    assert job["tags"] == [".NET / C#", "AI / ML / Python"]


def test_find_matching_jobs_drops_unverified_when_description_fetch_fails(monkeypatch):
    """A job whose description fetch always fails must be dropped (not sent as Unverified)."""
    def _always_raise(*a, **kw):
        raise RuntimeError("simulated network error")

    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(GOOD_JOB))
    monkeypatch.setattr("matcher.fetch_job_description", _always_raise)

    _, matched = find_matching_jobs(CONFIG_PATH)
    assert not any(j["id"] == GOOD_JOB["id"] for j in matched)


def test_inline_description_does_not_require_another_request(monkeypatch):
    job = dict(GOOD_JOB, description=GOOD_DESCRIPTION)
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(job))
    def no_request(*args, **kwargs):
        pytest.fail("unexpected detail request")
    monkeypatch.setattr("matcher.fetch_job_description", no_request)
    _, matched = find_matching_jobs(CONFIG_PATH)
    assert matched[0]["tags"] == [".NET / C#"]


def test_sustained_throttling_stops_after_five_retried_jobs(monkeypatch):
    import matcher
    calls = []
    def throttled(url, **kwargs):
        calls.append(url)
        raise matcher.RateLimitError("429 rate limited")
    jobs = [dict(GOOD_JOB, id=str(i)) for i in range(12)]
    monkeypatch.setattr("matcher.fetch_jobs", _make_fake_fetch_jobs(*jobs))
    monkeypatch.setattr("matcher.fetch_job_description", throttled)
    monkeypatch.setattr("matcher.time.sleep", lambda delay: None)
    with pytest.raises(RuntimeError, match="deferring 7"):
        find_matching_jobs(CONFIG_PATH)
    assert len(calls) == 10
    jobs[0]["description"] = GOOD_DESCRIPTION
    _, matched = find_matching_jobs(CONFIG_PATH)
    assert [job["id"] for job in matched] == ["0"]
