from app.services.exchange_rate_service import ExchangeRateService


def main():
    service = ExchangeRateService()

    try:
        print("\nCURRENCY CONVERSION TEST")
        print("=" * 45)

        result = service.convert_to_inr(
            amount_minor=1000,
            source_currency="USD",
            requested_date="2026-12-01",
        )

        print(f"\nSource currency: {result['source_currency']}")
        print(f"Source amount: {result['source_amount_minor'] / 100:.2f}")
        print(f"Exchange rate: {result['exchange_rate']}")
        print(f"Rate date: {result['rate_date']}")
        print(f"Converted amount: ₹{result['amount_inr']}")
        print(f"Amount in paise: {result['amount_inr_paise']}")
        print(f"Rate source: {result['rate_source']}")

        expected_paise = 92250

        if result["amount_inr_paise"] == expected_paise:
            print("\nCURRENCY CONVERSION TEST PASSED")
        else:
            print("\nCURRENCY CONVERSION TEST FAILED")
            print(f"Expected: {expected_paise} paise")

    finally:
        service.close()


if __name__ == "__main__":
    main()
