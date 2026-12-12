# WalletWise: Digital Wallet Ledger, Multi-Currency ETL, and Merchant Analytics Platform

**Course:** MCA Semester I — Major Project (Case Study No. 13, Variant C)  
**Platform:** Python 3.14, SQLite 3, Pandas, Requests, Pytest  

---

## 1. Abstract

WalletWise is a modular digital wallet ledger and financial analytics application built for a Delhi-based wallet scenario targeting **15,000 customers** and **40,000 transactions/month** (demonstrated on a simulated dataset of **103 customers** and **1,007 transactions**). The system enforces database-level integrity through a normalized nine-table schema with `PRAGMA foreign_keys = ON`, `CHECK` constraints, and validation triggers; models wallet types through object-oriented inheritance (`Account`, `SavingsWallet`, `BusinessWallet`); and executes atomic deposits, withdrawals, peer-to-peer transfers, and merchant payments using integer minor units (paise) and `decimal.Decimal` arithmetic. Beyond core ledger operations, WalletWise integrates a reproducible 1,000-transaction synthetic dataset generator, a Pandas data-cleaning workflow with automated defect reporting, an idempotent foreign-currency (`USD`, `EUR`, `GBP`) ETL pipeline backed by the Frankfurter v2 historical exchange-rate API and `.env` configuration, rule-based high-value fraud alert lifecycle management, and cross-validated SQL/Pandas merchant analytics. Across automated validation, all **61 `pytest` tests** pass, `flake8` reports **0 violations**, and SQL and Pandas analytics reconcile identically across **346** successful merchant payments totaling **₹166,320.20** across **25** merchants.

---

## 2. Problem Statement

Modern digital wallet platforms must maintain strict ledger consistency while supporting heterogeneous operations—domestic transfers, merchant checkouts, cross-border currency conversions, fraud monitoring, and executive spend analytics. Naive implementations frequently suffer from binary floating-point rounding drift, partial transaction commits during failures, missing referential integrity, unlogged batch imports that double-charge accounts on retry, and analytics queries whose top-N percentage denominators omit tail merchants. WalletWise addresses these engineering challenges in an auditable, deterministic, and testable academic system.

---

## 3. Objectives

1. **Relational Integrity & Precision:** Design a Third Normal Form (3NF) SQLite database storing monetary amounts in integer paise (`balance_paise`, `amount_minor`, `amount_inr_paise`) with active foreign-key enforcement, domain `CHECK` constraints, and currency validation triggers.
2. **Modular OOP & Atomic Ledger Services:** Separate presentation (`app/cli.py`), services (`app/services/`), repositories (`app/repositories/`), and OOP models (`app/models/account.py`) while enforcing atomic commit/rollback semantics.
3. **Fraud Monitoring:** Flag high-value successful merchant payments in INR without duplicate alerts and enforce a finite state machine for alert investigation.
4. **Data Engineering & Analytics Reconciliation:** Generate reproducible synthetic data, clean deliberately corrupted records using Pandas, rank the top 20 merchants by INR payment volume using SQL window functions (with an all-merchant denominator), and reconcile SQL output against Pandas.
5. **Resilient Multi-Currency ETL:** Ingest foreign-currency CSV payments via the Frankfurter v2 REST API with persistent rate caching, exponential-backoff retries, `ROUND_HALF_UP` Decimal conversion, idempotency, and run/row audit logging.

---

## 4. System Design and Methodology

WalletWise follows a layered architecture:

- **Presentation (`app/main.py`, `app/cli.py`)**: A menu-driven CLI (options `0`–`15`) exposes customer registration, account creation, contact/status updates, safe deletion of unused records, wallet operations, and fraud alert management, handling invalid inputs, `ValueError`, `sqlite3.Error`, `KeyboardInterrupt`, and `EOFError` cleanly.
- **Services & Repositories**: `account_service.py` executes atomic ledger mutations (`deposit`, `withdraw`, `transfer`, `pay_merchant`) using parameterized SQL (`?` placeholders). `account_repository.py` retrieves accounts and instantiates `SavingsWallet` or `BusinessWallet`. `fraud_service.py` provides `detect_high_value_payment` and `update_alert_status`. `exchange_rate_service.py` coordinates cache-first lookups via `exchange_rate_repository.py` and `FrankfurterClient`.
- **Analytics & ETL Pipelines (`app/analytics/`, `scripts/`)**: Standalone idempotent Python modules handle schema initialization/migrations, seeding, synthetic data generation, CSV export, defect injection/cleaning, ETL ingestion, and SQL/Pandas analytics verification.

```mermaid
flowchart LR
    CLI["CLI (app/cli.py)"] --> Svc["Account & Fraud Services"]
    ETL["FX ETL (import_foreign_transactions.py)"] --> FX["ExchangeRateService + Frankfurter v2"]
    Svc --> DB[("SQLite walletwise.db (PRAGMA foreign_keys = ON)")]
    ETL --> DB
    FX --> DB
    DB --> SQL["View v_merchant_transaction_analysis"]
    DB --> Pandas["Pandas Export, Cleaning & Analytics"]
    SQL --> Verify["run_sql_analytics.py Reconciliation"]
    Pandas --> Verify
```

---

## 5. Database and OOP Implementation

### 5.1 Relational Schema (3NF)
The SQLite schema (`data/walletwise.db`) consists of **9 tables**, **2 triggers**, **3 explicit indexes**, and **1 view**:

- **Core Ledger (`app/database/schema.sql`)**: `customers` (unique email/phone), `accounts` (`SAVINGS`/`BUSINESS`, `balance_paise >= 0`, `currency = 'INR'`, `status` lifecycle), `customer_accounts` (composite PK resolving M:N joint ownership with `ON DELETE RESTRICT`), `merchants`, `transactions` (immutable ledger enforcing participant combinations per `transaction_type` and INR/FX invariants), and `fraud_alerts` (`ON DELETE RESTRICT`).
- **ETL & Audit (`app/etl/`)**: `exchange_rates` (unique `(base_currency, quote_currency, requested_date)`), `etl_runs`, and `etl_run_items` (`ON DELETE CASCADE`, `UNIQUE(run_id, row_number)`).
- **Triggers (`trg_validate_transaction_fx_insert`, `trg_validate_transaction_fx_update`)**: Enforce that `INR` rows carry `exchange_rate IS NULL` and `amount_inr_paise = amount_minor`, whereas foreign rows carry `exchange_rate > 0` and `amount_inr_paise > 0`.

Every connection returned by `app/database/connection.py` enables `PRAGMA foreign_keys = ON`. Transaction records are intentionally non-editable and non-deletable via CLI to preserve financial ledger integrity; status transitions replace destructive deletes on accounts and fraud alerts.

### 5.2 Object-Oriented Inheritance & Fraud Lifecycle
`Account` defines common state (`account_id`, `balance_paise`) and methods (`get_balance()`, `display_details()`). `SavingsWallet` and `BusinessWallet` override `display_details()` using `super()`. In `fraud_service.py`, `detect_high_value_payment` inspects `amount_inr_paise` on successful `PAYMENT` rows, prevents duplicate `HIGH_VALUE_PAYMENT` alerts per transaction, and `update_alert_status` restricts transitions to `OPEN` → `{INVESTIGATING, DISMISSED}` and `INVESTIGATING` → `{RESOLVED, DISMISSED}`, rejecting transitions such as `OPEN` → `RESOLVED` or reopening terminal alerts.

---

## 6. Data Cleaning and Analytics

### 6.1 Synthetic Generation & Pandas Remediation
Using `Faker` and `random.Random(2026)`, `scripts/generate_synthetic_data.py` generated **100** synthetic customers/accounts and **1,000** transactions (`WW-SYN-000001`–`001000`). Combined with manual/CLI records and 3 foreign payments, `data/walletwise.db` holds **1,007 transactions** (`1,004` `INR`, `1` `USD`, `1` `EUR`, `1` `GBP`).

To validate data-cleaning logic without modifying database truth, `scripts/create_dirty_dataset.py` injects 20 deterministic defects into `data/transactions_raw.csv`, and `scripts/clean_transactions.py` remediates them:

- Removed **11** invalid records: **5** duplicate `transaction_id`s, **3** negative amounts (`-5000`), **1** missing status, **1** missing date, and **1** invalid date (`"32-15-2026"`).
- Standardized **4** currency variants (`"inr"`, `" INR "`, `"Rs"`, `"usd"`) while preserving `currency_original` and accepting `{"INR", "USD", "EUR", "GBP"}`.
- Protected downstream analytics by preserving valid ETL conversions (`conversion_status = "CONVERTED"`) while clearing stale INR amounts on unconverted foreign rows (`"PENDING_RATE"`), outputting **996** clean rows with derived date and status features.

### 6.2 Merchant Spend Analytics & Query Plan Optimization
`app/analytics/merchant_analysis.sql` defines `v_merchant_transaction_analysis` using CTEs (`merchant_totals`, `ranked_merchants`) and window functions (`RANK()`, `ROW_NUMBER()`, `SUM(total_value_paise) OVER ()`). Crucially, the denominator aggregates **all 25 qualifying merchants** before applying `LIMIT 20`.

| Metric | Verified Result |
| :--- | :--- |
| Total qualifying successful payments | **346** payments (`25` merchants) |
| Total platform merchant payment value | **₹166,320.20** (`16,632,020` paise) |
| #1 Merchant | **Uber** (`TRANSPORT`, 16 txns, **₹9,416.09**, **5.66%**) |
| #2 Merchant | **Reliance Digital** (`ELECTRONICS`, 17 txns, **₹8,835.26**, **5.31%**) |
| #3 Merchant | **Apple Store** (`ELECTRONICS`, 15 txns, **₹8,140.70**, **4.89%**) |
| #8 Merchant (includes 3 FX payments) | **Amazon** (`E-COMMERCE`, 17 txns, **₹7,154.72**, **4.30%**) |
| Top 20 share vs. Ranks 21–25 share (unrounded aggregate) | **84.50%** (SQL & Pandas exact match) vs. **15.50%** |
| SQL vs. Pandas reconciliation (`run_sql_analytics.py`) | Exact match (`< 1e-9`) across merchants, counts, values, shares, and aggregate |

`scripts/analyze_query_plan.py` creates `idx_transactions_merchant_analytics(transaction_type, status, merchant_id, amount_inr_paise)`. `EXPLAIN QUERY PLAN` shifts from `SCAN t` to `SEARCH t USING COVERING INDEX idx_transactions_merchant_analytics (transaction_type=? AND status=?)`, confirming index selection without extrapolating unmeasured runtime gains at 1,007 rows.

---

## 7. External API Integration and ETL

`app/config.py` loads optional `.env` settings (`.env.example`: `WALLETWISE_DB_PATH`, `FRANKFURTER_API_URL`, `FRANKFURTER_TIMEOUT_SECONDS`, `ETL_INPUT_CSV`; Frankfurter v2 is keyless). `FrankfurterClient` retrieves historical rates from `https://api.frankfurter.dev/v2/rate/{base}/{quote}?date={YYYY-MM-DD}` with a 15s default timeout, up to 3 attempts with exponential backoff (`1s`, `2s`) for HTTP `429`/`5xx`, `Timeout`, and `ConnectionError`, `parse_float=Decimal` JSON parsing, and strict payload validation. `ExchangeRateService` checks `exchange_rates` first and rounds converted INR amounts with `ROUND_HALF_UP`.

On `2026-12-01`, the ETL ingested three foreign-currency merchant payments to Amazon (Account `2`):

- `WW-FX-2026-0001`: `10.00 USD` × `92.25` = **₹922.50** (`92,250` paise)
- `WW-FX-2026-0002`: `5.00 EUR` × `100.61` = **₹503.05** (`50,305` paise)
- `WW-FX-2026-0003`: `5.00 GBP` × `120.56` = **₹602.80** (`60,280` paise)

Each row executes inside `BEGIN IMMEDIATE` (verifying `ACTIVE` account status, sufficient balance, and merchant existence) with rollback on error. Repeat runs skip existing `external_reference` keys before calling the API, logging summaries in `etl_runs`, `etl_run_items`, and `logs/etl.log`.

---

## 8. Testing and Results

| Check | Scope | Result |
| :--- | :--- | :--- |
| `python3 -m pytest -v` | Repository, services, customer/account CRUD & deletion guards, `.env` config, fraud state machine, ETL batch/rollback/account-status, mocked Frankfurter retries/errors, Pandas cleaner, SQL/Pandas analytics, CLI invalid input | **61 passed** |
| `python3 -m flake8 app tests scripts` | PEP 8 style, unused imports, and syntax checks | **Exit 0 (0 violations)** |
| Live Frankfurter API & ETL idempotency | `test_frankfurter_client.py` + isolated Run 1 / Run 2 ETL | Run 1: `3 imported`; Run 2: `3 skipped`, balance unchanged |
| Constraint & Migration verification | Isolated temp DB pass 1 & pass 2 | All FK, `ON DELETE RESTRICT`, `CHECK`, and FX trigger violations rejected; migrations idempotent |

---

## 9. Conclusion, Limitations & AI Disclosure

WalletWise demonstrates an end-to-end financial ledger and analytics pipeline combining normalized SQLite storage, Python OOP, Pandas cleaning, external REST ETL, and SQL window analytics.

**Implemented vs. Future Work:** All core wallet operations, customer/account CLI CRUD with ledger-protection guards, `.env` configuration, DB constraints/triggers, OOP models, synthetic data generation, Pandas cleaning, Frankfurter ETL with audit logging, fraud alert detection/transitions, SQL/Pandas analytics reconciliation, and 61 automated tests are **implemented and verified**. Current **limitations** include the simulated academic dataset size (`103` customers, `1,007` transactions) vs. the Delhi business target (`15,000` customers, `40,000` txns/month—high-concurrency production would outgrow single-writer SQLite), `INR`-only wallet balances, two-decimal currency assumptions, `REAL` rate storage, explicit fraud invocation, script-based merchant setup, and lack of large-scale timing benchmarks. **Future work** includes automated fraud hooks, CLI merchant/joint-link actions, multi-exponent ISO-4217 support, and PostgreSQL/100k+ row benchmarking.

**AI Assistance Disclosure:** AI coding/documentation tools assisted with code audit, unit test expansion, report/documentation drafting, and PDF formatting; all code, SQL, ETL runs, `pytest`, and `flake8` outputs were verified directly against the repository.
