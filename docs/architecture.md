# System Architecture

This document details WalletWise's layered module structure, runtime call flows, transaction boundaries, and OOP design choices. Designed for Case Study 13 (Variant C: a **Delhi-based** digital wallet targeting **15,000 customers** and **40,000 transactions/month**), the codebase separates configuration (`app/config.py` with `.env` support), presentation, services, repositories, and analytics cleanly.

## 1. Layered Component Responsibilities

```mermaid
flowchart LR
    subgraph Presentation["Presentation Layer"]
        MAIN["app/main.py"]
        CLI["app/cli.py"]
    end

    subgraph Services["Service Layer"]
        ACCSVC["account_service.py"]
        FRDSVC["fraud_service.py"]
        FXSVC["exchange_rate_service.py"]
    end

    subgraph Repositories["Repository Layer"]
        ACCREPO["account_repository.py"]
        FXREPO["exchange_rate_repository.py"]
    end

    subgraph Domain["Domain Models"]
        ACC["Account / SavingsWallet / BusinessWallet"]
    end

    subgraph ExternalAndDB["Database & External Integrations"]
        CONN["connection.py (PRAGMA foreign_keys = ON)"]
        FXCLIENT["frankfurter_client.py"]
        LOG["logging_config.py"]
    end

    MAIN --> CLI
    CLI --> ACCSVC
    CLI --> FRDSVC
    CLI --> CONN
    ACCSVC --> CONN
    FRDSVC --> CONN
    ACCREPO --> ACC
    ACCREPO --> CONN
    FXSVC --> FXREPO
    FXSVC --> FXCLIENT
    FXREPO --> CONN
```

### Package Breakdown

- **Entry & Presentation (`app/main.py`, `app/cli.py`)**:
  - `app/main.py` invokes `run_cli()`.
  - `app/cli.py` validates interactive inputs (`read_id`, `read_amount` using `Decimal`) and maps choices `0`–`9` to read queries and service actions while catching `ValueError`, `sqlite3.Error`, `KeyboardInterrupt`, and `EOFError`.
- **Domain Models (`app/models/account.py`)**:
  - Defines `Account(account_id, balance_paise)` with `get_balance()` and `display_details()`, plus specialized subclasses `SavingsWallet` and `BusinessWallet`.
- **Repositories (`app/repositories/`)**:
  - `account_repository.get_account_by_id(account_id)` translates a row from `accounts` (`SAVINGS` / `BUSINESS`) into the appropriate `SavingsWallet` or `BusinessWallet` instance (or `None`).
  - `exchange_rate_repository` encapsulates `get_exchange_rate(...)` and `save_exchange_rate(...)` using `INSERT OR IGNORE` idempotency against `exchange_rates`.
- **Services (`app/services/`)**:
  - `account_service`: Enforces positive integer paise (`validate_amount`), verifies `ACTIVE` status and sufficient balances, performs single-transaction ledger writes (`DEPOSIT`, `WITHDRAWAL`, `TRANSFER`, `PAYMENT`), and rolls back on failure.
  - `fraud_service`: Evaluates `SUCCESS` `PAYMENT` records against an INR threshold (`detect_high_value_payment`), prevents duplicate alerts, and validates alert state transitions (`update_alert_status`).
  - `exchange_rate_service`: Orchestrates internal 1:1 INR lookup, database cache check, Frankfurter fallback fetch, and `Decimal` conversion with `ROUND_HALF_UP`.

## 2. Transaction Atomicity & Concurrency Boundaries

WalletWise avoids split-commit inconsistencies by executing balance mutations and ledger inserts inside a single SQLite transaction per operation:

1. **Withdrawals & Merchant Payments**: Perform an atomic conditional `UPDATE accounts SET balance_paise = balance_paise - ? WHERE account_id = ? AND status = 'ACTIVE' AND balance_paise >= ?`. Only if `rowcount == 1` does the function insert the `transactions` row and `commit()`. Otherwise it inspects the failure cause (missing account, inactive status, or insufficient balance) and raises `ValueError` after `rollback()`.
2. **Transfers**: Debit source (`ACTIVE` and `balance_paise >= amount_paise`), credit destination (`ACTIVE`), and insert the `TRANSFER` record before committing. If the destination account is missing or `FROZEN`/`CLOSED`, the `except Exception` block calls `connection.rollback()`, automatically undoing the source debit (verified in `test_transfer_rolls_back_if_destination_is_inactive`).
3. **Foreign-Currency ETL (`scripts/import_foreign_transactions.py`)**: Opens `BEGIN IMMEDIATE` per row, re-verifies `external_reference` uniqueness, validates account balance and merchant existence, inserts the `PAYMENT` transaction, deducts INR paise from the account, and commits — isolating failures to individual rows so valid rows proceed while failed rows roll back cleanly.

## 3. Repository vs. Direct Service SQL Note

During project evolution (`commit 402f833`), `account_repository.py` was refactored to focus on polymorphic `Account` retrieval while `account_service.py` retained direct parameterized SQL calls via `get_connection()`. Similarly, `app/cli.py` read-views (`show_customers`, `show_accounts`, `show_merchants`, `show_transactions`) issue read-only parameterized/static queries directly. Both `account_service` and `fraud_service` cleanly isolate DB connections via module-level `get_connection`, enabling seamless `monkeypatch` isolation in `pytest`.
