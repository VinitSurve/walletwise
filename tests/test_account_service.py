import pytest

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


def test_deposit_updates_balance_and_history(wallet_db):
    new_balance = deposit(wallet_db["savings_id"], 5000)

    assert new_balance == 15000

    connection = wallet_db["connect"]()

    transaction = connection.execute(
        """
        SELECT transaction_type, amount_minor, status
        FROM transactions
        """
    ).fetchone()

    connection.close()

    assert transaction == ("DEPOSIT", 5000, "SUCCESS")


def test_withdraw_updates_balance_and_history(wallet_db):
    new_balance = withdraw(wallet_db["savings_id"], 3000)

    assert new_balance == 7000

    connection = wallet_db["connect"]()

    transaction = connection.execute(
        """
        SELECT transaction_type, amount_minor, status
        FROM transactions
        """
    ).fetchone()

    connection.close()

    assert transaction == ("WITHDRAWAL", 3000, "SUCCESS")


def test_withdraw_prevents_insufficient_balance(wallet_db):
    with pytest.raises(ValueError, match="Insufficient balance"):
        withdraw(wallet_db["savings_id"], 20000)

    connection = wallet_db["connect"]()

    balance = connection.execute(
        "SELECT balance_paise FROM accounts WHERE account_id = 1"
    ).fetchone()[0]

    transaction_count = connection.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]

    connection.close()

    assert balance == 10000
    assert transaction_count == 0


def test_transfer_updates_both_accounts(wallet_db):
    transfer(
        wallet_db["savings_id"],
        wallet_db["business_id"],
        2500,
    )

    connection = wallet_db["connect"]()

    balances = connection.execute(
        """
        SELECT account_id, balance_paise
        FROM accounts
        WHERE account_id IN (1, 2)
        ORDER BY account_id
        """
    ).fetchall()

    transaction = connection.execute(
        """
        SELECT
            transaction_type,
            source_account_id,
            destination_account_id,
            amount_minor,
            status
        FROM transactions
        """
    ).fetchone()

    connection.close()

    assert balances == [(1, 7500), (2, 7500)]

    assert transaction == (
        "TRANSFER",
        1,
        2,
        2500,
        "SUCCESS",
    )


def test_transfer_rolls_back_if_destination_is_inactive(wallet_db):
    connection = wallet_db["connect"]

    db = connection()
    db.execute(
        "UPDATE accounts SET status = 'FROZEN' WHERE account_id = 2"
    )
    db.commit()
    db.close()

    with pytest.raises(
        ValueError,
        match="Destination account not found or inactive",
    ):
        transfer(1, 2, 2500)

    db = connection()

    source_balance = db.execute(
        "SELECT balance_paise FROM accounts WHERE account_id = 1"
    ).fetchone()[0]

    transaction_count = db.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]

    db.close()

    # The source debit must have been rolled back.
    assert source_balance == 10000
    assert transaction_count == 0


def test_transfer_rejects_same_account(wallet_db):
    with pytest.raises(ValueError, match="same account"):
        transfer(1, 1, 1000)


def test_merchant_payment_updates_balance_and_history(wallet_db):
    reference = pay_merchant(
        wallet_db["savings_id"],
        wallet_db["merchant_id"],
        2000,
    )

    assert reference.startswith("WW-")

    connection = wallet_db["connect"]()

    balance = connection.execute(
        "SELECT balance_paise FROM accounts WHERE account_id = 1"
    ).fetchone()[0]

    transaction = connection.execute(
        """
        SELECT
            transaction_type,
            merchant_id,
            amount_minor,
            status
        FROM transactions
        """
    ).fetchone()

    connection.close()

    assert balance == 8000
    assert transaction == ("PAYMENT", 1, 2000, "SUCCESS")


def test_payment_rejects_nonexistent_merchant(wallet_db):
    with pytest.raises(ValueError, match="Merchant does not exist"):
        pay_merchant(1, 999, 1000)


@pytest.mark.parametrize(
    "amount",
    [0, -100, 1.5, True, "100"],
)
def test_invalid_amount_is_rejected(wallet_db, amount):
    with pytest.raises(ValueError, match="positive integer"):
        deposit(wallet_db["savings_id"], amount)


def test_customer_and_account_crud_lifecycle(wallet_db):
    cid = create_customer("Meera Nair", "meera@example.com", "9876501234")
    update_customer(cid, full_name="Meera S. Nair")

    # Duplicate email or phone must be rejected cleanly.
    with pytest.raises(ValueError, match="already exists"):
        create_customer("Other User", "meera@example.com", "9999999999")

    # Create zero-balance savings account linked to customer.
    aid = create_account(cid, "SAVINGS", 0)
    assert update_account_status(aid, "FROZEN") == "FROZEN"

    # Cannot deposit to frozen account; reactivate then transact.
    with pytest.raises(ValueError, match="not active"):
        deposit(aid, 1000)

    assert update_account_status(aid, "ACTIVE") == "ACTIVE"
    assert deposit(aid, 1000) == 1000

    # Cannot delete account with balance or transaction history.
    with pytest.raises(ValueError, match="non-zero balance"):
        delete_account(aid)

    withdraw(aid, 1000)
    with pytest.raises(ValueError, match="existing transaction history"):
        delete_account(aid)

    # Cannot delete customer linked to existing account.
    with pytest.raises(ValueError, match="linked to existing accounts"):
        delete_customer(cid)

    # An account with zero balance and no transactions CAN be deleted safely,
    # after which its unlinked customer can also be deleted.
    cid2 = create_customer("Temp User", "temp@example.com", "9876509999")
    aid2 = create_account(cid2, "BUSINESS", 0)
    delete_account(aid2)
    delete_customer(cid2)

    conn = wallet_db["connect"]()
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM customers WHERE customer_id = ?",
            (cid2,),
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM accounts WHERE account_id = ?",
            (aid2,),
        ).fetchone()[0] == 0
    finally:
        conn.close()
