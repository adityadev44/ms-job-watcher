from types import SimpleNamespace
from retry_delay import retry_delay


def test_retry_after_is_a_minimum_and_excessive_delay_defers():
    for hint, expected in [("3", 10), ("60", 60), ("120", None), ("bad", 10)]:
        assert retry_delay(SimpleNamespace(headers={"Retry-After": hint}), 0) == expected
