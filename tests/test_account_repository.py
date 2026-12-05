from app.models.account import SavingsWallet, BusinessWallet
from app.repositories.account_repository import get_account_by_id


def test_get_savings_wallet(wallet_db):
    account = get_account_by_id(wallet_db["savings_id"])

    assert isinstance(account, SavingsWallet)
    assert account.account_id == 1
    assert account.balance_paise == 10000
    assert account.get_balance() == 100.00


def test_get_business_wallet(wallet_db):
    account = get_account_by_id(wallet_db["business_id"])

    assert isinstance(account, BusinessWallet)
    assert account.account_id == 2
    assert account.balance_paise == 5000
    assert account.get_balance() == 50.00


def test_get_nonexistent_account(wallet_db):
    account = get_account_by_id(999)

    assert account is None
