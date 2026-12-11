
import logging
import sqlite3
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

import scripts.import_foreign_transactions as etl


@pytest.fixture
def test_database(monkeypatch):
    """Create a temporary shared in-memory DB using production DDL."""

    database_uri = (
        "file:walletwise_test?mode=memory&cache=shared"
    )

    project_root = Path(__file__).resolve().parents[1]
    schema_sql = (
        project_root / "app" / "database" / "schema.sql"
    ).read_text(encoding="utf-8")
    etl_history_sql = (
        project_root / "app" / "etl" / "etl_history.sql"
    ).read_text(encoding="utf-8")
    exchange_rates_sql = (
        project_root / "app" / "etl" / "exchange_rates.sql"
    ).read_text(encoding="utf-8")

    anchor = sqlite3.connect(
        database_uri,
        uri=True,
    )

    anchor.execute("PRAGMA foreign_keys = ON")

    anchor.executescript(schema_sql)
    anchor.executescript(etl_history_sql)
    anchor.executescript(exchange_rates_sql)

    anchor.execute(
        """
        INSERT INTO accounts (
            account_id,
            account_type,
            balance_paise,
            status
        )
        VALUES (1, 'SAVINGS', 200000, 'ACTIVE')
        """
    )

    anchor.execute(
        """
        INSERT INTO accounts (
            account_id,
            account_type,
            balance_paise,
            status
        )
        VALUES (2, 'BUSINESS', 200000, 'FROZEN')
        """
    )

    anchor.execute(
        """
        INSERT INTO accounts (
            account_id,
            account_type,
            balance_paise,
            status
        )
        VALUES (3, 'SAVINGS', 200000, 'CLOSED')
        """
    )

    anchor.execute(
        """
        INSERT INTO merchants (
            merchant_id,
            merchant_name,
            category
        )
        VALUES (1, 'Test Merchant', 'E-COMMERCE')
        """
    )

    anchor.commit()

    def get_test_connection():
        connection = sqlite3.connect(
            database_uri,
            uri=True,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    monkeypatch.setattr(
        etl,
        "get_connection",
        get_test_connection,
    )

    yield get_test_connection

    anchor.close()


class FakeExchangeRateService:
    """Return a fixed conversion rate without calling the API."""

    def convert_to_inr(
        self,
        amount_minor,
        source_currency,
        requested_date,
    ):
        source_amount = Decimal(amount_minor) / Decimal("100")

        inr_amount = (
            source_amount * Decimal("92.25")
        )

        inr_paise = int(
            inr_amount * Decimal("100")
        )

        return {
            "amount_inr_paise": inr_paise,
            "exchange_rate": Decimal("92.25"),
        }

    def close(self):
        pass


@pytest.fixture
def fake_exchange_service():
    return FakeExchangeRateService()


def insert_existing_transaction(connection):
    """Insert a transaction used to test duplicate handling."""

    database = connection()

    try:
        with database:
            database.execute(
                """
                INSERT INTO transactions (
                    external_reference,
                    transaction_type,
                    source_account_id,
                    destination_account_id,
                    merchant_id,
                    amount_minor,
                    currency,
                    exchange_rate,
                    amount_inr_paise,
                    status,
                    transaction_date
                )
                VALUES (
                    'WW-EXISTING',
                    'PAYMENT',
                    1,
                    NULL,
                    1,
                    1000,
                    'USD',
                    92.25,
                    92250,
                    'SUCCESS',
                    '2026-12-01'
                )
                """
            )

    finally:
        database.close()


def get_balance(connection, account_id=1):
    database = connection()

    try:
        return database.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()[0]

    finally:
        database.close()


def test_load_and_transform_csv(tmp_path, monkeypatch):
    """Test Pandas CSV loading and text standardization."""

    csv_file = tmp_path / "transactions.csv"

    dataframe = pd.DataFrame(
        [
            {
                "external_reference": " WW-TEST-001 ",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": " usd ",
                "status": " success ",
                "transaction_date": "2026-12-01",
            }
        ]
    )

    dataframe.to_csv(csv_file, index=False)

    monkeypatch.setattr(
        etl,
        "INPUT_FILE",
        csv_file,
    )

    result = etl.load_and_transform_csv()

    assert len(result) == 1
    assert result.iloc[0]["external_reference"] == "WW-TEST-001"
    assert result.iloc[0]["currency"] == "USD"
    assert result.iloc[0]["status"] == "SUCCESS"


def test_successful_transaction_import(
    test_database,
    fake_exchange_service,
):
    """Test insertion and wallet debit."""

    result = etl.import_transaction(
        {
            "external_reference": "WW-NEW",
            "source_account_id": "1",
            "merchant_id": "1",
            "amount_minor": "1000",
            "currency": "USD",
            "status": "SUCCESS",
            "transaction_date": "2026-12-01",
        },
        fake_exchange_service,
    )

    assert result == "IMPORTED"
    assert get_balance(test_database) == 107750

    database = test_database()

    try:
        transaction = database.execute(
            """
            SELECT external_reference, amount_inr_paise
            FROM transactions
            WHERE external_reference = 'WW-NEW'
            """
        ).fetchone()

        assert transaction == ("WW-NEW", 92250)

    finally:
        database.close()


def test_duplicate_transaction_is_skipped(
    test_database,
    fake_exchange_service,
):
    """A duplicate must not debit the wallet again."""

    insert_existing_transaction(test_database)

    original_balance = get_balance(test_database)

    result = etl.import_transaction(
        {
            "external_reference": "WW-EXISTING",
            "source_account_id": "1",
            "merchant_id": "1",
            "amount_minor": "1000",
            "currency": "USD",
            "status": "SUCCESS",
            "transaction_date": "2026-12-01",
        },
        fake_exchange_service,
    )

    assert result == "SKIPPED"
    assert get_balance(test_database) == original_balance


def test_insufficient_balance_does_not_insert_transaction(
    test_database,
    fake_exchange_service,
):
    """An unsuccessful payment must leave the wallet unchanged."""

    original_balance = get_balance(test_database)

    with pytest.raises(ValueError, match="Insufficient balance"):
        etl.import_transaction(
            {
                "external_reference": "WW-TOO-EXPENSIVE",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "5000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
            fake_exchange_service,
        )

    assert get_balance(test_database) == original_balance

    database = test_database()

    try:
        count = database.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE external_reference = 'WW-TOO-EXPENSIVE'
            """
        ).fetchone()[0]

        assert count == 0

    finally:
        database.close()


def test_etl_continues_after_failed_row(
    test_database,
    tmp_path,
    monkeypatch,
):
    """Test row-level outcomes and continued processing."""

    insert_existing_transaction(test_database)

    csv_file = tmp_path / "test_transactions.csv"

    dataframe = pd.DataFrame(
        [
            {
                "external_reference": "WW-EXISTING",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
            {
                "external_reference": "WW-BAD-CURRENCY",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": "XYZ",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
            {
                "external_reference": "WW-AFTER-FAILURE",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
        ]
    )

    dataframe.to_csv(csv_file, index=False)

    monkeypatch.setattr(
        etl,
        "INPUT_FILE",
        csv_file,
    )

    monkeypatch.setattr(
        etl,
        "ExchangeRateService",
        FakeExchangeRateService,
    )

    test_logger = logging.getLogger(
        "walletwise.test_etl"
    )

    test_logger.handlers.clear()
    test_logger.addHandler(logging.NullHandler())

    monkeypatch.setattr(
        etl,
        "configure_etl_logging",
        lambda: test_logger,
    )

    etl.main()

    database = test_database()

    try:
        run = database.execute(
            """
            SELECT
                status,
                total_rows,
                imported_rows,
                skipped_rows,
                failed_rows
            FROM etl_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        ).fetchone()

        assert run == ("PARTIAL", 3, 1, 1, 1)

        outcomes = database.execute(
            """
            SELECT external_reference, outcome
            FROM etl_run_items
            ORDER BY row_number
            """
        ).fetchall()

        assert outcomes == [
            ("WW-EXISTING", "SKIPPED"),
            ("WW-BAD-CURRENCY", "FAILED"),
            ("WW-AFTER-FAILURE", "IMPORTED"),
        ]

        assert get_balance(test_database) == 107750

    finally:
        database.close()


@pytest.mark.parametrize("account_id", [2, 3])
def test_inactive_account_is_rejected(
    test_database,
    fake_exchange_service,
    account_id,
):
    """FROZEN and CLOSED accounts must not accept ETL payments."""

    original_balance = get_balance(test_database, account_id)

    with pytest.raises(ValueError, match="not active"):
        etl.import_transaction(
            {
                "external_reference": f"WW-INACTIVE-{account_id}",
                "source_account_id": str(account_id),
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
            fake_exchange_service,
        )

    assert get_balance(test_database, account_id) == original_balance

    database = test_database()

    try:
        count = database.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE external_reference = ?
            """,
            (f"WW-INACTIVE-{account_id}",),
        ).fetchone()[0]

        assert count == 0

    finally:
        database.close()


def test_failed_etl_rows_leave_no_transaction_or_balance_changes(
    test_database,
    tmp_path,
    monkeypatch,
):
    """Failed rows (inactive or underfunded) must leave DB clean."""

    csv_file = tmp_path / "failed_rows.csv"

    dataframe = pd.DataFrame(
        [
            {
                "external_reference": "WW-FROZEN-FAIL",
                "source_account_id": "2",
                "merchant_id": "1",
                "amount_minor": "1000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
            {
                "external_reference": "WW-INSUFF-FAIL",
                "source_account_id": "1",
                "merchant_id": "1",
                "amount_minor": "5000",
                "currency": "USD",
                "status": "SUCCESS",
                "transaction_date": "2026-12-01",
            },
        ]
    )

    dataframe.to_csv(csv_file, index=False)

    monkeypatch.setattr(etl, "INPUT_FILE", csv_file)
    monkeypatch.setattr(
        etl,
        "ExchangeRateService",
        FakeExchangeRateService,
    )

    test_logger = logging.getLogger("walletwise.test_etl_failures")
    test_logger.handlers.clear()
    test_logger.addHandler(logging.NullHandler())
    monkeypatch.setattr(
        etl,
        "configure_etl_logging",
        lambda: test_logger,
    )

    etl.main()

    assert get_balance(test_database, 1) == 200000
    assert get_balance(test_database, 2) == 200000

    database = test_database()

    try:
        txn_count = database.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
        assert txn_count == 0

        run = database.execute(
            """
            SELECT status, total_rows, imported_rows,
                   skipped_rows, failed_rows
            FROM etl_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        ).fetchone()
        assert run == ("FAILED", 2, 0, 0, 2)

    finally:
        database.close()
