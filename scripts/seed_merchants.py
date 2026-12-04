
from app.database.connection import get_connection


MERCHANTS = [
    ("Amazon", "E-COMMERCE", "amazon@example.com"),
    ("Flipkart", "E-COMMERCE", "flipkart@example.com"),
    ("Swiggy", "FOOD", "swiggy@example.com"),
    ("Zomato", "FOOD", "zomato@example.com"),
    ("Uber", "TRANSPORT", "uber@example.com"),
    ("Netflix", "ENTERTAINMENT", "netflix@example.com"),
    ("Reliance Digital", "ELECTRONICS", "reliance@example.com"),
    ("DMart", "GROCERY", "dmart@example.com"),
    ("BookMyShow", "ENTERTAINMENT", "bookmyshow@example.com"),
    ("Myntra", "FASHION", "myntra@example.com"),
]


def seed_merchants():
    connection = get_connection()

    try:
        connection.executemany(
            """
            INSERT INTO merchants (
                merchant_name,
                category,
                email
            )
            VALUES (?, ?, ?)
            ON CONFLICT(email) DO NOTHING
            """,
            MERCHANTS,
        )

        connection.commit()

        print("Merchant seeding completed.")

        rows = connection.execute(
            """
            SELECT merchant_id, merchant_name, category
            FROM merchants
            ORDER BY merchant_id
            """
        ).fetchall()

        for merchant in rows:
            print(merchant)

    except Exception as error:
        connection.rollback()
        print(f"Error: {error}")

    finally:
        connection.close()


if __name__ == "__main__":
    seed_merchants()
