from datetime import datetime, timezone

from collector.queries import (
    error_codes_query,
    per_transaction_query,
    quote_str,
    runs_query,
)

START = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
END = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)


def test_per_transaction_query_groups_by_method_and_time():
    # Regression guard: without GROUP BY time() the query collapses to one
    # row per series and count-weighting of avg/p95 degenerates to a mean.
    q = per_transaction_query("mpgu_epd", START, END, interval="1m")
    assert "GROUP BY time(1m), transaction" in q
    assert "statut = 'all'" in q
    assert "transaction != 'all'" in q


def test_interval_is_honoured():
    assert "GROUP BY time(5m), transaction" in per_transaction_query(
        "m", START, END, interval="5m"
    )


def test_single_method_filter_is_single_quoted():
    q = per_transaction_query("m", START, END, transaction=".DP mpgu_epd_kp")
    assert "AND transaction = '.DP mpgu_epd_kp'" in q


def test_tag_values_are_strings_not_identifiers():
    q = per_transaction_query("m", START, END, transaction="x' OR '1'='1")
    assert "AND transaction = 'x\\' OR \\'1\\'=\\'1'" in q


def test_error_codes_query_groups_by_transaction_and_code():
    q = error_codes_query("m", START, END)
    assert 'GROUP BY transaction, "responseCode"' in q
    assert "statut = ''" in q
    assert '"responseCode" != \'\'' in q


def test_error_codes_query_tag_is_configurable():
    q = error_codes_query("m", START, END, tag="responseMessage")
    assert 'GROUP BY transaction, "responseMessage"' in q
    assert '"responseMessage" != \'\'' in q


def test_quote_str_escapes_quote_and_backslash():
    assert quote_str("a'b") == "'a\\'b'"
    assert quote_str('a\\b') == "'a\\\\b'"


def test_runs_query_uses_string_value():
    assert runs_query("mpgu_epd") == (
        "SELECT text, station FROM events WHERE application = 'mpgu_epd' "
        "ORDER BY time ASC"
    )
