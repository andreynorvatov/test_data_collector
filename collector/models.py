"""Plain data structures shared across the collector."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Series:
    """One InfluxQL result series (columns + rows)."""

    name: str
    tags: dict[str, str]
    columns: list[str]
    values: list[list]


@dataclass
class IntervalPoint:
    """A single aggregate row for the queried range."""

    time: datetime | None
    count: float | None
    count_error: float | None
    avg: float | None
    min: float | None
    max: float | None
    pct90: float | None
    pct95: float | None
    hit: float | None


@dataclass
class Summary:
    """Run-level summary shown to the user."""

    samples: float
    errors: float
    error_rate: float
    throughput: float
    avg: float | None
    min: float | None
    max: float | None
    pct90: float | None
    pct95: float | None
    start_utc: datetime
    end_utc: datetime


@dataclass
class Run:
    """A JMeter lifecycle event (test started / ended)."""

    time_utc: datetime
    text: str
    station: str
