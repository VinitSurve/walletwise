
from app.database.connection import get_connection
from app.models.account import SavingsWallet, BusinessWallet


def get_account_by_id(account_id):
    """
    Retrieve an account from the database.

    Return the appropriate Python account object based
    on the account_type stored in SQLite.

    Return None if the account does not exist.
    """

    connection = get_connection()

    try:
        account = connection.execute(
            """
            SELECT account_id, account_type, balance_paise
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        if account is None:
            return None

        account_id, account_type, balance_paise = account

        if account_type == "SAVINGS":
            return SavingsWallet(account_id, balance_paise)

        if account_type == "BUSINESS":
            return BusinessWallet(account_id, balance_paise)

        raise ValueError(f"Unknown account type: {account_type}")

    finally:
        connection.close()
