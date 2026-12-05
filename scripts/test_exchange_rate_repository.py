from app.etl.frankfurter_client import FrankfurterClient
from app.repositories.exchange_rate_repository import (
    get_exchange_rate,
    save_exchange_rate,
)


def main():
    client = FrankfurterClient()

    try:
        print("\nEXCHANGE RATE REPOSITORY TEST")
        print("=" * 45)

        # Step 1: Fetch the historical rate.
        rate_data = client.get_historical_rate(
            "USD",
            "INR",
            "2026-12-01",
        )

        print("\nAPI RATE FETCHED")
        print(f"Rate: {rate_data['rate']}")

        # Step 2: Save the rate in SQLite.
        saved_rate = save_exchange_rate(rate_data)

        print("\nRATE SAVED IN DATABASE")
        print(f"Pair: {saved_rate['base_currency']}/"
              f"{saved_rate['quote_currency']}")
        print(f"Date: {saved_rate['requested_date']}")
        print(f"Rate: {saved_rate['exchange_rate']}")

        # Step 3: Retrieve the same rate.
        retrieved_rate = get_exchange_rate(
            "USD",
            "INR",
            "2026-12-01",
        )

        print("\nRATE RETRIEVED FROM DATABASE")
        print(f"Rate: {retrieved_rate['exchange_rate']}")

        # Step 4: Verify the result.
        if retrieved_rate is not None:
            print("\nDATABASE TEST SUCCESSFUL")

    finally:
        client.close()


if __name__ == "__main__":
    main()
