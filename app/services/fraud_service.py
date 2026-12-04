
from app.database.connection import get_connection


def detect_high_value_payment(
    transaction_id,
    threshold_paise,
    severity="MEDIUM",
):
    if (
        not isinstance(threshold_paise, int)
        or isinstance(threshold_paise, bool)
        or threshold_paise <= 0
    ):
        raise ValueError("Threshold must be a positive integer in paise.")

    allowed_severities = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}

    if severity not in allowed_severities:
        raise ValueError("Invalid alert severity.")

    connection = get_connection()

    try:
        transaction = connection.execute(
            """
            SELECT
                transaction_id,
                transaction_type,
                amount_inr_paise,
                status
            FROM transactions
            WHERE transaction_id = ?
            """,
            (transaction_id,),
        ).fetchone()

        if transaction is None:
            raise ValueError("Transaction does not exist.")

        _, transaction_type, amount_inr_paise, status = transaction

        if transaction_type != "PAYMENT" or status != "SUCCESS":
            return None

        if amount_inr_paise is None or amount_inr_paise < threshold_paise:
            return None

        alert_type = "HIGH_VALUE_PAYMENT"

        existing_alert = connection.execute(
            """
            SELECT alert_id
            FROM fraud_alerts
            WHERE transaction_id = ?
              AND alert_type = ?
            """,
            (transaction_id, alert_type),
        ).fetchone()

        if existing_alert is not None:
            return existing_alert[0]

        description = (
            "Successful payment reached or exceeded "
            f"the configured threshold of "
            f"₹{threshold_paise / 100:.2f}."
        )

        cursor = connection.execute(
            """
            INSERT INTO fraud_alerts (
                transaction_id,
                alert_type,
                description,
                severity
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                transaction_id,
                alert_type,
                description,
                severity,
            ),
        )

        connection.commit()
        return cursor.lastrowid

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_all_alerts():
    connection = get_connection()

    try:
        return connection.execute(
            """
            SELECT
                alert_id,
                transaction_id,
                alert_type,
                description,
                severity,
                status,
                created_at
            FROM fraud_alerts
            ORDER BY created_at DESC
            """
        ).fetchall()

    finally:
        connection.close()
