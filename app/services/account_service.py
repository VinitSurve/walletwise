
import sqlite3
import uuid
from datetime import datetime

from app.database.connection import get_connection

VALID_ACCOUNT_TYPES = {"SAVINGS", "BUSINESS"}
VALID_ACCOUNT_STATUSES = {"ACTIVE", "FROZEN", "CLOSED"}


def _validate_customer_fields(full_name, email, phone):
    full_name = (full_name or "").strip()
    email = (email or "").strip()
    phone = (phone or "").strip()

    if not full_name:
        raise ValueError("Customer name cannot be empty.")

    if not email or "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Please enter a valid email address.")

    if not phone.isdigit() or not (7 <= len(phone) <= 15):
        raise ValueError("Phone number must contain 7 to 15 digits.")

    return full_name, email, phone


def create_customer(full_name, email, phone):
    full_name, email, phone = _validate_customer_fields(
        full_name,
        email,
        phone,
    )

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO customers (full_name, email, phone)
            VALUES (?, ?, ?)
            """,
            (full_name, email, phone),
        )
        connection.commit()
        return cursor.lastrowid

    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError(
            "A customer with that email or phone already exists."
        ) from None

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def update_customer(
    customer_id,
    full_name=None,
    email=None,
    phone=None,
):
    connection = get_connection()

    try:
        existing = connection.execute(
            """
            SELECT full_name, email, phone
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()

        if existing is None:
            raise ValueError("Customer does not exist.")

        new_name = (
            full_name.strip()
            if full_name is not None and full_name.strip()
            else existing[0]
        )
        new_email = (
            email.strip()
            if email is not None and email.strip()
            else existing[1]
        )
        new_phone = (
            phone.strip()
            if phone is not None and phone.strip()
            else existing[2]
        )

        new_name, new_email, new_phone = _validate_customer_fields(
            new_name,
            new_email,
            new_phone,
        )

        connection.execute(
            """
            UPDATE customers
            SET full_name = ?, email = ?, phone = ?
            WHERE customer_id = ?
            """,
            (new_name, new_email, new_phone, customer_id),
        )
        connection.commit()

    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError(
            "A customer with that email or phone already exists."
        ) from None

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def delete_customer(customer_id):
    connection = get_connection()

    try:
        existing = connection.execute(
            """
            SELECT customer_id
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()

        if existing is None:
            raise ValueError("Customer does not exist.")

        linked_accounts = connection.execute(
            """
            SELECT COUNT(*)
            FROM customer_accounts
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()[0]

        if linked_accounts > 0:
            raise ValueError(
                "Cannot delete customer linked to existing accounts."
            )

        connection.execute(
            """
            DELETE FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        )
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def create_account(
    customer_id,
    account_type,
    initial_balance_paise=0,
):
    account_type = (account_type or "").strip().upper()

    if account_type not in VALID_ACCOUNT_TYPES:
        raise ValueError("Account type must be SAVINGS or BUSINESS.")

    if (
        not isinstance(initial_balance_paise, int)
        or isinstance(initial_balance_paise, bool)
        or initial_balance_paise < 0
    ):
        raise ValueError(
            "Initial balance must be a non-negative integer in paise."
        )

    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT customer_id
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()

        if customer is None:
            raise ValueError("Customer does not exist.")

        cursor = connection.execute(
            """
            INSERT INTO accounts (account_type, balance_paise)
            VALUES (?, ?)
            """,
            (account_type, initial_balance_paise),
        )
        account_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO customer_accounts (customer_id, account_id)
            VALUES (?, ?)
            """,
            (customer_id, account_id),
        )

        if initial_balance_paise > 0:
            _record_inr_transaction(
                connection,
                "DEPOSIT",
                account_id,
                initial_balance_paise,
            )

        connection.commit()
        return account_id

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def update_account_status(account_id, new_status):
    new_status = (new_status or "").strip().upper()

    if new_status not in VALID_ACCOUNT_STATUSES:
        raise ValueError(
            "Account status must be ACTIVE, FROZEN, or CLOSED."
        )

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE accounts
            SET status = ?
            WHERE account_id = ?
            """,
            (new_status, account_id),
        )

        if cursor.rowcount != 1:
            raise ValueError("Account does not exist.")

        connection.commit()
        return new_status

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def delete_account(account_id):
    connection = get_connection()

    try:
        account = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        if account is None:
            raise ValueError("Account does not exist.")

        if account[0] != 0:
            raise ValueError(
                "Cannot delete account with a non-zero balance."
            )

        transaction_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE source_account_id = ?
               OR destination_account_id = ?
            """,
            (account_id, account_id),
        ).fetchone()[0]

        if transaction_count > 0:
            raise ValueError(
                "Cannot delete account with existing transaction history."
            )

        connection.execute(
            """
            DELETE FROM customer_accounts
            WHERE account_id = ?
            """,
            (account_id,),
        )
        connection.execute(
            """
            DELETE FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        )
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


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
