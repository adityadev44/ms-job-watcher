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


def test_overlap_recovers_missing_position_after_boundary(monkeypatch):
    monkeypatch.setattr("_eightfold_boundaries.time.sleep", lambda _: None)
    def page(ids):
        response = Mock()
        response.json.return_value = dict(data=dict(count=20, positions=[
            dict(id=i, positionUrl=f"/careers/job/{i}") for i in ids]))
        return response
    get = Mock(side_effect=[page(range(10)), page(range(9,19)), page(range(5,15)), page(range(15,20))])
    board = IndiaPositions()
    assert len(board.positions(get, "base", "domain", 10)) == 20
    assert not board.shortfall


@pytest.mark.parametrize("last", [2, 3])
def test_skf_requires_unique_inventory(monkeypatch, last):
    import skf_fetcher as skf
    def page(ids):
        rows = ''.join(f'<tr class="data-row"><td><a class="jobTitle-link" href="/job/test/{i}/">Engineer</a></td>'
                       '<td class="colLocation">Delhi, IN</td><td class="colDate">12 Dec 2026</td></tr>' for i in ids)
        return Mock(text=f'<span class="paginationLabel">1 of 3</span><table>{rows}</table>')
    monkeypatch.setattr(skf, "get", Mock(side_effect=[page([1,2]), page([2]), page([last])]))
    if last == 2:
        with pytest.raises(RateLimitError):
            skf.SKFBoard().load(10)
    else:
        assert len(skf.SKFBoard().load(10)) == 3
