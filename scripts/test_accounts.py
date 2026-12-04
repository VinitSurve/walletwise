
from app.database.connection import get_connection


def create_customer(connection, name, email, phone):
    cursor = connection.execute(
        """
        INSERT INTO customers (full_name, email, phone)
        VALUES (?, ?, ?)
        """,
        (name, email, phone),
    )

    return cursor.lastrowid


def create_account(connection, account_type, balance_paise):
    cursor = connection.execute(
        """
        INSERT INTO accounts (account_type, balance_paise)
        VALUES (?, ?)
        """,
        (account_type, balance_paise),
    )

    return cursor.lastrowid


def link_customer_to_account(connection, customer_id, account_id):
    connection.execute(
        """
        INSERT INTO customer_accounts (customer_id, account_id)
        VALUES (?, ?)
        """,
        (customer_id, account_id),
    )


def main():
    connection = get_connection()

    try:
        # Create two customers
        customer1 = create_customer(
            connection,
            "Amit Verma",
            "amit@example.com",
            "9000000002",
        )

        customer2 = create_customer(
            connection,
            "Priya Sharma",
            "priya@example.com",
            "9000000003",
        )

        # Create two accounts
        savings_account = create_account(
            connection, "SAVINGS", 500000
        )

        business_account = create_account(
            connection, "BUSINESS", 1500000
        )

        # Link customers to accounts
        link_customer_to_account(
            connection, customer1, savings_account
        )

        # Joint ownership: both customers share this account
        link_customer_to_account(
            connection, customer1, business_account
        )

        link_customer_to_account(
            connection, customer2, business_account
        )

        connection.commit()

        print("Customers and accounts created successfully!")

    except Exception as error:
        connection.rollback()
        print(f"Error: {error}")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
