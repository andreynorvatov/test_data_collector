# Design: InfluxDB JMeter Data Collector

Дата: 2026-12-08
Статус: draft → ожидает апрува

## Intent / Why

Утилита на Python ходит в InfluxDB, собирает метрики нагрузочного теста
(JMeter) за заданный диапазон времени и выводит сводку в терминал.

Вход: `PROJECT_NAME` + интервал даты/времени.
Выход: CLI-таблица + сводка (samples, ошибки, error rate, throughput,
avg/min/max, p90/p95) — плюс режим plain-text, удобный для копипасты в Telegram.

## Goals

- Принять `PROJECT_NAME` и интервал, вернуть сводку по прогону.
- Давать вывод в двух видах: rich-таблица в консоль И plain-text
  (моноширинный, без ANSI-цвета, готовый к вставке в Telegram ```` ``` ````).
- Работать с реальной InfluxDB 1.8 (InfluxQL, `/query`).
- Агрегация вынесена в чистые функции (переиспользуема, без сети).
- Ноль тяжёлых зависимостей: `requests` + `rich`.
- **TDD не используем** (решение владельца). Тесты — если/где нужно, ПОСЛЕ
  кода, не в режиме RED-GREEN-REFACTOR.

## Non-goals

- Не live-дашборд, не графики, не экспорт CSV/JSON (пока).
- Не поддержка InfluxDB v2/v3 (клиент заточен под v1 `/query`).
- Не запись в Influx.

## Anti-goals (провал даже если работает)

- Выдуманные числа: молча отдать «приближение p95» как точное.
- Показать данные не за тот интервал из-за молчаливой трактовки пояса.

## Constraints (проверено)

- Influx: `10.19.108.199:8086`, InfluxDB **1.8.10 OSS**, авторизация НЕ требуется.
- БД по умолчанию: `jmeter_data`.
- Схема — JMeter `InfluxDBBackendListenerClient`:
  - измерение = имя приложения (`PROJECT_NAME`), плюс `events`;
  - поля: `avg,min,max,count,countError,hit,pct90.0,pct95.0,rb,sb,meanAT,startedT,endedT`;
  - теги: `application,transaction,station,responseCode,responseMessage,statut`;
  - `statut`: `all`/`ok`/`ko`; псевдо-транзакция `transaction='all'`.
- В БД лежат агрегаты за интервал, не сырые сэмплы → p95 за весь диапазон
  точно не восстановить.
- Часовой пояс входного времени: **Мск +03** (перевод в UTC для запроса).
- Вход через SOCKS-прокси: `requests` должен ходить с `trust_env=False`
  (или обход прокси для хоста), иначе connect timeout.

## Approaches (что рассмотрели)

- **A. Один файл** — быстро, не растёт, арифметику нечем покрыть. Отклонено.
- **B. Плоский пакет** — `influx_client` / `collect` / `report` / `cli`.
  Зависимости лёгкие, агрегация тестируема. **Выбрано.**
- **C. Полный** — конфиг, мультипрогон, экспорт, графики. Перебор под
  «таблица в терминал». Отклонено.

## How it works (B)

```
test_data_collector/
  collector/
    __init__.py
    influx_client.py   # обёртка над /query: parse config, run_query -> list[Series]
    queries.py         # сборка InfluxQL (range-запросы, list-runs из events)
    models.py          # dataclasses: Series, IntervalPoint, Summary
    aggregate.py       # чистая арифметика: list[IntervalPoint] -> Summary
    report.py          # рендер rich-таблицы + сводки
    cli.py             # argparse, main()
    timeparse.py       # парсинг входного времени (Мск +03) -> UTC
  tests/
  pyproject.toml
```

### CLI

```
collector PROJECT_NAME --from <начало> --to <конец>
          [--db jmeter_data] [--host 10.19.108.199:8086]
          [--transaction TC_14685] [--station jmeterpod_2]
          [--interval 1m] [--list-runs]
          [--format table|text|json] [--telegram]
```

- `--format table` (дефолт): rich-таблица в терминал, с цветом/рамками.
- `--format text`: plain monospace ASCII-таблица + текст-сводка, без ANSI.
  Готово к копипасте.
- `--format json`: машинный вывод (для скриптов/CI).
- `--telegram`: оборачивает `text`-вывод в ```` ``` ````-блок и печатает
  как единое сообщение для вставки в Telegram. Подразумевает `--format text`.

- `--from/--to`: принимаются `YYYY-MM-DD HH:MM`, `YYYY-MM-DDTHH:MM[:SS]`,
  `YYYY-MM-DD`. Трактуются как Мск (+03), конвертируются в UTC.
- `--list-runs`: распечатать прогоны из `events` (`Test started`/`Test ended`)
  для `PROJECT_NAME` и выйти.
- `--json`: машинный вывод сводки (для скриптов/CI).

### Модель запроса

1. Заголовок: `SELECT <агрегаты> FROM "<PROJECT>" WHERE time >= ... AND time <= ...
   [AND transaction=...] [AND station=...] GROUP BY time(<interval>)`.
2. Источник totals: строки `transaction='all'` (псевдо-агрегат всего прогона).
3. Разбивка по транзакциям: `GROUP BY transaction` (опционально в таблице).

### Агрегация (чистые функции в aggregate.py)

По интервальным точкам `IntervalPoint(count, countError, avg, min, max,
pct90, pct95, hit, ...)`:

- `samples = Σ count`
- `errors`: выясняется эмпирически на данных (кандидаты: Σ countError,
  либо `Σ count[statut=all] − Σ count[statut=ok]`, либо `Σ count[statut=ko]`).
  **Открытый вопрос — выверяется вручную на реальных данных.**
- `error_rate = errors / samples`
- `throughput = samples / (to − from)` (сек)
- `avg = Σ(avg·count) / Σ count` (count-взвешенное; усреднять avg нельзя)
- `min = min(min)`, `max = max(max)`
- `p90/p95 = Σ(pct·count)/Σ count` (count-взвешенное) — **приближение**;
  помечается в выводе как «≈» / в доке.

### Вывод

- `table`: rich-таблица, строка = транзакция (или строка = интервал при
  `--interval`), колонки: samples, errors, err%, tput, avg, min, max, p95.
  Плюс итоговая сводка. `p95` помечается как аппроксимация.
- `text`: та же таблица вручную выровнена моноширинно (без ANSI), + текстовая
  сводка вида «Проект ASUR_HL, 2026-11-18 09:00–11:00 Мск: N сэмплов,
  E ошибок (X%), tput Y rps, avg A, p95 ≈P». Копируется в Telegram как есть.
- `--telegram`: тот же текст, обёрнутый в ```` ```\n...\n``` ````, одним блоком.

Длина строк в `text` ограничивается (~70-80 симв) чтобы не ломаться в мобильном
Telegram.

## Open items (решаются при реализации / builder)

- Формула errors (см. выше) — эмпирически, тестом.
- Пустой результат (`нет данных за интервал`) — понятная ошибка, не пустая таблица.
- Несколько station суммируются; при `--station` — только он.
- Таймзона: +03 фиксирована, но `--tz` заложить на будущее (не в MVP).

## Testing

Без TDD. Проверка — вручную на живом Influx + точечные тесты ПОСЛЕ кода там,
где арифметика неочевидна:

- `timeparse`: Мск→UTC, разные форматы, край полуночи.
- `aggregate`: count-взвешенное avg, min/max, деление на ноль, пустой ввод.
- Смоук на живом Influx: `ASUR_HL` за 2026-11-18 09:00–11:00 Мск.
- Главный критерий готовности — реальный запуск CLI выдаёт корректную сводку.
