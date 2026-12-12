
from datetime import date
from decimal import Decimal, InvalidOperation
from time import sleep

import requests

from app.config import (
    FRANKFURTER_API_URL,
    FRANKFURTER_TIMEOUT_SECONDS,
)


API_BASE_URL = FRANKFURTER_API_URL

MAX_ATTEMPTS = 3
REQUEST_TIMEOUT = FRANKFURTER_TIMEOUT_SECONDS

RETRYABLE_STATUS_CODES = {
    429,
    500,
    502,
    503,
    504,
}


class FrankfurterAPIError(Exception):
    """Raised when Frankfurter API requests fail."""


class FrankfurterClient:
    """Client for retrieving historical exchange rates."""

    def __init__(self):
        self.session = requests.Session()

        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "WalletWise/1.0",
        })

    def get_historical_rate(
        self,
        base_currency,
        quote_currency,
        requested_date,
    ):
        """
        Retrieve a historical exchange rate.

        Example:
            USD to INR on 2026-12-01
        """

        base_currency = base_currency.strip().upper()
        quote_currency = quote_currency.strip().upper()

        if (
            len(base_currency) != 3
            or not base_currency.isalpha()
        ):
            raise ValueError("Invalid base currency code.")

        if (
            len(quote_currency) != 3
            or not quote_currency.isalpha()
        ):
            raise ValueError("Invalid quote currency code.")

        try:
            parsed_date = date.fromisoformat(requested_date)
        except (ValueError, TypeError):
            raise ValueError(
                "Date must use YYYY-MM-DD format."
            ) from None

        if base_currency == quote_currency:
            return {
                "base": base_currency,
                "quote": quote_currency,
                "requested_date": requested_date,
                "rate_date": requested_date,
                "rate": Decimal("1"),
            }

        endpoint = (
            f"{API_BASE_URL}/rate/"
            f"{base_currency}/{quote_currency}"
        )

        params = {
            "date": parsed_date.isoformat(),
        }

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = self.session.get(
                    endpoint,
                    params=params,
                    timeout=REQUEST_TIMEOUT,
                )

                if response.status_code in RETRYABLE_STATUS_CODES:
                    if attempt == MAX_ATTEMPTS:
                        response.raise_for_status()

                    sleep(2 ** (attempt - 1))
                    continue

                response.raise_for_status()

                payload = response.json(
                    parse_float=Decimal
                )

                return self._validate_response(
                    payload,
                    base_currency,
                    quote_currency,
                    requested_date,
                )

            except requests.exceptions.Timeout as error:
                if attempt == MAX_ATTEMPTS:
                    raise FrankfurterAPIError(
                        "Frankfurter API request timed out "
                        "after multiple attempts."
                    ) from error

                sleep(2 ** (attempt - 1))

            except requests.exceptions.ConnectionError as error:
                if attempt == MAX_ATTEMPTS:
                    raise FrankfurterAPIError(
                        "Could not connect to Frankfurter API."
                    ) from error

                sleep(2 ** (attempt - 1))

            except requests.exceptions.HTTPError as error:
                raise FrankfurterAPIError(
                    f"Frankfurter returned HTTP error: {error}"
                ) from error

            except ValueError as error:
                raise FrankfurterAPIError(
                    f"Invalid API response: {error}"
                ) from error

        raise FrankfurterAPIError(
            "Could not retrieve exchange rate."
        )

    @staticmethod
    def _validate_response(
        payload,
        expected_base,
        expected_quote,
        requested_date,
    ):
        """Validate and standardize the API response."""

        if not isinstance(payload, dict):
            raise FrankfurterAPIError(
                "API returned an unexpected response format."
            )

        required_fields = {
            "date",
            "base",
            "quote",
            "rate",
        }

        if not required_fields.issubset(payload):
            raise FrankfurterAPIError(
                "API response is missing required fields."
            )

        try:
            actual_base = payload["base"].upper()
            actual_quote = payload["quote"].upper()

            rate = Decimal(str(payload["rate"]))

            rate_date = date.fromisoformat(
                payload["date"]
            ).isoformat()

        except (
            AttributeError,
            TypeError,
            ValueError,
            InvalidOperation,
        ) as error:
            raise FrankfurterAPIError(
                "API response contains invalid data."
            ) from error

        if actual_base != expected_base:
            raise FrankfurterAPIError(
                "API returned an unexpected base currency."
            )

        if actual_quote != expected_quote:
            raise FrankfurterAPIError(
                "API returned an unexpected quote currency."
            )

        if not rate.is_finite() or rate <= 0:
            raise FrankfurterAPIError(
                "API returned an invalid exchange rate."
            )

        return {
            "base": actual_base,
            "quote": actual_quote,
            "requested_date": requested_date,
            "rate_date": rate_date,
            "rate": rate,
        }

    def close(self):
        """Close the HTTP session."""

        self.session.close()
