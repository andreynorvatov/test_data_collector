"""Render per-transaction summaries as metric sections, rich, or JSON.

The default layout groups methods under a metric heading:

    Процент ошибок:
    <method> - 12.34%
    ...
    Время выполнения запроса - 95 перцентиль, максимальное:
    <method> - 8.20s, 12.03s
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .models import Run, Summary

MSK = timezone(timedelta(hours=3))

_NO_ERRORS_NOTE = "ошибки не регистрируются в БД"


def fmt_msk(dt_utc: datetime) -> str:
    return dt_utc.astimezone(MSK).strftime("%d.%m.%Y %H:%M")


def _count(value: float | None) -> str:
    return "-" if value is None else f"{value:,.0f}".replace(",", " ")


def _sec(value: float | None) -> str:
    """Milliseconds -> seconds string like ``8.20s``."""
    return "-" if value is None else f"{value / 1000:.2f}s"


def _pct(rate: float) -> str:
    return f"{rate * 100:.2f}%"


_METHOD_MAP = (
    ("<_", "GET "),
    (">_", "POST "),
    ("*_", "DELETE "),
    ("^_", "PUT "),
    ("OPTIONS_", "OPTIONS "),
)


def _pretty(name: str) -> str:
    """Turn JMeter method markers into verbs: ``REPORT <_/x`` -> ``REPORT GET /x``."""
    for token, word in _METHOD_MAP:
        name = name.replace(token, word)
    return name


def _period(summary: Summary) -> str:
    minutes = (summary.end_utc - summary.start_utc).total_seconds() / 60.0
    span = f"{minutes:g} мин"
    if summary.start_utc.date() == summary.end_utc.date():
        return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)[11:]} (Мск), {span}"
    return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)} (Мск), {span}"


def _error_rows(rows: list[tuple[str, Summary]]) -> list[tuple[str, Summary]]:
    err_rows = [(n, s) for n, s in rows if s.errors > 0]
    err_rows.sort(key=lambda kv: kv[1].errors, reverse=True)
    return err_rows


def _error_summary_lines(rows: list[tuple[str, Summary]]) -> list[str]:
    err_rows = _error_rows(rows)
    err_rows.sort(key=lambda kv: kv[1].error_rate, reverse=True)
    return [
        f"{_pretty(n)} - {_count(s.errors)} ({_pct(s.error_rate)})" for n, s in err_rows
    ]


_CODE_BLOCK_EXCLUDE_PREFIXES = ("TCS",)


def _breakdown_lines(
    rows: list[tuple[str, Summary]],
    breakdown: dict[str, dict[str, float]],
) -> list[str]:
    """Render ``<key> - <method> - <count> (<share of method errors>)`` lines.

    TCS transaction-controller rows are skipped: their tag values are aggregate
    summaries ("Number of samples in transaction ..."), not real HTTP codes.
    """
    lines = []
    for name, s in _error_rows(rows):
        if name.startswith(_CODE_BLOCK_EXCLUDE_PREFIXES):
            continue
        values = breakdown.get(name, {})
        for key, value in sorted(values.items(), key=lambda x: -x[1]):
            share = (value / s.errors * 100.0) if s.errors else 0.0
            lines.append(f"{key} - {_pretty(name)} - {_count(value)} ({share:.2f}%)")
    return lines


def _sections(
    rows: list[tuple[str, Summary]],
    err_codes: dict[str, dict[str, float]] | None = None,
    ok_rows: list[tuple[str, Summary]] | None = None,
    ops_line: str | None = None,
    err_messages: dict[str, dict[str, float]] | None = None,
) -> list[tuple[str, list[str]]]:
    """Build (heading, lines) blocks, one per metric, worst first.

    The time block uses ``ok_rows`` (successful requests only) when given.
    ``ops_line`` is the pre-rendered scenario-intensity line, when available.
    """
    err_codes = err_codes or {}
    err_messages = err_messages or {}
    time_rows = ok_rows if ok_rows is not None else rows
    by_p95 = sorted(time_rows, key=lambda kv: kv[1].pct95 or -1.0, reverse=True)
    by_count = sorted(rows, key=lambda kv: kv[1].samples, reverse=True)
    blocks: list[tuple[str, list[str]]] = []
    if ops_line is not None:
        blocks.append(("Средняя интенсивность сценария (OPS)", [ops_line]))
    blocks += [
        ("Процент ошибок", _error_summary_lines(rows)),
        ("Процент ошибок по кодам ответа", _breakdown_lines(rows, err_codes)),
        (
            "Процент ошибок по кодам ответа с responseMessage",
            _breakdown_lines(rows, err_messages),
        ),
        (
            "Время выполнения успешных запросов (95%), ср.знач, макс",
            [f"{_pretty(n)} - {_sec(s.pct95)}, {_sec(s.max)}" for n, s in by_p95],
        ),
        (
            "Количество запросов",
            [f"{_pretty(n)} - {_count(s.samples)}" for n, s in by_count],
        ),
    ]
    return blocks


def render_text(
    rows: list[tuple[str, Summary]],
    totals: Summary,
    project: str,
    err_codes: dict[str, dict[str, float]] | None = None,
    ok_rows: list[tuple[str, Summary]] | None = None,
    ops_line: str | None = None,
    err_messages: dict[str, dict[str, float]] | None = None,
) -> str:
    """Monospace, ANSI-free rendering ready to paste into Telegram."""
    lines = [f"Проект: {project}", f"Период: {_period(totals)}"]
    for heading, items in _sections(rows, err_codes, ok_rows, ops_line, err_messages):
        lines.append("")
        lines.append(f"{heading}:")
        lines += items
    return "\n".join(lines)


def render_table(
    rows: list[tuple[str, Summary]],
    totals: Summary,
    project: str,
    err_codes: dict[str, dict[str, float]] | None = None,
    ok_rows: list[tuple[str, Summary]] | None = None,
    ops_line: str | None = None,
    err_messages: dict[str, dict[str, float]] | None = None,
) -> str:
    """Same sections, rendered with rich colour/bold."""
    import io

    from rich.console import Console

    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False, width=160)
    console.print(f"[bold]{project}[/bold] — {_period(totals)}")
    for heading, items in _sections(rows, err_codes, ok_rows, ops_line, err_messages):
        console.print(f"\n[bold]{heading}:[/bold]")
        for line in items:
            console.print(line)
    return buf.getvalue().rstrip("\n")


def render_telegram(text: str) -> str:
    return f"```\n{text}\n```"


def _summary_json(s: Summary) -> dict:
    return {
        "samples": s.samples,
        "errors": s.errors,
        "error_rate": s.error_rate,
        "throughput_rps": s.throughput,
        "avg_ms": s.avg,
        "min_ms": s.min,
        "max_ms": s.max,
        "p90_ms_approx": s.pct90,
        "p95_ms_approx": s.pct95,
    }


def render_json(
    rows: list[tuple[str, Summary]],
    totals: Summary,
    project: str,
    ops: float | None = None,
    ops_min: float | None = None,
    ops_max: float | None = None,
) -> str:
    payload = {
        "project": project,
        "period_msk": [fmt_msk(totals.start_utc), fmt_msk(totals.end_utc)],
        "ops": ops,
        "ops_min": ops_min,
        "ops_max": ops_max,
        "total": _summary_json(totals),
        "transactions": [
            {"method": _pretty(name), **_summary_json(s)} for name, s in rows
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_runs(runs: list[Run], project: str) -> str:
    if not runs:
        return f"Нет событий прогонов для «{project}»."
    lines = [f"События прогонов: {project}", ""]
    for r in runs:
        lines.append(f"{fmt_msk(r.time_utc)} (Мск)  {r.station:<14} {r.text}")
    return "\n".join(lines)
