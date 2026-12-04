
from app.services.fraud_service import (
    get_all_alerts,
    update_alert_status,
)


def main():
    alert_id = 1

    print("BEFORE STATUS UPDATE")

    for alert in get_all_alerts():
        print(
            f"Alert ID: {alert[0]} | "
            f"Status: {alert[5]}"
        )

    try:
        new_status = update_alert_status(
            alert_id=alert_id,
            new_status="INVESTIGATING",
        )

        print(f"\nUpdated status: {new_status}")

    except ValueError as error:
        print(f"\nUpdate failed: {error}")

    print("\nAFTER STATUS UPDATE")

    for alert in get_all_alerts():
        print(
            f"Alert ID: {alert[0]} | "
            f"Status: {alert[5]}"
        )


if __name__ == "__main__":
    main()
