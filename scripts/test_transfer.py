import uuid
from datetime import datetime
from app.services.account_service import transfer
from app.database.connection import get_connection


def show_balances():
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT account_id, account_type, balance_paise
            FROM accounts
            ORDER BY account_id
            """
        ).fetchall()

        for account_id, account_type, balance in rows:
            print(
                f"Account {account_id} ({account_type}): "
                f"₹{balance / 100:.2f}"
            )

    finally:
        connection.close()


def main():
    print("BEFORE TRANSFER")
    show_balances()

    try:
        transfer(1, 2, 50000)
        print("\n₹500 transferred successfully!")

    except ValueError as error:
        print(f"\nTransfer failed: {error}")

    print("\nAFTER TRANSFER")
    show_balances()


if __name__ == "__main__":
    main()
