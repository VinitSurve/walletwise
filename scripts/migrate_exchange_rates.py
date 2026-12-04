
from pathlib import Path

from app.database.connection import get_connection


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SCHEMA_FILE = (
    PROJECT_ROOT
    / "app"
    / "etl"
    / "exchange_rates.sql"
)


def migrate_exchange_rates():
    """Create the exchange_rates table if it does not exist."""

    if not SCHEMA_FILE.exists():
        raise FileNotFoundError(
            f"Exchange rate schema not found: {SCHEMA_FILE}"
        )

    sql_content = SCHEMA_FILE.read_text(
        encoding="utf-8"
    )

    connection = get_connection()

    try:
        connection.executescript(sql_content)
        connection.commit()

        print("EXCHANGE RATE MIGRATION COMPLETED")
        print("-" * 45)

        table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name = 'exchange_rates'
            """
        ).fetchone()

        if table:
            print("Table created: exchange_rates")
        else:
            raise RuntimeError(
                "Exchange rates table was not created."
            )

        columns = connection.execute(
            "PRAGMA table_info(exchange_rates)"
        ).fetchall()

        print("\nTABLE COLUMNS")

        for column in columns:
            print(
                f"{column[1]} | "
                f"{column[2]} | "
                f"NOT NULL: {bool(column[3])}"
            )

    finally:
        connection.close()


if __name__ == "__main__":
    migrate_exchange_rates()
