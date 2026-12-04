
import sqlite3

from app.database.connection import get_connection


def test_constraints():
    connection = get_connection()

    tests = [
        (
            "Duplicate email",
            """
            INSERT INTO customers (full_name, email, phone)
            VALUES (?, ?, ?)
            """,
            ("Test User", "rahul@example.com", "9000000001"),
        ),
        (
            "Duplicate phone",
            """
            INSERT INTO customers (full_name, email, phone)
            VALUES (?, ?, ?)
            """,
            ("Test User", "test@example.com", "9876543210"),
        ),
        (
            "Negative account balance",
            """
            INSERT INTO accounts (account_type, balance_paise)
            VALUES (?, ?)
            """,
            ("SAVINGS", -500),
        ),
    ]

    try:
        for test_name, query, values in tests:
            try:
                connection.execute(query, values)
                connection.commit()
                print(f"FAILED: {test_name} was accepted")

            except sqlite3.IntegrityError:
                connection.rollback()
                print(f"PASSED: {test_name} was rejected")

    finally:
        connection.close()


if __name__ == "__main__":
    test_constraints()
