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
    return dt_utc.astimezone(MSK).strftime("%Y-%m-%d %H:%M")


def _count(value: float | None) -> str:
    return "-" if value is None else f"{value:,.0f}".replace(",", " ")


def _sec(value: float | None) -> str:
    """Milliseconds -> seconds string like ``8.20s``."""
    return "-" if value is None else f"{value / 1000:.2f}s"


def _pct(rate: float) -> str:
    return f"{rate * 100:.2f}%"


def _period(summary: Summary) -> str:
    if summary.start_utc.date() == summary.end_utc.date():
        return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)[11:]}"
    return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)}"


def _sections(
    rows: list[tuple[str, Summary]]
) -> list[tuple[str, list[str]]]:
    """Build (heading, lines) blocks, one per metric, worst first."""
    by_err = sorted(rows, key=lambda kv: kv[1].error_rate, reverse=True)
    by_p95 = sorted(rows, key=lambda kv: kv[1].pct95 or -1.0, reverse=True)
    by_count = sorted(rows, key=lambda kv: kv[1].samples, reverse=True)
    return [
        ("Процент ошибок", [f"{n} - {_pct(s.error_rate)}" for n, s in by_err]),
        (
            "Время выполнения запроса - 95 перцентиль, максимальное",
            [f"{n} - {_sec(s.pct95)}, {_sec(s.max)}" for n, s in by_p95],
        ),
        ("Количество запросов", [f"{n} - {_count(s.samples)}" for n, s in by_count]),
    ]


def _totals_line(totals: Summary) -> str:
    note = "" if totals.errors else f" ({_NO_ERRORS_NOTE})"
    return (
        f"Итого: запросов {_count(totals.samples)}, "
        f"ошибок {_count(totals.errors)} ({_pct(totals.error_rate)}){note}"
    )


def render_text(rows: list[tuple[str, Summary]], totals: Summary, project: str) -> str:
    """Monospace, ANSI-free rendering ready to paste into Telegram."""
    lines = [f"Проект: {project}", f"Период: {_period(totals)} (Мск)"]
    for heading, items in _sections(rows):
        lines.append("")
        lines.append(f"{heading}:")
        lines += items
    lines.append("")
    lines.append(_totals_line(totals))
    lines.append("время: секунды; 95 перцентиль — приближение (в БД агрегаты)")
    return "\n".join(lines)


def render_table(rows: list[tuple[str, Summary]], totals: Summary, project: str) -> str:
    """Same sections, rendered with rich colour/bold."""
    import io

    from rich.console import Console

    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False, width=160)
    console.print(f"[bold]{project}[/bold] — {_period(totals)} (Мск)")
    for heading, items in _sections(rows):
        console.print(f"\n[bold]{heading}:[/bold]")
        for line in items:
            console.print(line)
    console.print(f"\n[bold]{_totals_line(totals)}[/bold]")
    console.print("[dim]время: секунды; 95 перцентиль — приближение (в БД агрегаты)[/dim]")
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


def render_json(rows: list[tuple[str, Summary]], totals: Summary, project: str) -> str:
    payload = {
        "project": project,
        "period_msk": [fmt_msk(totals.start_utc), fmt_msk(totals.end_utc)],
        "total": _summary_json(totals),
        "transactions": [{"method": name, **_summary_json(s)} for name, s in rows],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_runs(runs: list[Run], project: str) -> str:
    if not runs:
        return f"Нет событий прогонов для «{project}»."
    lines = [f"События прогонов: {project}", ""]
    for r in runs:
        lines.append(f"{fmt_msk(r.time_utc)} (Мск)  {r.station:<14} {r.text}")
    return "\n".join(lines)
