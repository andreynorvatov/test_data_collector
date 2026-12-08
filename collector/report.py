"""Render per-transaction summaries as a rich table, plain text, or JSON."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .models import Run, Summary

MSK = timezone(timedelta(hours=3))

_NAME_W = 38
_NO_ERRORS_NOTE = "ошибки не регистрируются в БД"
_RULE = (
    f"{'-' * _NAME_W} {'-' * 9} {'-' * 7} {'-' * 7} "
    f"{'-' * 9} {'-' * 9} {'-' * 9} {'-' * 10}"
)


def fmt_msk(dt_utc: datetime) -> str:
    return dt_utc.astimezone(MSK).strftime("%Y-%m-%d %H:%M")


def _int(value: float | None) -> str:
    return "-" if value is None else f"{value:,.0f}".replace(",", " ")


def _ms(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def _pct(rate: float) -> str:
    return f"{rate * 100:.2f}%"


def _clip(name: str, width: int = _NAME_W) -> str:
    return name if len(name) <= width else name[: width - 1] + "…"


def _period(summary: Summary) -> str:
    if summary.start_utc.date() == summary.end_utc.date():
        return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)[11:]}"
    return f"{fmt_msk(summary.start_utc)} – {fmt_msk(summary.end_utc)}"


def _data_row(name: str, s: Summary, pad: str = "") -> str:
    return (
        f"{pad}{_clip(name):<{_NAME_W}} {_int(s.samples):>9} {_int(s.errors):>7} "
        f"{_pct(s.error_rate):>7} {_ms(s.avg):>9} {_ms(s.min):>9} "
        f"{_ms(s.max):>9} {_ms(s.pct95):>10}"
    )


def render_text(rows: list[tuple[str, Summary]], totals: Summary, project: str) -> str:
    """Monospace, ANSI-free rendering ready to paste into Telegram."""
    lines = [
        f"Проект: {project}",
        f"Период: {_period(totals)} (Мск)",
        "",
        f"{'Метод':<{_NAME_W}} {'samples':>9} {'errors':>7} {'err%':>7} "
        f"{'avg':>9} {'min':>9} {'max':>9} {'p95≈':>10}",
        _RULE,
    ]
    lines += [_data_row(name, s) for name, s in rows]
    lines.append(_RULE)
    lines.append(_data_row("ВСЕГО", totals))
    lines.append("")
    note = "" if totals.errors else f"  ({_NO_ERRORS_NOTE})"
    lines.append(f"throughput {_ms(totals.throughput)} rps{note}")
    lines.append("p95≈ — приближение (в БД агрегаты, не сырые сэмплы)")
    return "\n".join(lines)


def render_table(rows: list[tuple[str, Summary]], totals: Summary, project: str) -> str:
    """Rich console table (colour and borders)."""
    import io

    from rich.console import Console
    from rich.table import Table

    table = Table(title=f"{project} — {_period(totals)} (Мск)")
    table.add_column("Метод", style="cyan", no_wrap=True)
    for col in ("samples", "errors", "err%"):
        table.add_column(col, justify="right")
    for col in ("avg ms", "min ms", "max ms", "p95≈ ms"):
        table.add_column(col, justify="right")

    for name, s in rows:
        table.add_row(
            name, _int(s.samples), _int(s.errors), _pct(s.error_rate),
            _ms(s.avg), _ms(s.min), _ms(s.max), _ms(s.pct95),
        )
    table.add_row(
        "[bold]ВСЕГО[/bold]",
        f"[bold]{_int(totals.samples)}[/bold]",
        f"[bold]{_int(totals.errors)}[/bold]",
        f"[bold]{_pct(totals.error_rate)}[/bold]",
        f"[bold]{_ms(totals.avg)}[/bold]",
        f"[bold]{_ms(totals.min)}[/bold]",
        f"[bold]{_ms(totals.max)}[/bold]",
        f"[bold]{_ms(totals.pct95)}[/bold]",
    )

    buf = io.StringIO()
    Console(file=buf, force_terminal=False, width=160).print(table)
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
