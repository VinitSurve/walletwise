
import uuid
from datetime import datetime

from app.database.connection import get_connection


def validate_amount(amount_paise):
    if not isinstance(amount_paise, int) or amount_paise <= 0:
        raise ValueError("Amount must be a positive integer in paise.")


def deposit(account_id, amount_paise):
    validate_amount(amount_paise)

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise + ?
            WHERE account_id = ? AND status = 'ACTIVE'
            """,
            (amount_paise, account_id),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Account not found or account is not active."
            )

        connection.commit()

        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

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

        connection.commit()

        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        return result[0]

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def transfer(source_account_id, destination_account_id, amount_paise):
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
                "Source account not found, inactive, or insufficient balance."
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

        external_reference = f"WW-{uuid.uuid4().hex[:12].upper()}"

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
        # Check whether the merchant exists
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

        # Deduct money from the customer's wallet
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

        # Generate a unique payment reference
        external_reference = f"WW-{uuid.uuid4().hex[:12].upper()}"

        # Save the merchant payment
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

        # Save the balance deduction and payment record together
        connection.commit()

        return external_reference

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
