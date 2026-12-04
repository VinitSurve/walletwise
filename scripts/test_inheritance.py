
from app.models.account import SavingsWallet, BusinessWallet


def main():
    savings = SavingsWallet(1, 500000)
    business = BusinessWallet(2, 1500000)

    print("SAVINGS ACCOUNT")
    savings.display_details()

    print("\nBUSINESS ACCOUNT")
    business.display_details()


if __name__ == "__main__":
    main()
