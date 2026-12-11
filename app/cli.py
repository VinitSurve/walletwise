
import sqlite3
from decimal import Decimal, InvalidOperation

from app.database.connection import get_connection
from app.services.account_service import (
    create_customer,
    update_customer,
    delete_customer,
    create_account,
    update_account_status,
    delete_account,
    deposit,
    withdraw,
    transfer,
    pay_merchant,
)
from app.services.fraud_service import (
    get_all_alerts,
    update_alert_status,
)


def read_id(prompt):
    value = input(prompt).strip()

    try:
        result = int(value)
    except ValueError:
        raise ValueError("Please enter a valid numeric ID.")

    if result <= 0:
        raise ValueError("ID must be greater than zero.")

    return result


def read_amount():
    value = input("Enter amount in rupees: ").strip()

    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise ValueError("Please enter a valid amount.")

    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be greater than zero.")

    if amount.as_tuple().exponent < -2:
        raise ValueError("Amount can have at most two decimal places.")

    return int(amount * 100)


def show_customers():
    connection = get_connection()

    try:
        customers = connection.execute(
            """
            SELECT customer_id, full_name, email, phone
            FROM customers
            ORDER BY customer_id
            """
        ).fetchall()

        print("\nCUSTOMERS")
        print("-" * 75)

        if not customers:
            print("No customers found.")
            return

        for customer in customers:
            print(
                f"ID: {customer[0]} | "
                f"Name: {customer[1]} | "
                f"Email: {customer[2]} | "
                f"Phone: {customer[3]}"
            )

    finally:
        connection.close()


def show_accounts():
    connection = get_connection()

    try:
        accounts = connection.execute(
            """
            SELECT
                a.account_id,
                a.account_type,
                a.balance_paise,
                a.status,
                GROUP_CONCAT(c.full_name, ', ')
            FROM accounts a
            LEFT JOIN customer_accounts ca
                ON a.account_id = ca.account_id
            LEFT JOIN customers c
                ON ca.customer_id = c.customer_id
            GROUP BY a.account_id
            ORDER BY a.account_id
            """
        ).fetchall()

        print("\nACCOUNTS")
        print("-" * 75)

        if not accounts:
            print("No accounts found.")
            return

        for account in accounts:
            owners = account[4] or "No owner linked"

            print(
                f"Account ID: {account[0]} | "
                f"Type: {account[1]} | "
                f"Balance: ₹{account[2] / 100:.2f} | "
                f"Status: {account[3]} | "
                f"Owners: {owners}"
            )

    finally:
        connection.close()


def show_merchants():
    connection = get_connection()

    try:
        merchants = connection.execute(
            """
            SELECT merchant_id, merchant_name, category
            FROM merchants
            ORDER BY merchant_id
            """
        ).fetchall()

        print("\nMERCHANTS")
        print("-" * 50)

        if not merchants:
            print("No merchants found.")
            return

        for merchant in merchants:
            print(
                f"ID: {merchant[0]} | "
                f"Name: {merchant[1]} | "
                f"Category: {merchant[2]}"
            )

    finally:
        connection.close()


def show_transactions():
    connection = get_connection()

    try:
        transactions = connection.execute(
            """
            SELECT
                t.transaction_id,
                t.external_reference,
                t.transaction_type,
                t.source_account_id,
                t.destination_account_id,
                m.merchant_name,
                t.amount_minor,
                t.currency,
                t.amount_inr_paise,
                t.status,
                t.transaction_date
            FROM transactions t
            LEFT JOIN merchants m
                ON t.merchant_id = m.merchant_id
            ORDER BY t.transaction_id DESC
            """
        ).fetchall()

        print("\nTRANSACTION HISTORY")
        print("-" * 100)

        if not transactions:
            print("No transactions found.")
            return

        for transaction in transactions:
            print(f"Transaction ID: {transaction[0]}")
            print(f"Reference: {transaction[1]}")
            print(f"Type: {transaction[2]}")
            print(f"Source Account: {transaction[3]}")
            print(f"Destination Account: {transaction[4] or '-'}")
            print(f"Merchant: {transaction[5] or '-'}")
            print(
                f"Original Amount: "
                f"{transaction[6] / 100:.2f} {transaction[7]}"
            )

            if transaction[8] is not None:
                print(
                    f"INR Amount: "
                    f"₹{transaction[8] / 100:.2f}"
                )

            print(f"Status: {transaction[9]}")
            print(f"Date: {transaction[10]}")
            print("-" * 100)

    finally:
        connection.close()


def show_fraud_alerts():
    alerts = get_all_alerts()

    print("\nFRAUD ALERTS")
    print("-" * 75)

    if not alerts:
        print("No fraud alerts found.")
        return

    for alert in alerts:
        print(f"Alert ID: {alert[0]}")
        print(f"Transaction ID: {alert[1]}")
        print(f"Alert Type: {alert[2]}")
        print(f"Description: {alert[3]}")
        print(f"Severity: {alert[4]}")
        print(f"Status: {alert[5]}")
        print(f"Created At: {alert[6]}")
        print("-" * 75)


def handle_deposit():
    account_id = read_id("Enter account ID: ")
    amount_paise = read_amount()

    new_balance = deposit(account_id, amount_paise)

    print(
        f"Deposit successful. "
        f"New balance: ₹{new_balance / 100:.2f}"
    )


def handle_withdrawal():
    account_id = read_id("Enter account ID: ")
    amount_paise = read_amount()

    new_balance = withdraw(account_id, amount_paise)

    print(
        f"Withdrawal successful. "
        f"New balance: ₹{new_balance / 100:.2f}"
    )


def handle_transfer():
    source_id = read_id("Enter source account ID: ")
    destination_id = read_id("Enter destination account ID: ")
    amount_paise = read_amount()

    transfer(source_id, destination_id, amount_paise)

    print("Transfer completed successfully.")


def handle_merchant_payment():
    show_merchants()

    account_id = read_id("\nEnter your account ID: ")
    merchant_id = read_id("Enter merchant ID: ")
    amount_paise = read_amount()

    reference = pay_merchant(
        account_id,
        merchant_id,
        amount_paise,
    )

    print("Merchant payment completed successfully.")
    print(f"Transaction reference: {reference}")


def handle_alert_status_update():
    show_fraud_alerts()

    alert_id = read_id("\nEnter alert ID: ")

    print("\nAvailable statuses:")
    print("1. INVESTIGATING")
    print("2. RESOLVED")
    print("3. DISMISSED")

    choices = {
        "1": "INVESTIGATING",
        "2": "RESOLVED",
        "3": "DISMISSED",
    }

    choice = input("Choose new status: ").strip()

    if choice not in choices:
        raise ValueError("Invalid status choice.")

    new_status = update_alert_status(
        alert_id,
        choices[choice],
    )

    print(f"Alert status updated to {new_status}.")


def handle_register_customer():
    full_name = input("Enter customer full name: ")
    email = input("Enter customer email: ")
    phone = input("Enter customer phone (digits only): ")

    customer_id = create_customer(full_name, email, phone)
    print(f"Customer registered successfully. Customer ID: {customer_id}")


def handle_create_account():
    customer_id = read_id("Enter customer ID: ")

    print("Account types: 1. SAVINGS  2. BUSINESS")
    type_choice = input("Choose account type (1 or 2): ").strip()
    type_map = {"1": "SAVINGS", "2": "BUSINESS"}

    if type_choice not in type_map:
        raise ValueError("Invalid account type choice.")

    opening_raw = input(
        "Enter opening balance in rupees (press Enter for 0): "
    ).strip()

    if not opening_raw:
        initial_balance_paise = 0
    else:
        try:
            amount = Decimal(opening_raw)
        except InvalidOperation:
            raise ValueError("Please enter a valid amount.")

        if not amount.is_finite() or amount < 0:
            raise ValueError("Opening balance cannot be negative.")

        if amount.as_tuple().exponent < -2:
            raise ValueError("Amount can have at most two decimal places.")

        initial_balance_paise = int(amount * 100)

    account_id = create_account(
        customer_id,
        type_map[type_choice],
        initial_balance_paise,
    )
    print(f"Account created successfully. Account ID: {account_id}")


def handle_update_customer():
    customer_id = read_id("Enter customer ID: ")
    print("Leave a field blank to keep the existing value.")
    full_name = input("New full name: ")
    email = input("New email: ")
    phone = input("New phone: ")

    update_customer(customer_id, full_name, email, phone)
    print("Customer details updated successfully.")


def handle_update_account_status():
    account_id = read_id("Enter account ID: ")
    print("\nAvailable account statuses:")
    print("1. ACTIVE")
    print("2. FROZEN")
    print("3. CLOSED")

    choices = {
        "1": "ACTIVE",
        "2": "FROZEN",
        "3": "CLOSED",
    }
    choice = input("Choose new status: ").strip()

    if choice not in choices:
        raise ValueError("Invalid status choice.")

    updated = update_account_status(account_id, choices[choice])
    print(f"Account status updated to {updated}.")


def handle_delete_customer():
    customer_id = read_id("Enter customer ID to delete: ")
    delete_customer(customer_id)
    print("Customer deleted successfully.")


def handle_delete_account():
    account_id = read_id("Enter account ID to delete: ")
    delete_account(account_id)
    print("Account deleted successfully.")


def display_menu():
    print("\n" + "=" * 40)
    print("             WALLETWISE")
    print("       Digital Wallet System")
    print("=" * 40)
    print("1.  View Customers")
    print("2.  View Accounts")
    print("3.  Deposit Money")
    print("4.  Withdraw Money")
    print("5.  Transfer Money")
    print("6.  Pay Merchant")
    print("7.  View Transaction History")
    print("8.  View Fraud Alerts")
    print("9.  Update Fraud Alert Status")
    print("10. Register Customer")
    print("11. Create Wallet Account")
    print("12. Update Customer Details")
    print("13. Update Account Status")
    print("14. Delete Unused Customer")
    print("15. Delete Unused Account")
    print("0.  Exit")
    print("=" * 40)


def run_cli():
    actions = {
        "1": show_customers,
        "2": show_accounts,
        "3": handle_deposit,
        "4": handle_withdrawal,
        "5": handle_transfer,
        "6": handle_merchant_payment,
        "7": show_transactions,
        "8": show_fraud_alerts,
        "9": handle_alert_status_update,
        "10": handle_register_customer,
        "11": handle_create_account,
        "12": handle_update_customer,
        "13": handle_update_account_status,
        "14": handle_delete_customer,
        "15": handle_delete_account,
    }

    while True:
        display_menu()
        try:
            choice = input("Enter your choice: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nOperation cancelled.")
            break

        if choice == "0":
            print("Thank you for using WalletWise.")
            break

        action = actions.get(choice)

        if action is None:
            print("Invalid choice. Please select a valid menu option.")
            continue

        try:
            action()
        except ValueError as error:
            print(f"Operation failed: {error}")
        except sqlite3.Error as error:
            print(f"Database error: {error}")
        except (KeyboardInterrupt, EOFError):
            print("\nOperation cancelled.")
            break
