
from decimal import Decimal, ROUND_HALF_UP

from app.etl.frankfurter_client import FrankfurterClient
from app.repositories.exchange_rate_repository import (
    get_exchange_rate,
    save_exchange_rate,
)


SUPPORTED_CURRENCIES = {"INR", "USD", "EUR", "GBP"}


class ExchangeRateService:
    def __init__(self):
        self.client = FrankfurterClient()

    def get_rate(self, base_currency, quote_currency, requested_date):
        base_currency = base_currency.upper()
        quote_currency = quote_currency.upper()

        if base_currency not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency: {base_currency}")

        if quote_currency not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency: {quote_currency}")

        # INR converted to INR always has a rate of 1.
        if base_currency == quote_currency:
            return {
                "base_currency": base_currency,
                "quote_currency": quote_currency,
                "requested_date": requested_date,
                "rate_date": requested_date,
                "exchange_rate": Decimal("1"),
                "provider": "INTERNAL",
                "source": "INTERNAL",
            }

        # Check SQLite before calling the API.
        saved_rate = get_exchange_rate(
            base_currency,
            quote_currency,
            requested_date,
        )

        if saved_rate is not None:
            saved_rate["source"] = "DATABASE"
            return saved_rate

        # Fetch the rate when it is not stored.
        rate_data = self.client.get_historical_rate(
            base_currency,
            quote_currency,
            requested_date,
        )

        saved_rate = save_exchange_rate(rate_data)
        saved_rate["source"] = "FRANKFURTER API"

        return saved_rate

    def convert_to_inr(self, amount_minor, source_currency, requested_date):
        """
        Convert a transaction amount into INR paise.

        amount_minor:
            Amount in the smallest unit of the source currency.
            This project currently assumes two decimal places.

        Example:
            USD 10.00 = 1000 cents.
        """

        if (
            not isinstance(amount_minor, int)
            or isinstance(amount_minor, bool)
            or amount_minor <= 0
        ):
            raise ValueError(
                "Amount must be a positive integer in minor units."
            )

        source_currency = source_currency.upper()

        if source_currency not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Unsupported currency: {source_currency}"
            )

        rate_data = self.get_rate(
            source_currency,
            "INR",
            requested_date,
        )

        # Convert minor units into major currency units.
        source_amount = Decimal(amount_minor) / Decimal("100")

        # Apply the exchange rate.
        inr_amount = source_amount * rate_data["exchange_rate"]

        # Round to two decimal places using standard financial rounding.
        inr_amount = inr_amount.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        # Convert INR into integer paise.
        amount_inr_paise = int(inr_amount * 100)

        return {
            "source_currency": source_currency,
            "source_amount_minor": amount_minor,
            "exchange_rate": rate_data["exchange_rate"],
            "rate_date": rate_data["rate_date"],
            "requested_date": requested_date,
            "amount_inr_paise": amount_inr_paise,
            "amount_inr": inr_amount,
            "rate_source": rate_data["source"],
        }

    def close(self):
        self.client.close()
