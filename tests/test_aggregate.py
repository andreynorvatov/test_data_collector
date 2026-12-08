from datetime import datetime, timezone

from collector.aggregate import summarize, to_points
from collector.models import Series

START = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
END = datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc)


def _series():
    return Series(
        name="m",
        tags={},
        columns=["count", "avg", "min", "max", "pct95", "count_error", "hit"],
        values=[
            [100, 10.0, 1.0, 50.0, 40.0, 0, 100],
            [300, 20.0, 2.0, 60.0, 80.0, 0, 300],
        ],
    )


def test_count_weighted_average_and_bounds():
    summary = summarize(to_points([_series()]), START, END)
    assert summary.samples == 400
    assert abs(summary.avg - (100 * 10 + 300 * 20) / 400) < 1e-9  # 17.5
    assert summary.min == 1.0
    assert summary.max == 60.0
    assert abs(summary.throughput - 400 / 3600) < 1e-9


def test_errors_and_rate():
    summary = summarize(to_points([_series()]), START, END, errors=40)
    assert summary.errors == 40
    assert abs(summary.error_rate - 0.1) < 1e-9


def test_empty_and_zero_duration_do_not_crash():
    summary = summarize([], START, START)
    assert summary.samples == 0
    assert summary.throughput == 0.0
    assert summary.error_rate == 0.0
    assert summary.avg is None
