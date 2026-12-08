import pytest

from collector.timeparse import parse_time


def test_space_separator_msk_to_utc():
    assert parse_time("2026-11-18 09:00").isoformat() == "2026-11-18T06:00:00+00:00"


def test_date_only_is_midnight_msk():
    assert parse_time("2026-11-18").isoformat() == "2026-11-17T21:00:00+00:00"


def test_t_separator_with_seconds():
    assert parse_time("2026-11-18T09:00:30").isoformat() == "2026-11-18T06:00:30+00:00"


def test_unparsable_raises():
    with pytest.raises(ValueError):
        parse_time("not-a-date")
