import sqlite3
from pathlib import Path

import pandas as pd
import pytest

import scripts.analyze_transactions as pd_analytics
import scripts.export_transactions as exporter
import scripts.run_sql_analytics as sql_analytics


@pytest.fixture
def analytics_db(tmp_path, monkeypatch):
    db_path = tmp_path / "analytics_test.db"
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "database"
        / "schema.sql"
    )
    sql_file = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "analytics"
        / "merchant_analysis.sql"
    )

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(schema_path.read_text(encoding="utf-8"))

    conn.execute(
        "INSERT INTO accounts (account_id, account_type, balance_paise) "
        "VALUES (1, 'SAVINGS', 10000000)"
    )
    conn.execute(
        "INSERT INTO accounts (account_id, account_type, balance_paise) "
        "VALUES (2, 'BUSINESS', 10000000)"
    )

    # Create 25 merchants with uneven payment totals that induce
    # rounding drift if individual 2-decimal percentages are summed.
    for mid in range(1, 26):
        conn.execute(
            "INSERT INTO merchants (merchant_id, merchant_name, category) "
            "VALUES (?, ?, ?)",
            (mid, f"Merchant {mid:02d}", "TEST"),
        )

    for mid in range(1, 26):
        # Ranks 1..20 get descending uneven amounts; 21..25 form tail.
        amount = 10333 - (mid * 137)
        currency = "USD" if mid == 1 else "INR"
        rate = 85.0 if mid == 1 else None
        minor = 100 if mid == 1 else amount
        inr_paise = 8500 if mid == 1 else amount
        if mid == 1:
            # Keep Merchant 01 highest even with FX payment + INR payment
            conn.execute(
                """
                INSERT INTO transactions (
                    external_reference, transaction_type,
                    source_account_id, merchant_id,
                    amount_minor, currency, exchange_rate,
                    amount_inr_paise, status, transaction_date
                )
                VALUES (?, 'PAYMENT', 1, ?, ?, 'INR', NULL, ?,
                        'SUCCESS', '2026-12-01')
                """,
                (f"TXN-INR-{mid}", mid, amount, amount),
            )
        conn.execute(
            """
            INSERT INTO transactions (
                external_reference, transaction_type,
                source_account_id, merchant_id,
                amount_minor, currency, exchange_rate,
                amount_inr_paise, status, transaction_date
            )
            VALUES (?, 'PAYMENT', 1, ?, ?, ?, ?, ?, 'SUCCESS', '2026-12-01')
            """,
            (
                f"TXN-MAIN-{mid}",
                mid,
                minor,
                currency,
                rate,
                inr_paise,
            ),
        )

    # Non-qualifying transactions that must be excluded from analytics
    conn.execute(
        """
        INSERT INTO transactions (
            external_reference, transaction_type, source_account_id,
            merchant_id, amount_minor, currency, exchange_rate,
            amount_inr_paise, status, transaction_date
        )
        VALUES ('TXN-FAILED', 'PAYMENT', 1, 25, 500000, 'INR',
                NULL, 500000, 'FAILED', '2026-12-01')
        """
    )
    conn.execute(
        """
        INSERT INTO transactions (
            external_reference, transaction_type, source_account_id,
            destination_account_id, amount_minor, currency, exchange_rate,
            amount_inr_paise, status, transaction_date
        )
        VALUES ('TXN-TRANSFER', 'TRANSFER', 1, 2, 500000, 'INR',
                NULL, 500000, 'SUCCESS', '2026-12-01')
        """
    )

    conn.commit()
    conn.close()

    def get_test_conn():
        c = sqlite3.connect(db_path)
        c.execute("PRAGMA foreign_keys = ON")
        return c

    raw_csv = tmp_path / "transactions_raw.csv"
    analysis_csv = tmp_path / "merchant_analysis.csv"

    monkeypatch.setattr(exporter, "get_connection", get_test_conn)
    monkeypatch.setattr(exporter, "OUTPUT_PATH", raw_csv)
    monkeypatch.setattr(pd_analytics, "get_connection", get_test_conn)
    monkeypatch.setattr(pd_analytics, "RAW_FILE", raw_csv)
    monkeypatch.setattr(pd_analytics, "OUTPUT_FILE", analysis_csv)
    monkeypatch.setattr(sql_analytics, "get_connection", get_test_conn)
    monkeypatch.setattr(sql_analytics, "SQL_FILE", sql_file)
    monkeypatch.setattr(sql_analytics, "PANDAS_FILE", analysis_csv)

    return get_test_conn, analysis_csv


def test_top20_aggregate_share_matches_between_sql_and_pandas(
    analytics_db,
    capsys,
):
    get_test_conn, analysis_csv = analytics_db

    exporter.export_transactions()
    pd_analytics.analyze_transactions()
    sql_analytics.run_sql_analytics()

    output = capsys.readouterr().out
    assert "SUCCESS: Pandas and SQL results match." in output
    assert "Same top-20 aggregate share: True" in output

    conn = get_test_conn()
    try:
        sql_all = pd.read_sql_query(
            "SELECT * FROM v_merchant_transaction_analysis "
            "ORDER BY merchant_rank",
            conn,
        )
    finally:
        conn.close()

    pandas_top20 = pd.read_csv(analysis_csv)
    sql_top20 = sql_all.head(20)

    assert len(sql_all) == 25
    assert len(sql_top20) == 20
    assert len(pandas_top20) == 20

    all_total_paise = int(sql_all["total_value_paise"].sum())
    assert int(sql_all["all_merchant_total_paise"].iloc[0]) == all_total_paise

    sql_top20_share = float(sql_top20["share_percentage"].sum())
    pandas_top20_share = float(pandas_top20["share_percentage"].sum())
    expected_exact_share = (
        int(sql_top20["total_value_paise"].sum()) * 100.0 / all_total_paise
    )

    assert sql_top20_share == pytest.approx(expected_exact_share, abs=1e-9)
    assert pandas_top20_share == pytest.approx(expected_exact_share, abs=1e-9)
    assert round(sql_top20_share, 2) == round(pandas_top20_share, 2)
    assert sql_top20_share < 100.0

    # Confirm premature 2-decimal rounding would have caused drift here
    premature_rounded_sum = float(sql_top20["share_percentage"].round(2).sum())
    assert premature_rounded_sum != pytest.approx(
        expected_exact_share, abs=1e-4
    )
