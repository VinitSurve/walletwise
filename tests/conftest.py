import sqlite3
from pathlib import Path

import pytest

from app.repositories import account_repository
from app.services import account_service, fraud_service


@pytest.fixture
def wallet_db(tmp_path, monkeypatch):
    """Create an isolated SQLite database for each test."""

    database_path = tmp_path / "walletwise_test.db"

    schema_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "database"
        / "schema.sql"
    )

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")

    schema = schema_path.read_text(encoding="utf-8")
    connection.executescript(schema)

    connection.execute(
        """
        INSERT INTO accounts (
            account_id, account_type, balance_paise
        )
        VALUES (1, 'SAVINGS', 10000)
        """
    )

    connection.execute(
        """
        INSERT INTO accounts (
            account_id, account_type, balance_paise
        )
        VALUES (2, 'BUSINESS', 5000)
        """
    )

    connection.execute(
        """
        INSERT INTO merchants (
            merchant_id, merchant_name, category
        )
        VALUES (1, 'Test Merchant', 'Shopping')
        """
    )

    connection.commit()
    connection.close()

    def get_test_connection():
        test_connection = sqlite3.connect(database_path)
        test_connection.execute("PRAGMA foreign_keys = ON")
        return test_connection

    # Replace the application's database connections
    # with connections to the temporary test database.
    monkeypatch.setattr(
        account_repository,
        "get_connection",
        get_test_connection,
    )

    monkeypatch.setattr(
        account_service,
        "get_connection",
        get_test_connection,
    )

    monkeypatch.setattr(
        fraud_service,
        "get_connection",
        get_test_connection,
    )

    return {
        "connect": get_test_connection,
        "savings_id": 1,
        "business_id": 2,
        "merchant_id": 1,
    }
