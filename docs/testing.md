# Testing & Code Quality Verification

This document explains WalletWise's automated `pytest` test suite, isolation fixtures, lint configuration, and legacy manual scripts.

## 1. Automated Test Suite (`tests/`)

Configured via [`pytest.ini`](../pytest.ini) (`testpaths = tests`, `python_files = test_*.py`), the automated suite comprises **61 passing tests** across 9 test modules — all isolated from the production `data/walletwise.db` and external network calls:

| Test File | Tests | Scope & Isolation Strategy |
| :--- | :---: | :--- |
| [`test_account_repository.py`](../tests/test_account_repository.py) | 3 | Polymorphic instantiation (`SavingsWallet`, `BusinessWallet`, `None`) using `wallet_db` `tmp_path` SQLite fixture |
| [`test_account_service.py`](../tests/test_account_service.py) | 14 | Customer/account CRUD lifecycle & deletion guards, deposit, withdrawal, insufficient-balance guard, atomic transfer, rollback on `FROZEN` destination, same-account rejection, merchant payments, invalid integer/bool/float amount validation |
| [`test_fraud_service.py`](../tests/test_fraud_service.py) | 16 | High-value detection (`amount_inr_paise >= threshold`), duplicate alert prevention, non-qualifying transaction filtering, threshold/severity checks, valid & invalid state transitions, terminal state immutability |
| [`test_foreign_transaction_etl.py`](../tests/test_foreign_transaction_etl.py) | 8 | CSV trimming/standardization, active-account FX import & debit, `FROZEN`/`CLOSED` account rejection, duplicate skipping without double-debit, insufficient-balance rollback, failed-row DB immutability, and batch continuation using shared in-memory production schema (`cache=shared`) and `FakeExchangeRateService` |
| [`test_analytics.py`](../tests/test_analytics.py) | 1 | Regression test for SQL vs Pandas top-20 merchant aggregate share using unrounded ratios, all-25-merchant denominator, and exclusion of `FAILED`/non-`PAYMENT` records |
| [`test_exchange_rate_service.py`](../tests/test_exchange_rate_service.py) | 11 | Mocked `FrankfurterClient` HTTP tests (Decimal JSON parsing, 503 retry backoff, timeout `FrankfurterAPIError`, 404/malformed/mismatch/negative rate errors, bad currency/date validation), `ExchangeRateService` `ROUND_HALF_UP` rounding, SQLite cache hit vs API fetch, `INR` internal rate |
| [`test_clean_transactions.py`](../tests/test_clean_transactions.py) | 1 | End-to-end Pandas cleaning verification on `tmp_path` CSV covering duplicate IDs, negative amounts, currency aliases (`Rs`), `EUR`/`GBP`/`JPY` handling, converted vs unconverted FX (`CONVERTED` vs `PENDING_RATE`), missing/invalid dates, missing status, and engineered features |
| [`test_cli.py`](../tests/test_cli.py) | 3 | Interactive CLI loop validation (`monkeypatch` on `builtins.input` and `wallet_db`): invalid menu option, non-numeric ID, $>2$ decimal amount rejection, valid deposit, customer/account CRUD flows, clean exit (`0`), and graceful `EOFError` termination |
| [`test_config.py`](../tests/test_config.py) | 4 | Standard-library `.env` loader (`load_env_file`), unset-only precedence, missing `.env` fallback, and positive integer validation |

## 2. Running Tests & Linting

```bash
# Run full test suite
python3 -m pytest -v

# Static code quality & style check (PEP 8 / pyflakes)
python3 -m flake8 app tests scripts

# Optional (requires pytest-cov): line-level coverage on app/
python3 -m pytest --cov=app --cov-report=term-missing
```

Observed results:
- **Pytest**: `61 passed`
- **Flake8**: Exit code `0` (0 violations across `app/`, `tests/`, and `scripts/`)

## 3. Legacy Incremental Manual Verification Scripts (`scripts/test_*.py`)

Prior to introducing `pytest` (`commit 402f833`), incremental scripts were written under `scripts/test_*.py` to verify each milestone interactively against `data/walletwise.db`:
- **Read-only / API checks**: `test_inheritance.py`, `test_account_repository.py`, `test_constraints.py`, `test_frankfurter_client.py`, `test_exchange_rate_service.py`, `test_currency_conversion.py`, `test_transfer_record.py`.
- **Mutating demo scripts**: `test_database.py`, `test_accounts.py`, `test_account_service.py`, `test_payment.py`, `test_transfer.py`, `test_fraud_alert.py`, `test_alert_status.py`, `test_exchange_rate_repository.py` — these write directly to `data/walletwise.db` and should only be executed when intentionally mutating a fresh demo database, whereas `python3 -m pytest -v` should be used for repeatable automated verification.
