from unittest.mock import Mock
import pytest
from _eightfold_boundaries import IndiaPositions, RateLimitError


@pytest.mark.parametrize("last", [9, 10])
def test_shifted_overlap(monkeypatch, last):
    monkeypatch.setattr("_eightfold_boundaries.time.sleep", lambda _: None)
    def page(ids):
        response = Mock()
        response.json.return_value = dict(data=dict(count=11, positions=[
            dict(id=i, positionUrl=f"/careers/job/{i}") for i in ids]))
        return response
    get = Mock(side_effect=[page(range(10)), page([9]), page([last])])
    board = IndiaPositions()
    rows = board.positions(get, "base", "domain", 10)
    assert get.call_args.kwargs["params"]["start"] == 5
    assert len(rows) == last + 1
    assert bool(board.shortfall) == (last == 9)
    board.jobs = rows
    if last == 9:
        with pytest.raises(RateLimitError):
            board.fetch_jobs("", "", start=10)
