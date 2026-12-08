import pytest

from collector.timeparse import last_window, parse_last, parse_time


def test_space_separator_msk_to_utc():
    assert parse_time("2026-11-18 09:00").isoformat() == "2026-11-18T06:00:00+00:00"


def test_date_only_is_midnight_msk():
    assert parse_time("2026-11-18").isoformat() == "2026-11-17T21:00:00+00:00"


def test_t_separator_with_seconds():
    assert parse_time("2026-11-18T09:00:30").isoformat() == "2026-11-18T06:00:30+00:00"


def test_unparsable_raises():
    with pytest.raises(ValueError):
        parse_time("not-a-date")


def test_parse_last_bare_number_is_minutes():
    assert parse_last("10").total_seconds() == 600


@pytest.mark.parametrize(
    "spec,seconds",
    [("5m", 300), ("30s", 30), ("2h", 7200), ("1d", 86400)],
)
def test_parse_last_units(spec, seconds):
    assert parse_last(spec).total_seconds() == seconds


def test_parse_last_invalid_raises():
    with pytest.raises(ValueError):
        parse_last("abc")


def test_last_window_ends_now():
    from datetime import datetime, timedelta, timezone

    now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    start, end = last_window("10", now)
    assert end == now
    assert end - start == timedelta(minutes=10)
