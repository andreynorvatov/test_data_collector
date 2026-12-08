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


def auto_interval(start_utc: datetime, end_utc: datetime) -> str:
    """Pick a time-bucket matching Grafana's dashboard (~30s for short runs).

    Grafana aggregates the ``pct95.0`` field into buckets and shows the mean
    and the bucket-max; bucket size drives the numbers, so keep it close to
    Grafana's ``$__interval``. Override with ``--interval``.
    """
    seconds = (end_utc - start_utc).total_seconds()
    if seconds <= 3 * 3600:
        return "30s"
    if seconds <= 48 * 3600:
        return "5m"
    if seconds <= 14 * 86400:
        return "1h"
    return "6h"


def per_transaction_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
    interval: str = "1m",
    statut: str = "all",
) -> str:
    """Aggregate query broken down by JMeter transaction (method).

    ``statut='all'`` frames every sample; ``statut='ok'`` keeps only
    successful samples. Rows are grouped into time buckets so the caller can
    count-weight ``avg``/percentiles per transaction across buckets. A single
    collapsed row would make the weighting degenerate to a plain mean.
    """
    parts = [
        'SELECT sum(count) AS count, min("min") AS min, max("max") AS max,',
        'mean("avg") AS avg, mean("pct90.0") AS pct90, mean("pct95.0") AS pct95',
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        f"AND statut = {quote_str(statut)} AND transaction != 'all'",
    ]
    if transaction is not None:
        parts.append(f"AND transaction = {quote_str(transaction)}")
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    parts.append(f"GROUP BY time({interval}), transaction")
    return " ".join(parts)


def time_metrics_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
    interval: str = "30s",
) -> str:
    """Mean 95th-percentile per method, successful samples only.

    Bucketed by ``interval`` so the caller can show both the mean and the
    bucket-maximum -- the two figures Grafana's dashboard renders.
    """
    parts = [
        'SELECT mean("pct95.0") AS pct95',
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        "AND statut = 'ok' AND transaction != 'all'",
    ]
    if transaction is not None:
        parts.append(f"AND transaction = {quote_str(transaction)}")
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    parts.append(f"GROUP BY time({interval}), transaction")
    return " ".join(parts)


def scenario_ops_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    station: str | None = None,
    bucket: str = "10s",
) -> str:
    """Per-bucket scenario count for TCS transactions (Transaction Controllers).

    Mirrors Grafana's ``SELECT sum("count") / 10 ... GROUP BY time(10s)``:
    successful + failed (``statut='all'``), TCS only, one row per time bucket.
    """
    parts = [
        'SELECT sum("count") AS count',
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        "AND statut = 'all' AND transaction != 'all' AND transaction =~ /^TCS.*/",
    ]
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    parts.append(f"GROUP BY time({bucket}) fill(null)")
    return " ".join(parts)


def error_codes_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
    tag: str = "responseCode",
) -> str:
    """Failed-sample counts per transaction AND a tag (code or message).

    Error rows carry ``statut=''`` with a populated ``responseCode`` tag
    (the ``statut='ko'`` rows leave it empty). Grouping by both tags yields
    both the per-method error total and its breakdown by ``tag``.
    """
    parts = [
        "SELECT sum(count) AS count",
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        f"AND statut = '' AND {quote_ident(tag)} != ''",
    ]
    if transaction is not None:
        parts.append(f"AND transaction = {quote_str(transaction)}")
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    parts.append(f"GROUP BY transaction, {quote_ident(tag)}")
    return " ".join(parts)


def error_messages_query(
    measurement: str,
    start_utc: datetime,
    end_utc: datetime,
    transaction: str | None = None,
    station: str | None = None,
) -> str:
    """Failed-sample counts per transaction, response code AND message.

    Pairs each status code with its ``responseMessage`` text so the report can
    show ``<code> - <message>`` for each method.
    """
    parts = [
        "SELECT sum(count) AS count",
        f"FROM {quote_ident(measurement)}",
        f"WHERE time >= '{_iso_utc(start_utc)}' AND time <= '{_iso_utc(end_utc)}'",
        "AND statut = '' AND responseMessage != ''",
    ]
    if transaction is not None:
        parts.append(f"AND transaction = {quote_str(transaction)}")
    if station is not None:
        parts.append(f"AND station = {quote_str(station)}")
    parts.append("GROUP BY transaction, responseCode, responseMessage")
    return " ".join(parts)


def runs_query(measurement: str) -> str:
    """JMeter lifecycle events for an application."""
    return (
        "SELECT text, station FROM events "
        f"WHERE application = {quote_str(measurement)} ORDER BY time ASC"
    )
