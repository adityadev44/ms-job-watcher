from unittest.mock import Mock

import pytest

import ing_fetcher as ing


@pytest.mark.parametrize("name,total,filtered,expected", [
    ("Japan", 5, "", True), ("India", 5, "", False),
    ("Japan", 6, "", False), ("Japan", 5, "sql", False),
])
def test_global_country_coverage(monkeypatch, name, total, filtered, expected):
    response = Mock(url="https://careers.ing.com/en/search-jobs", content=f"""
        <section id="search-results" data-keywords="{filtered}" data-location=""
                 data-active-facet-id="0" data-facet-type="0" data-total-job-results="{total}">
          <div id="search-results-list"><a href="/en/job/tokyo/example"></a></div>
        </section>
        <input id="country-filter-0" data-id="1" data-display="Belgium" data-count="2">
        <input id="country-filter-1" data-id="2" data-display="{name}" data-count="3">
    """)
    monkeypatch.setattr(ing.requests, "get", Mock(return_value=response))
    ing._corporate_excludes_india.cache_clear()
    try:
        assert ing._corporate_excludes_india(10) is expected
    finally:
        ing._corporate_excludes_india.cache_clear()
