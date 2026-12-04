
from app.database.connection import get_connection


NEW_MERCHANTS = [
    ("Croma", "ELECTRONICS", "croma@walletwise.example"),
    ("Ajio", "FASHION", "ajio@walletwise.example"),
    ("BigBasket", "GROCERY", "bigbasket@walletwise.example"),
    ("Zepto", "GROCERY", "zepto@walletwise.example"),
    ("PVR Cinemas", "ENTERTAINMENT", "pvr@walletwise.example"),
    ("Ola", "TRANSPORT", "ola@walletwise.example"),
    ("Rapido", "TRANSPORT", "rapido@walletwise.example"),
    ("Dominos", "FOOD", "dominos@walletwise.example"),
    ("Pizza Hut", "FOOD", "pizzahut@walletwise.example"),
    ("Myntra Beauty", "FASHION", "myntrabeauty@walletwise.example"),
    ("Apple Store", "ELECTRONICS", "apple@walletwise.example"),
    ("Sony Center", "ELECTRONICS", "sony@walletwise.example"),
    ("Coursera", "EDUCATION", "coursera@walletwise.example"),
    ("Udemy", "EDUCATION", "udemy@walletwise.example"),
    ("MakeMyTrip", "TRAVEL", "makemytrip@walletwise.example"),
]


def expand_merchants():
    connection = get_connection()

    try:
        connection.execute("BEGIN")

        for name, category, email in NEW_MERCHANTS:
            connection.execute(
                """
                INSERT OR IGNORE INTO merchants (
                    merchant_name,
                    category,
                    email
                )
                VALUES (?, ?, ?)
                """,
                (name, category, email),
            )

        merchant_rows = connection.execute(
            """
            SELECT merchant_id
            FROM merchants
            ORDER BY merchant_id
            """
        ).fetchall()

        merchant_ids = [
            row[0] for row in merchant_rows
        ]

        if len(merchant_ids) < 20:
            raise RuntimeError(
                "At least 20 merchants are required."
            )

        payment_rows = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE external_reference LIKE 'WW-SYN-%'
              AND transaction_type = 'PAYMENT'
            ORDER BY transaction_id
            """
        ).fetchall()

        # Distribute synthetic payment records across merchants.
        for index, row in enumerate(payment_rows):
            transaction_id = row[0]
            merchant_id = merchant_ids[
                index % len(merchant_ids)
            ]

            connection.execute(
                """
                UPDATE transactions
                SET merchant_id = ?
                WHERE transaction_id = ?
                """,
                (merchant_id, transaction_id),
            )

        connection.commit()

        print("\nMERCHANT EXPANSION COMPLETED")
        print("-" * 45)
        print(f"Total merchants: {len(merchant_ids)}")
        print(f"Payment records redistributed: {len(payment_rows)}")

        used_merchants = connection.execute(
            """
            SELECT COUNT(DISTINCT merchant_id)
            FROM transactions
            WHERE external_reference LIKE 'WW-SYN-%'
              AND transaction_type = 'PAYMENT'
            """
        ).fetchone()[0]

        print(f"Merchants used in synthetic payments: {used_merchants}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    expand_merchants()
