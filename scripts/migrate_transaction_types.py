
from app.database.connection import get_connection


def migrate_transaction_types():
    connection = get_connection()

    try:
        connection.execute("PRAGMA foreign_keys = OFF")

        table_info = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'transactions'
            """
        ).fetchone()

        if table_info is None:
            raise RuntimeError("Transactions table does not exist.")

        existing_schema = table_info[0]

        if (
            "'DEPOSIT'" in existing_schema
            and "'WITHDRAWAL'" in existing_schema
        ):
            print("Transaction types are already updated.")
            return

        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            CREATE TABLE transactions_new (
                transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_reference TEXT NOT NULL UNIQUE,
                transaction_type TEXT NOT NULL
                    CHECK (
                        transaction_type IN (
                            'PAYMENT',
                            'TRANSFER',
                            'REFUND',
                            'DEPOSIT',
                            'WITHDRAWAL'
                        )
                    ),
                source_account_id INTEGER NOT NULL,
                destination_account_id INTEGER,
                merchant_id INTEGER,
                amount_minor INTEGER NOT NULL
                    CHECK (amount_minor > 0),
                currency TEXT NOT NULL
                    CHECK (currency IN ('INR', 'USD', 'EUR', 'GBP')),
                exchange_rate REAL,
                amount_inr_paise INTEGER,
                status TEXT NOT NULL
                    CHECK (
                        status IN (
                            'PENDING',
                            'SUCCESS',
                            'FAILED',
                            'REVERSED',
                            'CANCELLED'
                        )
                    ),
                transaction_date TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (source_account_id)
                    REFERENCES accounts(account_id),

                FOREIGN KEY (destination_account_id)
                    REFERENCES accounts(account_id),

                FOREIGN KEY (merchant_id)
                    REFERENCES merchants(merchant_id),

                CHECK (
                    (
                        transaction_type = 'PAYMENT'
                        AND merchant_id IS NOT NULL
                        AND destination_account_id IS NULL
                    )
                    OR
                    (
                        transaction_type = 'TRANSFER'
                        AND merchant_id IS NULL
                        AND destination_account_id IS NOT NULL
                        AND destination_account_id != source_account_id
                    )
                    OR
                    (
                        transaction_type = 'REFUND'
                        AND merchant_id IS NOT NULL
                        AND destination_account_id IS NULL
                    )
                    OR
                    (
                        transaction_type IN ('DEPOSIT', 'WITHDRAWAL')
                        AND merchant_id IS NULL
                        AND destination_account_id IS NULL
                    )
                ),

                CHECK (
                    (
                        currency = 'INR'
                        AND exchange_rate IS NULL
                        AND amount_inr_paise = amount_minor
                    )
                    OR
                    (
                        currency != 'INR'
                        AND exchange_rate > 0
                        AND amount_inr_paise > 0
                    )
                )
            )
            """
        )

        connection.execute(
            """
            INSERT INTO transactions_new (
                transaction_id,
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
                transaction_date,
                created_at
            )
            SELECT
                transaction_id,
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
                transaction_date,
                created_at
            FROM transactions
            """
        )

        connection.execute("DROP TABLE transactions")

        connection.execute(
            "ALTER TABLE transactions_new RENAME TO transactions"
        )

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise RuntimeError(
                f"Foreign key violations found: {violations}"
            )

        connection.commit()

        connection.execute("PRAGMA foreign_keys = ON")

        print("Database migration completed successfully.")
        print("Added transaction types: DEPOSIT and WITHDRAWAL.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.close()


if __name__ == "__main__":
    migrate_transaction_types()
