from app.database.connection import get_connection


def main():
    connection = get_connection()

    try:
        # Check existing records before adding validation.
        invalid_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE
                (
                    currency = 'INR'
                    AND (
                        exchange_rate IS NOT NULL
                        OR amount_inr_paise IS NULL
                        OR amount_inr_paise != amount_minor
                    )
                )
                OR
                (
                    currency != 'INR'
                    AND (
                        exchange_rate IS NULL
                        OR exchange_rate <= 0
                        OR amount_inr_paise IS NULL
                        OR amount_inr_paise <= 0
                    )
                )
            """
        ).fetchone()[0]

        if invalid_count:
            raise RuntimeError(
                f"Migration stopped: {invalid_count} invalid "
                "existing transaction(s) found."
            )

        with connection:
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS
                trg_validate_transaction_fx_insert
                BEFORE INSERT ON transactions
                WHEN
                    (
                        NEW.currency = 'INR'
                        AND (
                            NEW.exchange_rate IS NOT NULL
                            OR NEW.amount_inr_paise IS NULL
                            OR NEW.amount_inr_paise != NEW.amount_minor
                        )
                    )
                    OR
                    (
                        NEW.currency != 'INR'
                        AND (
                            NEW.exchange_rate IS NULL
                            OR NEW.exchange_rate <= 0
                            OR NEW.amount_inr_paise IS NULL
                            OR NEW.amount_inr_paise <= 0
                        )
                    )
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Invalid transaction currency conversion'
                    );
                END;
                """
            )

            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS
                trg_validate_transaction_fx_update
                BEFORE UPDATE OF
                    currency,
                    amount_minor,
                    exchange_rate,
                    amount_inr_paise
                ON transactions
                WHEN
                    (
                        NEW.currency = 'INR'
                        AND (
                            NEW.exchange_rate IS NOT NULL
                            OR NEW.amount_inr_paise IS NULL
                            OR NEW.amount_inr_paise != NEW.amount_minor
                        )
                    )
                    OR
                    (
                        NEW.currency != 'INR'
                        AND (
                            NEW.exchange_rate IS NULL
                            OR NEW.exchange_rate <= 0
                            OR NEW.amount_inr_paise IS NULL
                            OR NEW.amount_inr_paise <= 0
                        )
                    )
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Invalid transaction currency conversion'
                    );
                END;
                """
            )

        print("\nTRANSACTION FX VALIDATION MIGRATION")
        print("=" * 45)
        print("Existing transactions checked:", "PASSED")
        print("INSERT validation trigger: CREATED")
        print("UPDATE validation trigger: CREATED")
        print("\nMIGRATION COMPLETED SUCCESSFULLY")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
