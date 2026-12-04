from app.services.account_service import deposit, withdraw


def main():
    account_id = 1

    try:
        print("Initial balance: ₹5000.00")

        # Deposit ₹100
        balance = deposit(account_id, 10000)
        print(f"After deposit: ₹{balance / 100:.2f}")

        # Withdraw ₹100
        balance = withdraw(account_id, 10000)
        print(f"After withdrawal: ₹{balance / 100:.2f}")

        # Try an invalid withdrawal
        try:
            withdraw(account_id, 100000000)
        except ValueError as error:
            print(f"Withdrawal rejected: {error}")

    except ValueError as error:
        print(f"Operation failed: {error}")


if __name__ == "__main__":
    main()
