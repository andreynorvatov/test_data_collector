from datetime import datetime, timezone

from collector.queries import quote_str, runs_query, summary_query

START = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
END = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)


def test_summary_query_groups_by_time():
    # Regression guard: without GROUP BY time() the query collapses to one
    # row and count-weighting of avg/p95 degenerates to a plain mean.
    q = summary_query("mpgu_epd", START, END, interval="1m")
    assert "GROUP BY time(1m)" in q
    assert "transaction = 'all'" in q
    assert "statut = 'all'" in q


def test_interval_is_honoured():
    assert "GROUP BY time(5m)" in summary_query("m", START, END, interval="5m")


def test_tag_values_are_single_quoted_not_identifiers():
    q = summary_query("m", START, END, transaction="x' OR '1'='1")
    assert "AND transaction = 'x\\' OR \\'1\\'=\\'1'" in q


def test_quote_str_escapes_quote_and_backslash():
    assert quote_str("a'b") == "'a\\'b'"
    assert quote_str('a\\b') == "'a\\\\b'"


def test_runs_query_uses_string_value():
    assert runs_query("mpgu_epd") == (
        "SELECT text, station FROM events WHERE application = 'mpgu_epd' "
        "ORDER BY time ASC"
    )
