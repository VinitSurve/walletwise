
import pytest

from app.services.fraud_service import (
    detect_high_value_payment,
    get_all_alerts,
    update_alert_status,
)


def create_transaction(
    wallet_db,
    transaction_type="PAYMENT",
    status="SUCCESS",
    amount_paise=100000,
):
    connection = wallet_db["connect"]()

    cursor = connection.execute(
        """
        INSERT INTO transactions (
            external_reference,
            transaction_type,
            source_account_id,
            merchant_id,
            amount_minor,
            currency,
            exchange_rate,
            amount_inr_paise,
            status,
            transaction_date
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            (
                "TEST-"
                + transaction_type
                + "-"
                + status
                + "-"
                + str(amount_paise)
            ),
            transaction_type,
            wallet_db["savings_id"],
            (
                wallet_db["merchant_id"]
                if transaction_type in ("PAYMENT", "REFUND")
                else None
            ),
            amount_paise,
            "INR",
            None,
            amount_paise,
            status,
            "2026-12-01T10:00:00",
        ),
    )

    transaction_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return transaction_id


def test_detect_high_value_payment(wallet_db):
    transaction_id = create_transaction(wallet_db)

    alert_id = detect_high_value_payment(
        transaction_id,
        threshold_paise=50000,
        severity="HIGH",
    )

    assert alert_id is not None

    alerts = get_all_alerts()

    assert len(alerts) == 1
    assert alerts[0][0] == alert_id
    assert alerts[0][1] == transaction_id
    assert alerts[0][2] == "HIGH_VALUE_PAYMENT"
    assert alerts[0][4] == "HIGH"
    assert alerts[0][5] == "OPEN"


def test_duplicate_alert_is_not_created(wallet_db):
    transaction_id = create_transaction(wallet_db)

    first_alert_id = detect_high_value_payment(
        transaction_id,
        50000,
    )

    second_alert_id = detect_high_value_payment(
        transaction_id,
        50000,
    )

    assert first_alert_id == second_alert_id
    assert len(get_all_alerts()) == 1


@pytest.mark.parametrize(
    "transaction_type,status,amount",
    [
        ("DEPOSIT", "SUCCESS", 100000),
        ("PAYMENT", "FAILED", 100000),
        ("PAYMENT", "SUCCESS", 10000),
    ],
)
def test_nonqualifying_transactions_do_not_create_alerts(
    wallet_db,
    transaction_type,
    status,
    amount,
):
    transaction_id = create_transaction(
        wallet_db,
        transaction_type,
        status,
        amount,
    )

    result = detect_high_value_payment(
        transaction_id,
        threshold_paise=50000,
    )

    assert result is None
    assert get_all_alerts() == []


def test_nonexistent_transaction_is_rejected(wallet_db):
    with pytest.raises(ValueError, match="Transaction does not exist"):
        detect_high_value_payment(999, 50000)


@pytest.mark.parametrize(
    "threshold",
    [0, -100, 1.5, True, "50000"],
)
def test_invalid_threshold_is_rejected(wallet_db, threshold):
    with pytest.raises(ValueError, match="positive integer"):
        detect_high_value_payment(1, threshold)


def test_invalid_severity_is_rejected(wallet_db):
    transaction_id = create_transaction(wallet_db)

    with pytest.raises(ValueError, match="Invalid alert severity"):
        detect_high_value_payment(
            transaction_id,
            50000,
            severity="URGENT",
        )


def test_valid_alert_status_transitions(wallet_db):
    transaction_id = create_transaction(wallet_db)

    alert_id = detect_high_value_payment(
        transaction_id,
        50000,
    )

    assert update_alert_status(
        alert_id,
        "INVESTIGATING",
    ) == "INVESTIGATING"

    assert update_alert_status(
        alert_id,
        "RESOLVED",
    ) == "RESOLVED"


def test_invalid_alert_status_transition_is_rejected(wallet_db):
    transaction_id = create_transaction(wallet_db)

    alert_id = detect_high_value_payment(
        transaction_id,
        50000,
    )

    # OPEN cannot transition directly to RESOLVED.
    with pytest.raises(ValueError, match="Cannot change alert status"):
        update_alert_status(alert_id, "RESOLVED")


def test_terminal_alert_cannot_be_reopened(wallet_db):
    transaction_id = create_transaction(wallet_db)

    alert_id = detect_high_value_payment(
        transaction_id,
        50000,
    )

    update_alert_status(alert_id, "DISMISSED")

    with pytest.raises(ValueError, match="Cannot change alert status"):
        update_alert_status(alert_id, "OPEN")


def test_nonexistent_alert_is_rejected(wallet_db):
    with pytest.raises(ValueError, match="Fraud alert does not exist"):
        update_alert_status(999, "INVESTIGATING")
