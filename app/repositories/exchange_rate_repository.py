import sqlite3
from decimal import Decimal


def get_exchange_rate(base_currency, quote_currency, requested_date):
    """
    Retrieve a previously stored exchange rate.

    Returns a dictionary if found, otherwise None.
    """
    from app.database.connection import get_connection

    connection = get_connection()

    try:
        row = connection.execute(
            """
            SELECT
                base_currency,
                quote_currency,
                requested_date,
                rate_date,
                exchange_rate,
                provider
            FROM exchange_rates
            WHERE base_currency = ?
              AND quote_currency = ?
              AND requested_date = ?
            """,
            (
                base_currency.upper(),
                quote_currency.upper(),
                requested_date,
            ),
        ).fetchone()

        if row is None:
            return None

        return {
            "base_currency": row[0],
            "quote_currency": row[1],
            "requested_date": row[2],
            "rate_date": row[3],
            "exchange_rate": Decimal(str(row[4])),
            "provider": row[5],
        }

    finally:
        connection.close()


def save_exchange_rate(rate_data):
    """
    Save an exchange rate.

    Existing currency/date combinations are not duplicated.
    Returns the stored exchange rate.
    """
    from app.database.connection import get_connection

    connection = get_connection()

    try:
        with connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO exchange_rates (
                    base_currency,
                    quote_currency,
                    requested_date,
                    rate_date,
                    exchange_rate,
                    provider
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    rate_data["base"],
                    rate_data["quote"],
                    rate_data["requested_date"],
                    rate_data["rate_date"],
                    float(rate_data["rate"]),
                    "Frankfurter",
                ),
            )

        return get_exchange_rate(
            rate_data["base"],
            rate_data["quote"],
            rate_data["requested_date"],
        )

    except sqlite3.Error:
        connection.rollback()
        raise

    finally:
        connection.close()
