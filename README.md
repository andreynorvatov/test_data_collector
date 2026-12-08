# test-data-collector

Утилита: по имени проекта нагрузочного теста (JMeter) и интервалу времени
подтягивает метрики из InfluxDB и печатает сводку в терминал.

## Требования

- Python 3.10+
- Доступ к InfluxDB (по умолчанию `10.19.108.199:8086`, БД `jmeter_data`,
  InfluxDB 1.8, авторизация не требуется).

## Установка

Прокси-переменные окружения (`socks5://127.0.0.1:1080` без PySocks) ломают
pip — на время установки снять их:

```bash
unset ALL_PROXY HTTP_PROXY HTTPS_PROXY all_proxy http_proxy https_proxy
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
```

## Использование

```bash
collector PROJECT_NAME --from "ГГГГ-ММ-ДД ЧЧ:ММ" --to "ГГГГ-ММ-ДД ЧЧ:ММ"
```

- Время — **Мск (+03)**, конвертируется в UTC для запроса.
- `--host`, `--db` — сменить Influx.
- `--transaction`, `--station` — сузить разрез.
- `--list-runs` — показать события прогонов (Test started/ended) и выйти.
- `--format table|text|json` (default `table`).
- `--telegram` — обернуть `text`-вывод в ```` ``` ```` для вставки в Telegram.

### Примеры

```bash
# rich-таблица в терминал
collector mpgu_epd --from "2026-12-08 00:00" --to "2026-12-08 23:59"

# текстовый блок для Telegram
collector mpgu_epd --from "2026-12-08 00:00" --to "2026-12-08 23:59" --format text --telegram

# список прогонов
collector mpgu_epd --from "2026-12-08 00:00" --to "2026-12-08 23:59" --list-runs
```

Пример текстового вывода:

```
Проект: mpgu_epd
Период: 2026-12-08 00:00 – 23:59 (Мск)

Метрика     Значение
----------  ------------
samples     1 772 229
errors      224 629
error rate  12.67%
throughput  20.5 rps
avg         833.43 ms
min         0.00 ms
max         60622.00 ms
p90 (≈)     18592.47 ms
p95 (≈)     30688.29 ms
```

## Точность и нюансы

- **p90/p95 помечены «≈»**: в Influx хранятся агрегаты за интервал, не сырые
  сэмплы, поэтому процентиль за весь диапазон — count-взвешенное среднее
  интервальных процентилей, а не точный процентиль.
- **avg** тоже count-взвешенный; усреднять интервальные `avg` напрямую нельзя.
- **errors** = сумма `count` по строкам `statut='ko'`. Если БД не пишет
  `ko`-строки, в выводе стоит пометка «ошибки не регистрируются в БД».
- **samples** = `sum(count)` агрегата `transaction='all' AND statut='all'`.
- Вход, не дающий данных за интервал, — сообщение в stderr и код возврата 1;
  ошибка Influx — код 2.

## Тесты

```bash
pip install -e ".[dev]"
pytest -q
```
