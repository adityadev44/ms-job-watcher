import servicenow_fetcher as snow


def test_jobposting_ignores_other_schema_and_attribute_order():
    html = """
    <script type="application/ld+json">{"@type":"Organization","description":"wrong"}</script>
    <script type="application/ld+json" id="js-job-posting">
      {"@type":"JobPosting","description":"<b>C#</b> developer","datePosted":"2026-12-01"}
    </script>"""
    assert snow._parse_detail(html) == ("C# developer", "2026-12-01")


def test_rendered_role_excludes_related_cards():
    html = """
    <body class="js-template-job"><main>
    <script type="application/ld+json">malformed</script>
    <article class="cms-content"><h3>The role</h3><p>Engineer</p></article>
    <aside>Related .NET jobs</aside></main></body>"""
    assert snow._parse_detail(html) == ("The role Engineer", "")
    assert snow._parse_detail("<main>Please wait</main>") == ("", "")


def test_incomplete_listing_is_not_silently_accepted(monkeypatch):
    from unittest.mock import Mock
    import pytest

    page = Mock()
    page.goto.return_value.status = 200
    page.locator.return_value.inner_text.return_value = "Displaying 1 to 1 of 2 matching jobs"
    page.content.return_value = """
    <div class="card card-job"><a class="js-view-job" href="/jobs/1/">Engineer</a>
    <div class="js-job" data-id="1"></div></div>"""
    monkeypatch.setattr(snow, "_new_page", lambda: page)
    with pytest.raises(snow.RateLimitError, match="1 of 2"):
        snow._scrape_all_india_jobs()
    page.close.assert_called_once()
