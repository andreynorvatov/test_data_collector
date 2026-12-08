"""Builders for the InfluxQL statements the collector issues."""

from __future__ import annotations

from datetime import datetime, timezone


def quote_ident(value: str) -> str:
    """Double-quote an identifier (measurement/field), escaping quotes."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def quote_str(value: str) -> str:
    """Single-quote a string *value* (tag value), escaping quotes."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def summary_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
) -> str:
    """Aggregate query for the run totals.

    Totals come from the ``transaction='all'`` pseudo-aggregate with
    ``statut='all'``; passing ``transaction`` narrows to one transaction.
    """
    tx = transaction if transaction is not None else "all"
    parts = [
        'SELECT sum(count) AS count, sum("countError") AS count_error,',
        'sum("hit") AS hit, mean("avg") AS avg, min("min") AS min,',
        'max("max") AS max, mean("pct90.0") AS pct90, mean("pct95.0") AS pct95',
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        f"AND transaction = {quote_str(tx)} AND statut = 'all'",
    ]
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    return " ".join(parts)


def errors_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
) -> str:
    """Count of failed samples (``statut='ko'``)."""
    parts = [
        "SELECT sum(count) AS count",
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        "AND statut = 'ko'",
    ]
    if transaction is not None:
        parts.append(f"AND transaction = {quote_str(transaction)}")
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    return " ".join(parts)


def runs_query(measurement: str) -> str:
    """JMeter lifecycle events for an application."""
    return (
        "SELECT text, station FROM events "
        f"WHERE application = {quote_str(measurement)} ORDER BY time ASC"
    )
