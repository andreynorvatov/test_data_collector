# InfluxDB JMeter Data Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> **Примечание:** TDD в этом проекте НЕ используется (решение владельца). Шаги «тест→код» заменены на «реализовал → проверил вручную → коммит». Запускать с интерпретатором проекта.

**Goal:** CLI-утилита: по имени проекта и интервалу времени подтягивает метрики JMeter из InfluxDB и печатает сводку (rich-таблицу, plain-text для Telegram, JSON).

**Architecture:** Плоский пакет `collector/`. Сеть изолирована в `influx_client`; сборка InfluxQL — в `queries`; арифметика — чистые функции в `aggregate`; рендер — в `report`; разбор времени и вход — в `timeparse` и `cli`.

**Tech Stack:** Python 3.10+, `requests` (SESSION `trust_env=False`, обход SOCKS-прокси), `rich` (только для `--format table`). Пакетный менеджер/stdlib остальное.

**Spec:** `docs/superpowers/specs/2026-12-08-influx-jmeter-collector-design.md`

## Global Constraints

- InfluxDB **1.8.10 OSS**, InfluxQL, эндпоинт `GET /query`. Без авторизации.
- Дефолты: host `10.19.108.199:8086`, db `jmeter_data`.
- **Обход прокси обязателен:** `requests.Session(trust_env=False)`, иначе SOCKS-таймаут.
- Входной пояс времени — **Мск (+03)**; в запрос уходит UTC.
- Измерение = `PROJECT_NAME`. Имя в InfluxQL оборачивать в двойные кавычки.
- Totals берём из `transaction='all'` (псевдо-агрегат); `statut` по умолчанию — `all`.
- `avg`/`p95` считать **count-взвешенно**; усреднение интервальных `avg` — запрещено.
- `p95` помечать как приближение («≈»).
- Формат `text`/`--telegram`: без ANSI, моноширинно, строки ≤ 80 симв.
- Ноль тяжёлых зависимостей сверх `requests` + `rich`.

## Review Focus

- **Пустой результат** (нет данных за интервал) → внятная ошибка/сообщение, НЕ пустая таблица/нули.
- **Деление на ноль** (samples=0 или from==to) → не падать.
- **Имя проекта со спецсимволами/регистром** (напр. `mpgu_epd` vs `MPGU_EPD`) → экранирование кавычек, без инъекции; регистр как в БД.
- **Неправильный/будущий интервал, from > to** → понятная ошибка.
- **`--station`/`--transaction`, которых нет** → «нет данных», не краш.

---

### Task 1: Пакет, deps, структура

**Files:**
- Create: `pyproject.toml`
- Create: `collector/__init__.py`
- Create: `.gitignore`
- Test: `tests/__init__.py`

**Interfaces:**
- Produces: installable/importable пакет `collector`, окружение с `requests`+`rich`.

- [ ] **Step 1:** `git init`, создать `pyproject.toml` (name `test-data-collector`, py>=3.10, deps `requests>=2.31`, `rich>=13`; console_scripts `collector = collector.cli:main`). Создать пустые `collector/__init__.py`, `tests/__init__.py`, `.gitignore` (venv, `__pycache__`, `.pytest_cache`).
- [ ] **Step 2:** Установить в venv: `python3 -m venv .venv && . .venv/bin/activate && pip install -e .`
- [ ] **Step 3:** Проверить: `python -c "import collector, requests, rich; print('ok')"` → печатает `ok`.
- [ ] **Step 4:** `git add -A && git commit -m "chore: scaffold collector package"`

---

### Task 2: Парсинг входного времени (Мск → UTC)

**Files:**
- Create: `collector/timeparse.py`

**Interfaces:**
- Produces: `parse_time(s: str, tz_offset_hours: int = 3) -> datetime` — возвращает aware-datetime в UTC. Поддержать `YYYY-MM-DD HH:MM`, `YYYY-MM-DDTHH:MM`, `YYYY-MM-DDTHH:MM:SS`, `YYYY-MM-DD`. Naive-время трактуется как Мск (+03). Кидать `ValueError` с ясным текстом при неподдержке.

- [ ] **Step 1:** Реализовать `parse_time`. Использовать `datetime.fromisoformat` после замены пробела/`T`; при отсутствии времени — 00:00. `tzinfo=timezone(timedelta(hours=tz_offset_hours))`, затем `.astimezone(timezone.utc)`.
- [ ] **Step 2:** Проверить вручную:
  ```
  python -c "from collector.timeparse import parse_time; print(parse_time('2026-11-18 09:00')); print(parse_time('2026-11-18'))"
  ```
  Ожидается: `2026-11-18 06:00:00+00:00` и `2026-11-17 21:00:00+00:00`.
- [ ] **Step 3:** `git add -A && git commit -m "feat: parse input time MSK->UTC"`

---

### Task 3: Модели данных

**Files:**
- Create: `collector/models.py`

**Interfaces:**
- Produces:
  - `@dataclass Series(name: str, tags: dict[str,str], columns: list[str], values: list[list])`
  - `@dataclass IntervalPoint(time: datetime, count: float, count_error: float, avg: float|None, min: float|None, max: float|None, pct90: float|None, pct95: float|None, hit: float|None)`
  - `@dataclass Summary(samples: float, errors: float, error_rate: float, throughput: float, avg: float|None, min: float|None, max: float|None, pct90: float|None, pct95: float|None, start_utc: datetime, end_utc: datetime)`
  - `@dataclass Run(time_utc: datetime, text: str, station: str)`

- [ ] **Step 1:** Объявить dataclasses (поля/типы как выше), `from __future__ import annotations`.
- [ ] **Step 2:** Проверить импорт: `python -c "from collector.models import Series, IntervalPoint, Summary, Run; print('ok')"`.
- [ ] **Step 3:** `git add -A && git commit -m "feat: data models"`

---

### Task 4: Influx-клиент (обход прокси, парсинг /query)

**Files:**
- Create: `collector/influx_client.py`

**Interfaces:**
- Consumes: `models.Series`
- Produces:
  - `class InfluxError(Exception)`
  - `class InfluxClient: def __init__(self, host: str, db: str, timeout: int = 15) -> None` ; `def query(self, q: str) -> list[Series]`
  - `query` делает `GET {host}/query` c params `db`, `q`; `Session(trust_env=False)`; при non-2xx или `results[].error` — `InfluxError`; иначе распаковывает `results[*].series` в `list[Series]`.

- [ ] **Step 1:** Реализовать класс. `self.http = requests.Session(); self.http.trust_env = False`. `resp = self.http.get(f"http://{host}/query", params={"db": db, "q": q}, timeout=timeout)`. `resp.raise_for_status()`. `data = resp.json()`. Пройти `results`: если есть `error` — raise; для каждого `series` — собрать `Series`.
- [ ] **Step 2:** Проверить вручную на живом Influx:
  ```
  python -c "from collector.influx_client import InfluxClient; c=InfluxClient('10.19.108.199:8086','jmeter_data'); s=c.query("SHOW MEASUREMENTS LIMIT 3"); print(len(s), s[0].name if s else None)"
  ```
  Ожидается: список с ≥1 `Series` (без таймаута — прокси обойдён).
- [ ] **Step 3:** `git add -A && git commit -m "feat: influx /query client with proxy bypass"`

---

### Task 5: Построители запросов

**Files:**
- Create: `collector/queries.py`

**Interfaces:**
- Consumes: `datetime`
- Produces:
  - `summary_query(measurement: str, start_utc: datetime, end_utc: datetime, transaction: str|None=None, station: str|None=None) -> str`
  - `runs_query(measurement: str) -> str`
  - helper `_q(s: str) -> str` — экранирует `"` и оборачивает значение в кавычки (защита от инъекции в имени проекта).

- [ ] **Step 1:** `summary_query` → `SELECT sum(count) AS count, sum("countError") AS count_error, mean("avg") AS avg, sum("min") AS min, max("max") AS max, mean("pct90.0") AS pct90, mean("pct95.0") AS pct95, sum("hit") AS hit FROM "{m}" WHERE time >= '{start_iso}' AND time <= '{end_iso}' AND transaction = 'all' AND statut = 'all' [AND station = _q(station)]`. Время — ISO с суффиксом `Z` (UTC).
- [ ] **Step 2:** `runs_query` → `SELECT text, station FROM events WHERE application = _q(m) ORDER BY time ASC`.
- [ ] **Step 3:** Проверить вручную: импорт + распечатать `summary_query('ASUR_HL', parse_time('2026-11-18 09:00'), parse_time('2026-11-18 11:00'))`; в строке `'2026-11-18T06:00:00Z'`/`...08:00:00Z`.
- [ ] **Step 4:** `git add -A && git commit -m "feat: influxql query builders"`

---

### Task 6: Агрегация + формула ошибок

**Files:**
- Create: `collector/aggregate.py`

**Interfaces:**
- Consumes: `models.Series`, `models.IntervalPoint`, `models.Summary`
- Produces:
  - `to_points(series: list[Series]) -> list[IntervalPoint]` — извлечь колонки по имени.
  - `summarize(points: list[IntervalPoint], start_utc: datetime, end_utc: datetime) -> Summary`
  - `error_count(points: list[IntervalPoint]) -> float` — **формула выверяется в Step 1 на живых данных.**

- [ ] **Step 1 (исследование):** На `ASUR_HL` за 2026-11-18 06:00–08:00Z командой `/query` сравнить варианты ошибок: `Σ countError`, `Σ count[statut=all] − Σ count[statut=ok]`, `Σ count[statut=ko]` (отдельные запросы WITH `GROUP BY statut`). Зафиксировать в комментарии `error_count`, какой вариант даёт осмысленную error rate (не 50%). До выяснения `countError` считать ненадёжным.
- [ ] **Step 2:** Реализовать `to_points` (маппинг колонок: `count`,`count_error`,`avg`,`min`,`max`,`pct90`,`pct95`,`hit`, time как `datetime`).
- [ ] **Step 3:** Реализовать `summarize`: `samples=Σcount`; `errors=error_count(points)`; `error_rate=errors/samples if samples else 0`; `throughput=samples/(end-start).seconds if >0 else 0`; `avg=Σ(avg·count)/Σcount`; `min=min(non-None)`, `max=max(...)`; `pct90/pct95=Σ(pct·count)/Σcount`.
- [ ] **Step 4:** Проверить вручную: скриптом прогнать запрос → `summarize` → печать `Summary`; sanity: samples > 0, error_rate в [0,1], throughput > 0.
- [ ] **Step 5:** `git add -A && git commit -m "feat: aggregation and summary"`

---

### Task 7: Рендер (table / text / telegram / json)

**Files:**
- Create: `collector/report.py`

**Interfaces:**
- Consumes: `models.Summary`, `models.Run`
- Produces:
  - `fmt_msk(dt_utc: datetime) -> str` — формат `YYYY-MM-DD HH:MM Мск`.
  - `render_table(summary: Summary, transactions: list[tuple[str, Summary]]|None=None) -> str` — rich.
  - `render_text(summary: Summary, project: str, transactions=None) -> str` — plain, ASCII-таблица + сводка, ≤80 симв.
  - `render_telegram(text: str) -> str` — обёртка в ``` ``` ```.
  - `render_json(summary: Summary, transactions=None) -> str` — `json.dumps`.

- [ ] **Step 1:** `render_text`: моноширинно выровнять колонки (f-string с ширинами), сводка строкой «Проект {p}, {from}–{to} Мск: {n} сэмплов, {e} ошибок ({r}%), tput {t} rps, avg {a} ms, min {mn}, max {mx}, p95 ≈{p} ms». Числа форматировать разумно (int для сэмплов/ошибок, 2 знака для ms).
- [ ] **Step 2:** `render_table` на `rich.table.Table`.
- [ ] **Step 3:** `render_telegram`, `render_json`.
- [ ] **Step 4:** Проверить вручную: собрать фейковый `Summary`, напечатать каждый вид.
- [ ] **Step 5:** `git add -A && git commit -m "feat: report renderers"`

---

### Task 8: CLI

**Files:**
- Create: `collector/cli.py`

**Interfaces:**
- Consumes: всё выше.
- Produces: `main(argv: list[str]|None=None) -> int`

- [ ] **Step 1:** argparse: position `project_name`; `--from`,`--to` (str→`parse_time`); `--db` (def `jmeter_data`); `--host` (def `10.19.108.199:8086`); `--transaction`; `--station`; `--interval`; `--list-runs`; `--format` choices `table|text|json` def `table`; `--telegram`.
- [ ] **Step 2:** Логика: если `--list-runs` → `runs_query` → напечатать прогоны (пары started/ended по station), выход 0. Иначе `summary_query` → `query` → `to_points` → `summarize` → рендер по `--format` (`--telegram` форсит text+обёртку).
- [ ] **Step 3:** Обработка ошибок: `InfluxError` → сообщение в stderr, `return 2`; пустой результат (нет серий/points) → «Нет данных за интервал {from}–{to}» в stderr, `return 1`; `from > to` → ошибка, `return 2`.
- [ ] **Step 4:** Проверка (живой запуск):
  ```
  collector ASUR_HL --from "2026-11-18 09:00" --to "2026-11-18 11:00"
  collector ASUR_HL --from "2026-11-18 09:00" --to "2026-11-18 11:00" --format text --telegram
  collector mpgu_epd --from "2026-12-08 09:00" --to "2026-12-08 13:00" --list-runs
  ```
  Ожидается: таблица/сводка с ненулевыми samples; text-режим ровный, копипастится; list-runs показывает прогоны.
- [ ] **Step 5:** `git add -A && git commit -m "feat: CLI entrypoint"`

---

### Task 9: README и финал

**Files:**
- Create: `README.md`
- Create: `tests/test_timeparse.py`, `tests/test_aggregate.py` (точечные, ПОСЛЕ кода)

**Interfaces:**
- Produces: документация запуска; пара точечных тестов на неочевидную арифметику.

- [ ] **Step 1:** README: установка, примеры команд, скрин текстового вывода, пояснение про ≈p95 и Мск+03.
- [ ] **Step 2:** Точечные тесты (pytest) на `parse_time` и count-взвешенный `summarize`/`error_count` (без TDD — просто фиксируют поведение). Запустить `pytest -q` → PASS.
- [ ] **Step 3:** `git add -A && git commit -m "docs: README and spot tests"`
