
import random
from datetime import datetime

from faker import Faker

from app.database.connection import get_connection


CUSTOMER_COUNT = 100
TRANSACTION_COUNT = 1000

RANDOM_SEED = 2026

fake = Faker()
fake.seed_instance(RANDOM_SEED)

random_generator = random.Random(RANDOM_SEED)


def create_synthetic_customers_and_accounts(connection):
    account_ids = []

    for number in range(1, CUSTOMER_COUNT + 1):
        name = fake.name()
        email = f"synthetic{number:04d}@walletwise.example"
        phone = f"810{number:07d}"

        connection.execute(
            """
            INSERT OR IGNORE INTO customers (
                full_name,
                email,
                phone
            )
            VALUES (?, ?, ?)
            """,
            (name, email, phone),
        )

        customer = connection.execute(
            """
            SELECT customer_id
            FROM customers
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if customer is None:
            raise RuntimeError(
                f"Could not find synthetic customer {email}."
            )

        customer_id = customer[0]

        existing_account = connection.execute(
            """
            SELECT a.account_id
            FROM accounts a
            JOIN customer_accounts ca
                ON a.account_id = ca.account_id
            WHERE ca.customer_id = ?
            LIMIT 1
            """,
            (customer_id,),
        ).fetchone()

        if existing_account is None:
            account_type = random_generator.choice(
                ["SAVINGS", "BUSINESS"]
            )

            starting_balance = random_generator.randint(
                100000,
                500000,
            )

            cursor = connection.execute(
                """
                INSERT INTO accounts (
                    account_type,
                    balance_paise
                )
                VALUES (?, ?)
                """,
                (account_type, starting_balance),
            )

            account_id = cursor.lastrowid

            connection.execute(
                """
                INSERT INTO customer_accounts (
                    customer_id,
                    account_id
                )
                VALUES (?, ?)
                """,
                (customer_id, account_id),
            )

        else:
            account_id = existing_account[0]

        account_ids.append(account_id)

    return account_ids


def generate_transactions(connection, account_ids, merchant_ids):
    balances = {}

    for account_id in account_ids:
        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        balances[account_id] = result[0]

    inserted = 0
    skipped = 0
    successful = 0
    failed = 0

    transaction_types = [
        "DEPOSIT",
        "WITHDRAWAL",
        "PAYMENT",
        "TRANSFER",
    ]

    transaction_weights = [15, 20, 45, 20]

    for number in range(1, TRANSACTION_COUNT + 1):
        external_reference = f"WW-SYN-{number:06d}"

        transaction_type = random_generator.choices(
            transaction_types,
            weights=transaction_weights,
            k=1,
        )[0]

        source_account_id = random_generator.choice(account_ids)

        amount_paise = random_generator.randint(
            5000,
            100000,
        )

        transaction_date = fake.date_time_between(
            start_date="-30d",
            end_date="now",
        ).isoformat(timespec="seconds")

        merchant_id = None
        destination_account_id = None

        if transaction_type == "PAYMENT":
            merchant_id = random_generator.choice(merchant_ids)

        elif transaction_type == "TRANSFER":
            destination_options = [
                account_id
                for account_id in account_ids
                if account_id != source_account_id
            ]

            destination_account_id = random_generator.choice(
                destination_options
            )

        existing = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE external_reference = ?
            """,
            (external_reference,),
        ).fetchone()

        if existing is not None:
            skipped += 1
            continue

        forced_failure = random_generator.random() < 0.08

        status = "SUCCESS"

        if forced_failure:
            status = "FAILED"

        elif transaction_type in (
            "WITHDRAWAL",
            "PAYMENT",
            "TRANSFER",
        ):
            if balances[source_account_id] < amount_paise:
                status = "FAILED"

        if status == "SUCCESS":
            if transaction_type == "DEPOSIT":
                balances[source_account_id] += amount_paise

            elif transaction_type in (
                "WITHDRAWAL",
                "PAYMENT",
            ):
                balances[source_account_id] -= amount_paise

            elif transaction_type == "TRANSFER":
                balances[source_account_id] -= amount_paise
                balances[destination_account_id] += amount_paise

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
                source_account_id,
                destination_account_id,
                merchant_id,
                amount_paise,
                "INR",
                None,
                amount_paise,
                status,
                transaction_date,
            ),
        )

        inserted += 1

        if status == "SUCCESS":
            successful += 1
        else:
            failed += 1

    # Persist the final balances calculated from successful transactions.
    for account_id, balance_paise in balances.items():
        connection.execute(
            """
            UPDATE accounts
            SET balance_paise = ?
            WHERE account_id = ?
            """,
            (balance_paise, account_id),
        )

    return inserted, skipped, successful, failed


def generate_synthetic_data():
    connection = get_connection()

    try:
        connection.execute("BEGIN")

        account_ids = create_synthetic_customers_and_accounts(
            connection
        )

        merchant_rows = connection.execute(
            """
            SELECT merchant_id
            FROM merchants
            ORDER BY merchant_id
            """
        ).fetchall()

        merchant_ids = [row[0] for row in merchant_rows]

        if not merchant_ids:
            raise RuntimeError(
                "No merchants found. Run the merchant seed script first."
            )

        inserted, skipped, successful, failed = (
            generate_transactions(
                connection,
                account_ids,
                merchant_ids,
            )
        )

        connection.commit()

        print("\nSYNTHETIC DATA GENERATION COMPLETED")
        print("-" * 45)
        print(f"Synthetic customers: {CUSTOMER_COUNT}")
        print(f"Synthetic accounts: {len(account_ids)}")
        print(f"New transactions: {inserted}")
        print(f"Existing transactions skipped: {skipped}")
        print(f"Successful transactions: {successful}")
        print(f"Failed transactions: {failed}")

        total = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE external_reference LIKE 'WW-SYN-%'
            """
        ).fetchone()[0]

        print(f"Total synthetic transaction records: {total}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    generate_synthetic_data()
