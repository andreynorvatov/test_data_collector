"""Pure arithmetic turning queried rows into a :class:`Summary`.

No I/O here so the math is easy to reason about and reuse.
"""

from __future__ import annotations

from datetime import datetime

from .models import IntervalPoint, Run, Series, Summary

_NULL = (None, "", "null")


def _num(value) -> float | None:
    if value in _NULL:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def to_points(series: list[Series]) -> list[IntervalPoint]:
    """Extract aggregate rows from summary series."""
    points: list[IntervalPoint] = []
    for s in series:
        idx = {c: i for i, c in enumerate(s.columns)}

        def col(row, name):
            i = idx.get(name)
            return row[i] if i is not None and i < len(row) else None

        for row in s.values:
            points.append(
                IntervalPoint(
                    time=_parse_ts(col(row, "time")),
                    count=_num(col(row, "count")),
                    count_error=_num(col(row, "count_error")),
                    avg=_num(col(row, "avg")),
                    min=_num(col(row, "min")),
                    max=_num(col(row, "max")),
                    pct90=_num(col(row, "pct90")),
                    pct95=_num(col(row, "pct95")),
                    hit=_num(col(row, "hit")),
                )
            )
    return points


def _weighted_mean(points: list[IntervalPoint], field: str, weight: str) -> float | None:
    num = den = 0.0
    for p in points:
        value = getattr(p, field)
        w = getattr(p, weight) or 0.0
        if value is not None and w:
            num += value * w
            den += w
    return num / den if den else None


def error_count(points: list[IntervalPoint]) -> float:
    """Failed samples recorded in ``countError`` (usually 0 in this DB)."""
    return sum(p.count_error or 0.0 for p in points)


def summarize(
    points: list[IntervalPoint],
    start_utc: datetime,
    end_utc: datetime,
    errors: float = 0.0,
) -> Summary:
    """Roll aggregate points into a run-level :class:`Summary`.

    ``errors`` is supplied by the caller (from the ``statut='ko'`` query);
    ``avg``/``pct`` are count-weighted because averaging interval averages
    is wrong.
    """
    samples = sum(p.count or 0.0 for p in points)
    duration = (end_utc - start_utc).total_seconds()
    throughput = samples / duration if duration > 0 else 0.0
    mins = [p.min for p in points if p.min is not None]
    maxs = [p.max for p in points if p.max is not None]
    return Summary(
        samples=samples,
        errors=errors,
        error_rate=(errors / samples) if samples else 0.0,
        throughput=throughput,
        avg=_weighted_mean(points, "avg", "count"),
        min=min(mins) if mins else None,
        max=max(maxs) if maxs else None,
        pct90=_weighted_mean(points, "pct90", "count"),
        pct95=_weighted_mean(points, "pct95", "count"),
        start_utc=start_utc,
        end_utc=end_utc,
    )


def points_by_tag(series: list[Series], tag: str) -> dict[str, list[IntervalPoint]]:
    """Bucket aggregate rows by a tag value (e.g. ``transaction``)."""
    groups: dict[str, list[IntervalPoint]] = {}
    for s in series:
        name = s.tags.get(tag)
        if name is None:
            continue
        groups.setdefault(name, []).extend(to_points([s]))
    return groups


def error_totals_by_tag(series: list[Series], tag: str) -> dict[str, float]:
    """Sum ``count`` per tag value (used for the ``statut='ko'`` series)."""
    totals: dict[str, float] = {}
    for s in series:
        name = s.tags.get(tag)
        if name is None:
            continue
        totals[name] = totals.get(name, 0.0) + sum(
            p.count or 0.0 for p in to_points([s])
        )
    return totals


def error_key_by_transaction(
    series: list[Series], tag_keys: list[str], sep: str = " - "
) -> dict[str, dict[str, float]]:
    """Map transaction -> {combined-tag key: count} for an error-breakdown series."""
    out: dict[str, dict[str, float]] = {}
    for s in series:
        tx = s.tags.get("transaction")
        if tx is None:
            continue
        key = sep.join(s.tags.get(k, "") for k in tag_keys)
        total = sum(p.count or 0.0 for p in to_points([s]))
        bucket = out.setdefault(tx, {})
        bucket[key] = bucket.get(key, 0.0) + total
    return out


def error_codes_by_transaction(
    series: list[Series], tag: str = "responseCode"
) -> dict[str, dict[str, float]]:
    """Map transaction -> {tag value: count} from an error-breakdown series."""
    return error_key_by_transaction(series, [tag])


def to_runs(series: list[Series]) -> list[Run]:
    """Map ``events`` series rows into :class:`Run` objects."""
    runs: list[Run] = []
    for s in series:
        idx = {c: i for i, c in enumerate(s.columns)}
        for row in s.values:
            t = _parse_ts(row[idx["time"]]) if "time" in idx else None
            if t is None:
                continue
            runs.append(
                Run(
                    time_utc=t,
                    text=str(row[idx["text"]]) if "text" in idx else "",
                    station=str(row[idx["station"]]) if "station" in idx else "",
                )
            )
    return runs
