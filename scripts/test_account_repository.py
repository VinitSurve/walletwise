
from app.repositories.account_repository import get_account_by_id


def main():
    for account_id in (1, 2, 999):
        account = get_account_by_id(account_id)

        if account is None:
            print(f"Account {account_id} not found.")
        else:
            account.display_details()
            print()


if __name__ == "__main__":
    main()
