
import uuid
from datetime import datetime

from app.database.connection import get_connection


def validate_amount(amount_paise):
    if (
        not isinstance(amount_paise, int)
        or isinstance(amount_paise, bool)
        or amount_paise <= 0
    ):
        raise ValueError(
            "Amount must be a positive integer in paise."
        )


def _record_inr_transaction(
    connection,
    transaction_type,
    account_id,
    amount_paise,
):
    external_reference = (
        f"WW-{uuid.uuid4().hex[:12].upper()}"
    )

    connection.execute(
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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            external_reference,
            transaction_type,
            account_id,
            None,
            None,
            amount_paise,
            "INR",
            None,
            amount_paise,
            "SUCCESS",
            datetime.now().isoformat(timespec="seconds"),
        ),
    )

    return external_reference


def deposit(account_id, amount_paise):
    validate_amount(amount_paise)

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise + ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
            """,
            (amount_paise, account_id),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Account not found or account is not active."
            )

        _record_inr_transaction(
            connection,
            "DEPOSIT",
            account_id,
            amount_paise,
        )

        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        connection.commit()

        return result[0]

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def withdraw(account_id, amount_paise):
    validate_amount(amount_paise)

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise - ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
              AND balance_paise >= ?
            """,
            (amount_paise, account_id, amount_paise),
        )

        if cursor.rowcount != 1:
            account = connection.execute(
                """
                SELECT status, balance_paise
                FROM accounts
                WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()

            if account is None:
                raise ValueError("Account does not exist.")

            if account[0] != "ACTIVE":
                raise ValueError("Account is not active.")

            raise ValueError("Insufficient balance.")

        _record_inr_transaction(
            connection,
            "WITHDRAWAL",
            account_id,
            amount_paise,
        )

        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        connection.commit()

        return result[0]

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def transfer(
    source_account_id,
    destination_account_id,
    amount_paise,
):
    validate_amount(amount_paise)

    if source_account_id == destination_account_id:
        raise ValueError("Cannot transfer to the same account.")

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise - ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
              AND balance_paise >= ?
            """,
            (amount_paise, source_account_id, amount_paise),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Source account not found, inactive, "
                "or insufficient balance."
            )

        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise + ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
            """,
            (amount_paise, destination_account_id),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Destination account not found or inactive."
            )

        external_reference = (
            f"WW-{uuid.uuid4().hex[:12].upper()}"
        )

        connection.execute(
            """
            INSERT INTO transactions (
                external_reference,
                transaction_type,
                source_account_id,
                destination_account_id,
                amount_minor,
                currency,
                exchange_rate,
                amount_inr_paise,
                status,
                transaction_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                external_reference,
                "TRANSFER",
                source_account_id,
                destination_account_id,
                amount_paise,
                "INR",
                None,
                amount_paise,
                "SUCCESS",
                datetime.now().isoformat(timespec="seconds"),
            ),
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def pay_merchant(account_id, merchant_id, amount_paise):
    validate_amount(amount_paise)

    connection = get_connection()

    try:
        merchant = connection.execute(
            """
            SELECT merchant_id, merchant_name
            FROM merchants
            WHERE merchant_id = ?
            """,
            (merchant_id,),
        ).fetchone()

        if merchant is None:
            raise ValueError("Merchant does not exist.")

        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise - ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
              AND balance_paise >= ?
            """,
            (amount_paise, account_id, amount_paise),
        )

        if cursor.rowcount != 1:
            account = connection.execute(
                """
                SELECT status, balance_paise
                FROM accounts
                WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()

            if account is None:
                raise ValueError("Account does not exist.")

            if account[0] != "ACTIVE":
                raise ValueError("Account is not active.")

            raise ValueError("Insufficient balance.")

        external_reference = (
            f"WW-{uuid.uuid4().hex[:12].upper()}"
        )

        connection.execute(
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
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                external_reference,
                "PAYMENT",
                account_id,
                None,
                merchant_id,
                amount_paise,
                "INR",
                None,
                amount_paise,
                "SUCCESS",
                datetime.now().isoformat(timespec="seconds"),
            ),
        )

        connection.commit()

        return external_reference

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
