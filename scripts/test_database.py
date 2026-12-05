from app.database.connection import get_connection


def test_database():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO customers (full_name, email, phone)
            VALUES (?, ?, ?)
            """,
            ("Rahul Sharma", "rahul@example.com", "9876543210"),
        )

        connection.commit()

        print("Customer inserted successfully!")

        cursor.execute(
            "SELECT * FROM customers"
        )

        for customer in cursor.fetchall():
            print(customer)

    except Exception as error:
        connection.rollback()
        print(f"Error: {error}")

    finally:
        connection.close()


if __name__ == "__main__":
    test_database()
