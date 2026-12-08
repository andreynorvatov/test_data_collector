"""Command-line entry point for the collector."""

from __future__ import annotations

import argparse
import sys

from . import report
from .aggregate import summarize, to_points, to_runs
from .influx_client import InfluxClient, InfluxError
from .queries import errors_query, runs_query, summary_query
from .timeparse import parse_time

DEFAULT_HOST = "10.19.108.199:8086"
DEFAULT_DB = "jmeter_data"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="collector",
        description="Собрать и показать метрики нагрузочного теста JMeter из InfluxDB.",
    )
    p.add_argument("project_name", help="имя проекта (измерение в Influx)")
    p.add_argument("--from", dest="start", required=True, metavar="ВРЕМЯ",
                   help="начало интервала, Мск (YYYY-MM-DD[ HH:MM[:SS]])")
    p.add_argument("--to", dest="end", required=True, metavar="ВРЕМЯ",
                   help="конец интервала, Мск")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--transaction", default=None,
                   help="ограничить одной транзакцией (по умолчанию все)")
    p.add_argument("--station", default=None, help="ограничить одним jmeterpod")
    p.add_argument("--list-runs", action="store_true",
                   help="показать события прогонов (Test started/ended) и выйти")
    p.add_argument("--format", choices=["table", "text", "json"], default="table")
    p.add_argument("--telegram", action="store_true",
                   help="обернуть текстовый вывод в ``` для Telegram")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        start = parse_time(args.start)
        end = parse_time(args.end)
    except ValueError as exc:
        print(f"Ошибка времени: {exc}", file=sys.stderr)
        return 2
    if start >= end:
        print("Ошибка: --from должно быть раньше --to", file=sys.stderr)
        return 2

    client = InfluxClient(args.host, args.db)

    try:
        if args.list_runs:
            runs = to_runs(client.query(runs_query(args.project_name)))
            print(report.render_runs(runs, args.project_name))
            return 0

        points = to_points(
            client.query(
                summary_query(args.project_name, start, end, args.transaction, args.station)
            )
        )
        if not points or not any((p.count or 0) for p in points):
            print(
                f"Нет данных для «{args.project_name}» за "
                f"{report.fmt_msk(start)}–{report.fmt_msk(end)} Мск",
                file=sys.stderr,
            )
            return 1

        errors = sum(
            p.count or 0.0
            for p in to_points(
                client.query(
                    errors_query(
                        args.project_name, start, end, args.transaction, args.station
                    )
                )
            )
        )
        summary = summarize(points, start, end, errors=errors)
    except InfluxError as exc:
        print(f"Ошибка Influx: {exc}", file=sys.stderr)
        return 2

    text = report.render_text(summary, args.project_name)
    if args.format == "json":
        print(report.render_json(summary, args.project_name))
    elif args.format == "text" or args.telegram:
        print(report.render_telegram(text) if args.telegram else text)
    else:
        print(report.render_table(summary, args.project_name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
