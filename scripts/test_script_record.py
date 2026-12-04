
from app.database.connection import get_connection


def main():
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT
                transaction_id,
                external_reference,
                transaction_type,
                source_account_id,
                destination_account_id,
                amount_minor,
                currency,
                status,
                transaction_date
            FROM transactions
            WHERE transaction_type = 'TRANSFER'
            ORDER BY transaction_id DESC
            """
        ).fetchall()

        if not rows:
            print("No transfer records found.")
            return

        print("TRANSFER HISTORY")

        for row in rows:
            (
                transaction_id,
                reference,
                transaction_type,
                source,
                destination,
                amount,
                currency,
                status,
                transaction_date,
            ) = row

            print(f"\nTransaction ID: {transaction_id}")
            print(f"Reference: {reference}")
            print(f"Type: {transaction_type}")
            print(f"From Account: {source}")
            print(f"To Account: {destination}")
            print(f"Amount: {amount / 100:.2f} {currency}")
            print(f"Status: {status}")
            print(f"Date: {transaction_date}")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
