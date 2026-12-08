"""Command-line entry point for the collector."""

from __future__ import annotations

import argparse
import sys

from . import report
from .aggregate import (
    error_totals_by_tag,
    points_by_tag,
    summarize,
    to_runs,
)
from .influx_client import InfluxClient, InfluxError
from .queries import (
    auto_interval,
    errors_by_transaction_query,
    per_transaction_query,
    runs_query,
)
from .timeparse import parse_time

DEFAULT_HOST = "10.19.108.199:8086"
DEFAULT_DB = "jmeter_data"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="collector",
        description="Показать метрики нагрузочного теста JMeter из InfluxDB "
                    "в разбивке по методам (транзакциям).",
    )
    p.add_argument("project_name", help="имя проекта (измерение в Influx)")
    p.add_argument("--from", dest="start", required=False, metavar="ВРЕМЯ",
                   help="начало интервала, Мск (YYYY-MM-DD[ HH:MM[:SS]])")
    p.add_argument("--to", dest="end", required=False, metavar="ВРЕМЯ",
                   help="конец интервала, Мск")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--transaction", default=None,
                   help="оставить только один метод (по умолчанию все)")
    p.add_argument("--station", default=None, help="ограничить одним jmeterpod")
    p.add_argument("--interval", default=None,
                   help="бакет группировки для avg/p95 (напр. 1m, 5m, 1h); по умолчанию автоматически")
    p.add_argument("--list-runs", action="store_true",
                   help="показать события прогонов (Test started/ended) и выйти")
    p.add_argument("--format", choices=["table", "text", "json"], default="table")
    p.add_argument("--telegram", action="store_true",
                   help="обернуть текстовый вывод в ``` для Telegram")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    client = InfluxClient(args.host, args.db)

    if args.list_runs:
        try:
            runs = to_runs(client.query(runs_query(args.project_name)))
        except InfluxError as exc:
            print(f"Ошибка Influx: {exc}", file=sys.stderr)
            return 2
        print(report.render_runs(runs, args.project_name))
        return 0

    if not args.start or not args.end:
        print("Ошибка: укажите --from и --to (или --list-runs)", file=sys.stderr)
        return 2
    try:
        start = parse_time(args.start)
        end = parse_time(args.end)
    except ValueError as exc:
        print(f"Ошибка времени: {exc}", file=sys.stderr)
        return 2
    if start >= end:
        print("Ошибка: --from должно быть раньше --to", file=sys.stderr)
        return 2

    interval = args.interval or auto_interval(start, end)

    try:
        groups = points_by_tag(
            client.query(
                per_transaction_query(
                    args.project_name, start, end, args.transaction, args.station, interval
                )
            ),
            "transaction",
        )
        all_points = [p for points in groups.values() for p in points]
        if not groups or not any((p.count or 0) for p in all_points):
            print(
                f"Нет данных для «{args.project_name}» за "
                f"{report.fmt_msk(start)}–{report.fmt_msk(end)} Мск",
                file=sys.stderr,
            )
            return 1

        err_map = error_totals_by_tag(
            client.query(
                errors_by_transaction_query(
                    args.project_name, start, end, args.transaction, args.station
                )
            ),
            "transaction",
        )
        rows = [
            (name, summarize(points, start, end, errors=err_map.get(name, 0.0)))
            for name, points in groups.items()
        ]
        rows.sort(key=lambda kv: kv[1].samples, reverse=True)
        totals = summarize(all_points, start, end, errors=sum(err_map.values()))
    except InfluxError as exc:
        print(f"Ошибка Influx: {exc}", file=sys.stderr)
        return 2

    if args.telegram and args.format == "json":
        print("Примечание: --telegram включает текстовый формат, --format json игнорируется",
              file=sys.stderr)
    text = report.render_text(rows, totals, args.project_name)
    if args.format == "json" and not args.telegram:
        print(report.render_json(rows, totals, args.project_name))
    elif args.format == "text" or args.telegram:
        print(report.render_telegram(text) if args.telegram else text)
    else:
        print(report.render_table(rows, totals, args.project_name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
