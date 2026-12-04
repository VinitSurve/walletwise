
import logging
import sqlite3
from decimal import Decimal

import pandas as pd
import pytest

import scripts.import_foreign_transactions as etl


@pytest.fixture
def test_database(monkeypatch):
    """Create a temporary shared in-memory SQLite database."""

    database_uri = (
        "file:walletwise_test?mode=memory&cache=shared"
    )

    anchor = sqlite3.connect(
        database_uri,
        uri=True,
    )

    anchor.execute("PRAGMA foreign_keys = ON")

    anchor.executescript(
        """
        CREATE TABLE accounts (
            account_id INTEGER PRIMARY KEY,
            balance_paise INTEGER NOT NULL
                CHECK (balance_paise >= 0)
        );

        CREATE TABLE merchants (
            merchant_id INTEGER PRIMARY KEY
        );

        CREATE TABLE transactions (
            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_reference TEXT NOT NULL UNIQUE,
            transaction_type TEXT NOT NULL,
            source_account_id INTEGER NOT NULL,
            destination_account_id INTEGER,
            merchant_id INTEGER,
            amount_minor INTEGER NOT NULL,
            currency TEXT NOT NULL,
            exchange_rate REAL,
            amount_inr_paise INTEGER NOT NULL,
            status TEXT NOT NULL,
            transaction_date TEXT NOT NULL,

            FOREIGN KEY (source_account_id)
                REFERENCES accounts(account_id),

            FOREIGN KEY (merchant_id)
                REFERENCES merchants(merchant_id)
        );

        CREATE TABLE etl_runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT NOT NULL,
            started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TEXT,
            status TEXT NOT NULL,
            total_rows INTEGER NOT NULL DEFAULT 0,
            imported_rows INTEGER NOT NULL DEFAULT 0,
            skipped_rows INTEGER NOT NULL DEFAULT 0,
            failed_rows INTEGER NOT NULL DEFAULT 0,
            error_summary TEXT
        );

        CREATE TABLE etl_run_items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            row_number INTEGER NOT NULL,
            external_reference TEXT,
            outcome TEXT NOT NULL,
            message TEXT,
            processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (run_id)
                REFERENCES etl_runs(run_id)
                ON DELETE CASCADE,

            UNIQUE (run_id, row_number)
        );
        """
    )

    anchor.execute(
        """
        INSERT INTO accounts (
            account_id,
            balance_paise
        )
        VALUES (1, 200000)
        """
    )

    anchor.execute(
        """
        INSERT INTO merchants (merchant_id)
        VALUES (1)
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


def get_balance(connection):
    database = connection()

    try:
        return database.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = 1
            """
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
