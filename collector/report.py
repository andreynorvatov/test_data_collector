"""Render a :class:`Summary` as a rich table, plain text, or JSON."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .models import Run, Summary

MSK = timezone(timedelta(hours=3))

# Concise note shown when the DB records no failures at all.
_NO_ERRORS_NOTE = "ошибки не регистрируются в БД"


def fmt_msk(dt_utc: datetime) -> str:
    return dt_utc.astimezone(MSK).strftime("%Y-%m-%d %H:%M")


def _num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "-"
    if digits == 0:
        return f"{value:,.0f}".replace(",", " ")
    return f"{value:.{digits}f}"


def _metric_rows(summary: Summary) -> list[tuple[str, str]]:
    err = _num(summary.errors, 0)
    if summary.errors == 0:
        err = f"{err} ({_NO_ERRORS_NOTE})"
    return [
        ("samples", _num(summary.samples, 0)),
        ("errors", err),
        ("error rate", f"{summary.error_rate * 100:.2f}%"),
        ("throughput", f"{_num(summary.throughput, 1)} rps"),
        ("avg", f"{_num(summary.avg)} ms"),
        ("min", f"{_num(summary.min)} ms"),
        ("max", f"{_num(summary.max)} ms"),
        ("p90 (≈)", f"{_num(summary.pct90)} ms"),
        ("p95 (≈)", f"{_num(summary.pct95)} ms"),
    ]


def _header(summary: Summary, project: str) -> list[str]:
    if summary.start_utc.date() == summary.end_utc.date():
        period = f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)[11:]}"
    else:
        period = f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)}"
    return [f"Проект: {project}", f"Период: {period} (Мск)", ""]


def render_text(summary: Summary, project: str) -> str:
    """Monospace, ANSI-free rendering ready to paste into Telegram."""
    rows = _metric_rows(summary)
    w = max(len(k) for k, _ in rows)
    lines = _header(summary, project)
    lines.append(f"{'Метрика':<{w}}  Значение")
    lines.append(f"{'-' * w}  {'-' * 12}")
    lines += [f"{k:<{w}}  {v}" for k, v in rows]
    return "\n".join(lines)


def render_table(summary: Summary, project: str) -> str:
    """Rich console table (colour and borders)."""
    from rich.console import Console
    from rich.table import Table

    table = Table(title=f"{project} — {fmt_msk(summary.start_utc)} – "
                        f"{fmt_msk(summary.end_utc)} (Мск)")
    table.add_column("Метрика", style="cyan", no_wrap=True)
    table.add_column("Значение", style="bold")
    for k, v in _metric_rows(summary):
        table.add_row(k, v)

    import io

    buf = io.StringIO()
    Console(file=buf, force_terminal=False, width=100).print(table)
    return buf.getvalue().rstrip("\n")


def render_telegram(text: str) -> str:
    return f"```\n{text}\n```"


def render_json(summary: Summary, project: str) -> str:
    payload = {
        "project": project,
        "period_msk": [fmt_msk(summary.start_utc), fmt_msk(summary.end_utc)],
        "samples": summary.samples,
        "errors": summary.errors,
        "error_rate": summary.error_rate,
        "throughput_rps": summary.throughput,
        "avg_ms": summary.avg,
        "min_ms": summary.min,
        "max_ms": summary.max,
        "p90_ms_approx": summary.pct90,
        "p95_ms_approx": summary.pct95,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_runs(runs: list[Run], project: str) -> str:
    if not runs:
        return f"Нет событий прогонов для «{project}»."
    lines = [f"События прогонов: {project}", ""]
    for r in runs:
        lines.append(f"{fmt_msk(r.time_utc)} (Мск)  {r.station:<14} {r.text}")
    return "\n".join(lines)
