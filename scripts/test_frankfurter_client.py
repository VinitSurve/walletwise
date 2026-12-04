
from app.etl.frankfurter_client import (
    FrankfurterClient,
    FrankfurterAPIError,
)


def test_historical_rate():
    client = FrankfurterClient()

    try:
        result = client.get_historical_rate(
            base_currency="USD",
            quote_currency="INR",
            requested_date="2026-12-01",
        )

        print("\nFRANKFURTER API TEST")
        print("=" * 45)

        print(f"Base currency: {result['base']}")
        print(f"Quote currency: {result['quote']}")
        print(f"Requested date: {result['requested_date']}")
        print(f"Actual rate date: {result['rate_date']}")
        print(f"Exchange rate: {result['rate']}")

        print("\nAPI CONNECTION SUCCESSFUL")

    except FrankfurterAPIError as error:
        print(f"\nAPI TEST FAILED: {error}")
        raise

    finally:
        client.close()


if __name__ == "__main__":
    test_historical_rate()
