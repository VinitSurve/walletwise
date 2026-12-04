
class Account:
    def __init__(self, account_id, balance_paise):
        self.account_id = account_id
        self.balance_paise = balance_paise

    def get_balance(self):
        return self.balance_paise / 100

    def display_details(self):
        print(f"Account ID: {self.account_id}")
        print(f"Balance: ₹{self.get_balance():.2f}")


class SavingsWallet(Account):
    def __init__(self, account_id, balance_paise):
        super().__init__(account_id, balance_paise)

    def display_details(self):
        print("Account Type: Savings Wallet")
        super().display_details()


class BusinessWallet(Account):
    def __init__(self, account_id, balance_paise):
        super().__init__(account_id, balance_paise)

    def display_details(self):
        print("Account Type: Business Wallet")
        super().display_details()
