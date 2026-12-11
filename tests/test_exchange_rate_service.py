import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
import requests

import app.database.connection as db_connection
import app.etl.frankfurter_client as fc_module
from app.etl.frankfurter_client import (
    FrankfurterAPIError,
    FrankfurterClient,
)
from app.services.exchange_rate_service import ExchangeRateService


class FakeResponse:
    def __init__(self, status_code=200, text="", json_error=False):
        self.status_code = status_code
        self._text = text
        self._json_error = json_error

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"HTTP {self.status_code}"
            )

    def json(self, parse_float=None):
        import json

        if self._json_error:
            raise ValueError("Invalid JSON")

        return json.loads(self._text, parse_float=parse_float)


@pytest.fixture
def rate_db(tmp_path, monkeypatch):
    db_path = tmp_path / "rates_test.db"
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "etl"
        / "exchange_rates.sql"
    )

    connection = sqlite3.connect(db_path)
    connection.executescript(schema_path.read_text(encoding="utf-8"))
    connection.commit()
    connection.close()

    def get_test_connection():
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    monkeypatch.setattr(
        db_connection,
        "get_connection",
        get_test_connection,
    )

    return get_test_connection


def test_frankfurter_parses_decimal_rate(monkeypatch):
    client = FrankfurterClient()

    def fake_get(*args, **kwargs):
        return FakeResponse(
            status_code=200,
            text=(
                '{"base": "USD", "quote": "INR", '
                '"date": "2026-12-01", "rate": 92.255}'
            ),
        )

    monkeypatch.setattr(client.session, "get", fake_get)

    result = client.get_historical_rate("usd", "inr", "2026-12-01")
    client.close()

    assert result["base"] == "USD"
    assert result["quote"] == "INR"
    assert result["rate"] == Decimal("92.255")
    assert result["rate_date"] == "2026-12-01"


def test_frankfurter_retries_on_503_and_succeeds(monkeypatch):
    client = FrankfurterClient()
    attempts = {"count": 0}

    monkeypatch.setattr(fc_module, "sleep", lambda _: None)

    def fake_get(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] < 2:
            return FakeResponse(status_code=503)
        return FakeResponse(
            status_code=200,
            text=(
                '{"base": "EUR", "quote": "INR", '
                '"date": "2026-12-01", "rate": 100.61}'
            ),
        )

    monkeypatch.setattr(client.session, "get", fake_get)

    result = client.get_historical_rate("EUR", "INR", "2026-12-01")
    client.close()

    assert attempts["count"] == 2
    assert result["rate"] == Decimal("100.61")


def test_frankfurter_timeout_raises_api_error(monkeypatch):
    client = FrankfurterClient()
    monkeypatch.setattr(fc_module, "sleep", lambda _: None)

    def fake_get(*args, **kwargs):
        raise requests.exceptions.Timeout("Timed out")

    monkeypatch.setattr(client.session, "get", fake_get)

    with pytest.raises(FrankfurterAPIError, match="timed out"):
        client.get_historical_rate("USD", "INR", "2026-12-01")

    client.close()


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(status_code=404),
        FakeResponse(status_code=200, json_error=True),
        FakeResponse(status_code=200, text='{"base": "USD"}'),
        FakeResponse(
            status_code=200,
            text=(
                '{"base": "EUR", "quote": "INR", '
                '"date": "2026-12-01", "rate": 92.25}'
            ),
        ),
        FakeResponse(
            status_code=200,
            text=(
                '{"base": "USD", "quote": "INR", '
                '"date": "2026-12-01", "rate": -5}'
            ),
        ),
    ],
)
def test_frankfurter_rejects_invalid_or_error_responses(
    monkeypatch,
    response,
):
    client = FrankfurterClient()
    monkeypatch.setattr(
        client.session,
        "get",
        lambda *args, **kwargs: response,
    )

    with pytest.raises(FrankfurterAPIError):
        client.get_historical_rate("USD", "INR", "2026-12-01")

    client.close()


def test_frankfurter_rejects_bad_currency_or_date():
    client = FrankfurterClient()

    with pytest.raises(ValueError, match="Invalid base currency"):
        client.get_historical_rate("US1", "INR", "2026-12-01")

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        client.get_historical_rate("USD", "INR", "01-12-2026")

    client.close()


def test_exchange_rate_service_rounding_and_cache(rate_db, monkeypatch):
    service = ExchangeRateService()
    api_calls = {"count": 0}

    def fake_fetch(base, quote, requested_date):
        api_calls["count"] += 1
        return {
            "base": base,
            "quote": quote,
            "requested_date": requested_date,
            "rate_date": requested_date,
            "rate": Decimal("92.255"),
        }

    monkeypatch.setattr(service.client, "get_historical_rate", fake_fetch)

    # 10.00 USD * 92.255 = 922.55 -> 92255 paise; 1.00 USD * 92.255 = 92.26
    first = service.convert_to_inr(100, "usd", "2026-12-01")

    assert first["rate_source"] == "FRANKFURTER API"
    assert first["amount_inr"] == Decimal("92.26")
    assert first["amount_inr_paise"] == 9226
    assert api_calls["count"] == 1

    # Second call for same currency/date must read from SQLite cache.
    second = service.convert_to_inr(1000, "USD", "2026-12-01")

    assert second["rate_source"] == "DATABASE"
    assert second["amount_inr_paise"] == 92255
    assert api_calls["count"] == 1

    service.close()


def test_exchange_rate_service_internal_and_validation(rate_db):
    service = ExchangeRateService()

    inr_rate = service.get_rate("inr", "INR", "2026-12-01")
    assert inr_rate["exchange_rate"] == Decimal("1")
    assert inr_rate["source"] == "INTERNAL"

    with pytest.raises(ValueError, match="Unsupported currency"):
        service.convert_to_inr(100, "JPY", "2026-12-01")

    with pytest.raises(ValueError, match="positive integer"):
        service.convert_to_inr(True, "USD", "2026-12-01")

    service.close()
