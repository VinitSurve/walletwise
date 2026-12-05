from app.services.exchange_rate_service import ExchangeRateService


def main():
    service = ExchangeRateService()

    try:
        print("\nEXCHANGE RATE SERVICE TEST")
        print("=" * 45)

        rate = service.get_rate(
            "USD",
            "INR",
            "2026-12-01",
        )

        print("\nFIRST REQUEST")
        print(f"Rate: {rate['exchange_rate']}")
        print(f"Source: {rate['source']}")

        second_rate = service.get_rate(
            "USD",
            "INR",
            "2026-12-01",
        )

        print("\nSECOND REQUEST")
        print(f"Rate: {second_rate['exchange_rate']}")
        print(f"Source: {second_rate['source']}")

        print("\nSERVICE TEST COMPLETED")

    finally:
        service.close()


if __name__ == "__main__":
    main()
