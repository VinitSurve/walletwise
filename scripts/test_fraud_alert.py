
from app.services.fraud_service import (
    detect_high_value_payment,
    get_all_alerts,
)


def main():
    transaction_id = 2

    # Demonstration threshold: ₹200 = 20,000 paise.
    threshold_paise = 20000

    print("Checking transaction for suspicious activity...")

    try:
        alert_id = detect_high_value_payment(
            transaction_id=transaction_id,
            threshold_paise=threshold_paise,
            severity="MEDIUM",
        )

        if alert_id is None:
            print("No alert generated for this transaction.")
        else:
            print(f"Alert ID: {alert_id}")
            print("Fraud alert created or already exists.")

        print("\nALL FRAUD ALERTS")

        alerts = get_all_alerts()

        if not alerts:
            print("No alerts found.")
        else:
            for alert in alerts:
                print("-" * 50)
                print(f"Alert ID: {alert[0]}")
                print(f"Transaction ID: {alert[1]}")
                print(f"Alert Type: {alert[2]}")
                print(f"Description: {alert[3]}")
                print(f"Severity: {alert[4]}")
                print(f"Status: {alert[5]}")
                print(f"Created At: {alert[6]}")

    except (ValueError, Exception) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
