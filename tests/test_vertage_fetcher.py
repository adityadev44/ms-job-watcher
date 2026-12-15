from src import vertage_fetcher


def test_structured_country_excludes_indiana_and_preserves_india_city_and_jd():
    jobs, descriptions = vertage_fetcher._parse([
        {
            "status": "published", "city": "Indianapolis", "country_code": "US",
        },
        {
            "status": "published", "country_code": "US",
            "locations": [{"country_code": "IN", "city": "Hyderabad", "state": "Telangana"}],
            "id": 12, "title": "Software Engineer",
            "careers_url": "https://vertage.recruitee.com/o/software-engineer",
            "published_at": "2026-12-14 18:28:41 UTC",
            "updated_at": "2026-12-15 10:00:00 UTC",
            "description": "<p>Build APIs.</p>", "requirements": "<p>Use C#.</p>",
        },
    ])
    [job] = jobs
    assert job["location"] == "Hyderabad, Telangana, India"
    assert job["posting_date"] == "2026-12-14"
    assert descriptions[job["application_url"]] == ("Build APIs. Use C#.", "2026-12-14")
