
from app.database.connection import get_connection
from app.services.account_service import pay_merchant


def show_balance(account_id):
    connection = get_connection()

    try:
        result = connection.execute(
            """
            SELECT balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        if result is None:
            print("Account not found.")
            return

        print(f"Current balance: ₹{result[0] / 100:.2f}")

    finally:
        connection.close()


def main():
    account_id = 1
    merchant_id = 1
    amount_paise = 25000  # ₹250

    print("BEFORE PAYMENT")
    show_balance(account_id)

    try:
        reference = pay_merchant(
            account_id,
            merchant_id,
            amount_paise,
        )

        print("\nPayment successful!")
        print(f"Transaction reference: {reference}")

    except ValueError as error:
        print(f"\nPayment failed: {error}")

    print("\nAFTER PAYMENT")
    show_balance(account_id)


if __name__ == "__main__":
    main()
