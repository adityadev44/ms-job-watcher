import pytest
import requests

import affine_fetcher as affine
from closed_posting import ClosedPosting


@pytest.mark.parametrize("status,body,error", [
    (404, "<h1>This role is no longer open</h1>", ClosedPosting),
    (404, "Not found", affine.RateLimitError),
    (403, "This role is no longer open", affine.RateLimitError),
])
def test_explicit_affine_closure(monkeypatch, status, body, error):
    response = requests.Response()
    response.url = "https://talintel.affineanalytics.ai/careers/" + "a" * 36
    response.status_code = status
    response._content = body.encode()

    def failed(*args):
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise affine.RateLimitError("unavailable") from exc

    monkeypatch.setattr(affine, "get", failed)
    with pytest.raises(error):
        affine.fetch_job_description(response.url)
