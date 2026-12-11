# WalletWise — Digital Wallet Ledger, Multi-Currency ETL & Merchant Analytics System

## 1. Project Overview

**WalletWise** is an MCA Semester I Python and SQLite digital wallet platform combining transactional ledger management, object-oriented account modeling, rule-based fraud alerting, synthetic data generation, Pandas data cleaning, multi-currency ETL via the Frankfurter exchange-rate API, and SQL/Pandas merchant analytics.

All monetary values are stored in integer minor units (paise for INR; cents/pence for foreign currencies) and converted with Python `decimal.Decimal` arithmetic (`ROUND_HALF_UP`) to avoid binary floating-point rounding drift.

For deep-dive technical specifications beyond this overview, see the documentation in [`docs/`](docs/):
- [Architecture](docs/architecture.md)
- [Database Design](docs/database-design.md)
- [Data Cleaning](docs/data-cleaning.md)
- [ETL Documentation](docs/etl-documentation.md)
- [SQL Analytics](docs/sql-analytics.md)
- [Testing](docs/testing.md)
- [Limitations & Assumptions](docs/limitations.md)

---

## 2. Business Problem and Objectives

Digital payment platforms handle high volumes of deposits, withdrawals, peer-to-peer transfers, and merchant payments across domestic and international currencies while needing strong auditability and analytics.

**Objectives:**
- Enforce relational integrity and ledger invariants in SQLite (`PRAGMA foreign_keys = ON`, `CHECK`, `UNIQUE`, and SQL conversion triggers).
- Model wallet accounts through Python OOP inheritance (`Account`, `SavingsWallet`, `BusinessWallet`) backed by a repository and service layer.
- Support atomic wallet operations (deposit, withdrawal, transfer, merchant payment) with rollback on error.
- Detect high-value merchant payments and manage fraud alert lifecycles via strict state transitions.
- Generate a reproducible synthetic transaction dataset, demonstrate Pandas cleaning on injected quality defects, and reconcile SQL and Pandas merchant analytics.
- Ingest historical foreign-currency merchant payments (`USD`, `EUR`, `GBP`) into INR via the Frankfurter API with persistent rate caching, idempotency, and run-level/row-level audit trails.

---

## 3. Business Question Being Answered

> **Which top 20 merchants account for the largest share of successful merchant payment value (normalized to INR across domestic and foreign-currency transactions), and what percentage of total successful platform merchant payment volume does each contribute?**

This question requires:
1. Filtering strictly to `transaction_type = 'PAYMENT'`, `status = 'SUCCESS'`, and `amount_inr_paise IS NOT NULL`.
2. Converting foreign-currency (`USD`, `EUR`, `GBP`) merchant payments to INR paise using historical Frankfurter exchange rates.
3. Computing each merchant's percentage share against **all** qualifying merchants (25 total in the project dataset), not only the top 20 subset.
4. Reconciling SQL view results (`v_merchant_transaction_analysis`) with an independent Pandas pipeline.

---

## 4. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Language** | Python 3.14 (`.venv` runtime) |
| **Database** | SQLite 3 (`data/walletwise.db`) |
| **Data Processing** | Pandas `3.1.2` |
| **HTTP Client / API** | Requests `2.34.2` + Frankfurter API v2 (`https://api.frankfurter.dev/v2`) |
| **Synthetic Data** | Faker `40.69.0` + Python `random.Random(2026)` |
| **Precision Math** | `decimal.Decimal` (`ROUND_HALF_UP`) + integer paise |
| **Testing & Linting** | `pytest 9.2.0`, `flake8 7.5.0` |

---

## 5. System Architecture

WalletWise separates presentation (`app/cli.py`), business/domain services (`app/services/`), database repositories (`app/repositories/`), domain models (`app/models/`), ETL/API integration (`app/etl/`), analytics SQL (`app/analytics/`), and pipeline scripts (`scripts/`).

```mermaid
flowchart TB
    CLI["CLI Menu (app/cli.py via app/main.py)"] --> AccSvc["Account Service (app/services/account_service.py)"]
    CLI --> FraudSvc["Fraud Service (app/services/fraud_service.py)"]
    CLI --> DBConn["SQLite Connection (PRAGMA foreign_keys = ON)"]

    AccSvc --> DBConn
    FraudSvc --> DBConn
    AccRepo["Account Repository (app/repositories/account_repository.py)"] --> Models["Account / SavingsWallet / BusinessWallet"]
    AccRepo --> DBConn

    ETLScript["Foreign Currency ETL (scripts/import_foreign_transactions.py)"] --> FXSvc["Exchange Rate Service"]
    FXSvc --> RateRepo["Exchange Rate Repository"]
    FXSvc --> FXClient["FrankfurterClient (API v2)"]
    FXClient -->|HTTPS JSON| Frankfurter["api.frankfurter.dev/v2"]
    ETLScript --> DBConn
    ETLScript --> ETLLog["logs/etl.log"]
    RateRepo --> DBConn

    DBConn --> SQLite[("data/walletwise.db")]

    SQLite --> AnalyticsSQL["app/analytics/merchant_analysis.sql (v_merchant_transaction_analysis)"]
    SQLite --> ExportScript["scripts/export_transactions.py"]
    ExportScript --> RawCSV["data/transactions_raw.csv"]
    RawCSV --> DirtyScript["scripts/create_dirty_dataset.py"] --> CleanScript["scripts/clean_transactions.py"]
    RawCSV --> PandasAnalytics["scripts/analyze_transactions.py"] --> AnalysisCSV["data/merchant_analysis.csv"]
    AnalyticsSQL --> Reconcile["scripts/run_sql_analytics.py"]
    AnalysisCSV --> Reconcile
```

See [docs/architecture.md](docs/architecture.md) for component responsibilities and transaction boundaries.

---

## 6. ER Diagram

```mermaid
erDiagram
    customers ||--o{ customer_accounts : owns
    accounts ||--o{ customer_accounts : linked_to
    accounts ||--o{ transactions : source_account
    accounts ||--o{ transactions : destination_account
    merchants ||--o{ transactions : receives_payment
    transactions ||--o{ fraud_alerts : triggers
    etl_runs ||--o{ etl_run_items : logs

    customers {
        INTEGER customer_id PK
        TEXT full_name
        TEXT email UK
        TEXT phone UK
        TEXT created_at
    }
    accounts {
        INTEGER account_id PK
        TEXT account_type
        INTEGER balance_paise
        TEXT currency
        TEXT status
        TEXT created_at
    }
    customer_accounts {
        INTEGER customer_id PK,FK
        INTEGER account_id PK,FK
    }
    merchants {
        INTEGER merchant_id PK
        TEXT merchant_name
        TEXT category
        TEXT email UK
        TEXT created_at
    }
    transactions {
        INTEGER transaction_id PK
        TEXT external_reference UK
        TEXT transaction_type
        INTEGER source_account_id FK
        INTEGER destination_account_id FK
        INTEGER merchant_id FK
        INTEGER amount_minor
        TEXT currency
        REAL exchange_rate
        INTEGER amount_inr_paise
        TEXT status
        TEXT transaction_date
        TEXT created_at
    }
    fraud_alerts {
        INTEGER alert_id PK
        INTEGER transaction_id FK
        TEXT alert_type
        TEXT description
        TEXT severity
        TEXT status
        TEXT created_at
    }
    exchange_rates {
        INTEGER exchange_rate_id PK
        TEXT base_currency
        TEXT quote_currency
        TEXT requested_date
        TEXT rate_date
        REAL exchange_rate
        TEXT provider
        TEXT fetched_at
    }
    etl_runs {
        INTEGER run_id PK
        TEXT source_file
        TEXT started_at
        TEXT completed_at
        TEXT status
        INTEGER total_rows
        INTEGER imported_rows
        INTEGER skipped_rows
        INTEGER failed_rows
        TEXT error_summary
    }
    etl_run_items {
        INTEGER item_id PK
        INTEGER run_id FK
        INTEGER row_number
        TEXT external_reference
        TEXT outcome
        TEXT message
        TEXT processed_at
    }
```

---

## 7. Database Tables and Relationships

WalletWise defines **9 tables**, **2 triggers**, **3 explicit indexes** (plus SQLite autoindexes on `UNIQUE`/`PRIMARY KEY`), and **1 analytics view**:

| Table | Purpose | Key Constraints & Relationships |
| :--- | :--- | :--- |
| `customers` | Customer directory | `email` UNIQUE, `phone` UNIQUE |
| `accounts` | Wallet accounts (`SAVINGS` / `BUSINESS`) | `balance_paise >= 0`, `currency = 'INR'`, `status IN ('ACTIVE','FROZEN','CLOSED')` |
| `customer_accounts` | Many-to-many customer/account ownership (including joint accounts) | Composite PK `(customer_id, account_id)`, `ON DELETE RESTRICT` |
| `merchants` | Merchant master catalog | `email` UNIQUE |
| `transactions` | Immutable financial ledger | `external_reference` UNIQUE, `amount_minor > 0`, type-dependent `CHECK` rules, FX `CHECK` & triggers |
| `fraud_alerts` | High-value payment alerts | FK `transaction_id` `ON DELETE RESTRICT`, severity & status `CHECK`s |
| `exchange_rates` | Cached historical FX rates | `UNIQUE(base_currency, quote_currency, requested_date)`, `exchange_rate > 0` |
| `etl_runs` | Foreign-currency ETL batch headers | Status `CHECK ('RUNNING','SUCCESS','PARTIAL','FAILED')` |
| `etl_run_items` | Row-level ETL outcomes | FK `run_id` `ON DELETE CASCADE`, `UNIQUE(run_id, row_number)` |

Database triggers `trg_validate_transaction_fx_insert` and `trg_validate_transaction_fx_update` enforce currency conversion invariants on inserts and updates. See [docs/database-design.md](docs/database-design.md) for full schema and 3NF details.

---

## 8. Account Inheritance Explanation

Defined in [`app/models/account.py`](app/models/account.py) and instantiated polymorphically by [`app/repositories/account_repository.py`](app/repositories/account_repository.py):

- **`Account` (Base Class)**: Stores `account_id` and `balance_paise`, provides `get_balance()` (`balance_paise / 100`) and `display_details()`.
- **`SavingsWallet(Account)`**: Inherits base attributes/methods via `super().__init__(...)` and overrides `display_details()` to label `"Account Type: Savings Wallet"` before calling `super().display_details()`.
- **`BusinessWallet(Account)`**: Inherits base attributes/methods and overrides `display_details()` to label `"Account Type: Business Wallet"`.

`get_account_by_id(account_id)` maps the SQLite `account_type` column (`'SAVINGS'` or `'BUSINESS'`) to the corresponding subclass (`SavingsWallet` or `BusinessWallet`), or returns `None` if not found.

---

## 9. Project Directory Structure

```text
walletwise/
├── app/
│   ├── analytics/
│   │   └── merchant_analysis.sql         # View v_merchant_transaction_analysis
│   ├── database/
│   │   ├── connection.py                 # SQLite connector with PRAGMA foreign_keys = ON
│   │   └── schema.sql                    # Core 6-table DDL
│   ├── etl/
│   │   ├── etl_history.sql               # etl_runs & etl_run_items DDL + indexes
│   │   ├── exchange_rates.sql            # exchange_rates cache table DDL
│   │   ├── frankfurter_client.py         # Frankfurter v2 API client (retries, Decimal)
│   │   └── logging_config.py             # File logger writing to logs/etl.log
│   ├── models/
│   │   └── account.py                    # Account, SavingsWallet, BusinessWallet
│   ├── repositories/
│   │   ├── account_repository.py         # Polymorphic Account lookup
│   │   └── exchange_rate_repository.py   # Cached FX rate lookup & persistence
│   ├── services/
│   │   ├── account_service.py            # Deposit, withdraw, transfer, pay_merchant
│   │   ├── exchange_rate_service.py      # Cache-first FX lookup & ROUND_HALF_UP math
│   │   └── fraud_service.py              # High-value detection & alert state machine
│   ├── cli.py                            # Menu-driven terminal interface
│   └── main.py                           # CLI entry point
├── data/
│   ├── .gitkeep
│   └── foreign_transactions.csv          # Sample foreign-currency ETL input CSV (runtime DB & outputs gitignored)
├── docs/                                 # Detailed technical documentation
├── evidence/                             # Captured reproducible verification outputs
├── logs/                                 # ETL runtime logs (gitignored)
├── reports/
│   ├── WalletWise_Project_Report.md      # Academic project report (Markdown source)
│   └── WalletWise_Project_Report.pdf     # Academic project report (PDF)
├── scripts/                              # DB init, migrations, seeding, ETL, analytics, manual checks
├── tests/                                # Automated pytest suite (55 tests)
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## 10. Installation and Environment Setup

WalletWise uses a local Python virtual environment at `.venv/` and stores the SQLite database at `data/walletwise.db`. No `.env` file or API key is required because the Frankfurter v2 endpoint is public and keyless.

```bash
# 1. Clone the repository (macOS / zsh)
git clone https://github.com/VinitSurve/walletwise.git
cd walletwise

# 2. Create and activate the virtual environment
python3 -m venv .venv
source .venv/bin/activate
```

All commands below assume `.venv` is activated so `python3` points to `.venv/bin/python3`. (Alternatively, invoke `.venv/bin/python` directly.)

---

## 11. Dependency Installation

```bash
python3 -m pip install -r requirements.txt
```

Installed packages pinned in [`requirements.txt`](requirements.txt): `pandas==3.1.2`, `requests==2.34.2`, `Faker==40.69.0`, `pytest==9.2.0`, `flake8==7.5.0`.

---

## 12. Database Initialization and Migrations

All initialization and migration scripts are idempotent and safe to re-run without deleting existing records:

```bash
python3 -m scripts.init_db
python3 -m scripts.migrate_transaction_types
python3 -m scripts.migrate_exchange_rates
python3 -m scripts.migrate_etl_history
python3 -m scripts.migrate_transaction_fx_validation
```

To populate the initial 25 merchants (10 core + 15 expanded) and demo customer/wallet records (`account_id` 1 & 2) on a fresh database:

```bash
python3 -m scripts.seed_merchants
python3 -m scripts.expand_merchants
python3 -m scripts.test_database
python3 -m scripts.test_accounts
```

> **Note:** The repository workspace already contains a populated `data/walletwise.db` (103 customers, 102 accounts, 25 merchants, 1,007 transactions, 3 exchange rates, 1 fraud alert, 2 ETL runs). Running `init_db` and migrations on it preserves all existing data.

---

## 13. Synthetic Data Generation

Generate 100 synthetic customers/accounts (`synthetic0001`–`synthetic0100`) and 1,000 synthetic transactions (`WW-SYN-000001`–`WW-SYN-001000`) using `RANDOM_SEED = 2026`:

```bash
python3 -m scripts.generate_synthetic_data
```

If new merchants were added after synthetic generation, redistribute synthetic payments evenly across merchants with:

```bash
python3 -m scripts.expand_merchants
```

`generate_synthetic_data.py` checks `email` and `external_reference` before inserting, making re-runs idempotent (`Existing transactions skipped: 1000`).

---

## 14. Data Cleaning Workflow

1. Export all transactions from SQLite to `data/transactions_raw.csv`:
   ```bash
   python3 -m scripts.export_transactions
   ```
2. Inject deterministic data-quality defects (`RANDOM_SEED = 2026`) into `data/transactions_dirty.csv`:
   ```bash
   python3 -m scripts.create_dirty_dataset
   ```
3. Clean the dirty dataset, engineer date/status features, and generate `data/transactions_clean.csv` and `data/cleaning_report.csv`:
   ```bash
   python3 -m scripts.clean_transactions
   ```

See [docs/data-cleaning.md](docs/data-cleaning.md) for rule-by-rule rationale.

---

## 15. CLI Execution Instructions

Start the interactive terminal wallet application:

```bash
python3 -m app.main
```

Menu options:
1. View Customers
2. View Accounts
3. Deposit Money
4. Withdraw Money
5. Transfer Money
6. Pay Merchant
7. View Transaction History
8. View Fraud Alerts
9. Update Fraud Alert Status
0. Exit

Invalid numeric IDs, amounts with `<= 0` or more than two decimal places, insufficient balances, invalid menu selections, and `Ctrl+C` / `EOF` are handled cleanly without crashing.

**CRUD & Ledger Integrity Note:** The interactive CLI creates financial `transactions`, reads `customers`, `accounts`, `merchants`, `transactions`, and `fraud_alerts`, and updates account balances and fraud alert statuses. Customer/account registration is handled by setup/seed scripts (`scripts.test_database`, `scripts.test_accounts`, `scripts.generate_synthetic_data`), and financial transaction rows are intentionally immutable (non-editable and non-deletable) to preserve ledger auditability.

---

## 16. SQL Analytics Execution

1. Run Pandas merchant aggregation (`data/merchant_analysis.csv`):
   ```bash
   python3 -m scripts.analyze_transactions
   ```
2. Create/refresh SQLite view `v_merchant_transaction_analysis` (`app/analytics/merchant_analysis.sql`) and compare SQL vs Pandas results:
   ```bash
   python3 -m scripts.run_sql_analytics
   ```

---

## 17. Frankfurter API and ETL Execution

1. Verify live Frankfurter API v2 connectivity:
   ```bash
   python3 -m scripts.test_frankfurter_client
   ```
2. Import foreign-currency merchant payments from `data/foreign_transactions.csv`:
   ```bash
   python3 -m scripts.import_foreign_transactions
   ```

Every run writes audit records to `etl_runs`, row-level outcomes (`IMPORTED` / `SKIPPED` / `FAILED`) to `etl_run_items`, cached FX rates to `exchange_rates`, and structured logs to `logs/etl.log`. See [docs/etl-documentation.md](docs/etl-documentation.md).

---

## 18. Fraud Detection Functionality

Implemented in [`app/services/fraud_service.py`](app/services/fraud_service.py):
- `detect_high_value_payment(transaction_id, threshold_paise, severity="MEDIUM")`: Evaluates successful `PAYMENT` transactions using `amount_inr_paise >= threshold_paise` (supporting both domestic INR and converted foreign payments). Prevents duplicate `HIGH_VALUE_PAYMENT` alerts per transaction.
- `update_alert_status(alert_id, new_status)`: Enforces allowed transitions (`OPEN -> {INVESTIGATING, DISMISSED}`, `INVESTIGATING -> {RESOLVED, DISMISSED}`, terminal `RESOLVED` and `DISMISSED`), rejecting invalid jumps such as `OPEN -> RESOLVED` or reopening closed alerts.

CLI options `8` and `9` inspect alerts and update investigation statuses. Manual verification script: `python3 -m scripts.test_fraud_alert`.

---

## 19. Testing and Linting Commands

```bash
# Run full automated pytest suite (55 tests)
python3 -m pytest -v

# Run flake8 across application, tests, and scripts
python3 -m flake8 app tests scripts
```

See [docs/testing.md](docs/testing.md) for test architecture and legacy verification scripts.

---

## 20. Query Optimization and Index Explanation

Inspect SQLite's execution plan before and after creating `idx_transactions_merchant_analytics` on `(transaction_type, status, merchant_id, amount_inr_paise)`:

```bash
python3 -m scripts.analyze_query_plan
```

- **Before index:** `SCAN t` (full table scan of `transactions`), `SEARCH m USING INTEGER PRIMARY KEY`, `USE TEMP B-TREE FOR GROUP BY`, `USE TEMP B-TREE FOR ORDER BY`.
- **After index:** `SEARCH t USING COVERING INDEX idx_transactions_merchant_analytics (transaction_type=? AND status=?)`.

Because the composite index leads with both equality predicates (`transaction_type`, `status`) and includes `merchant_id` and `amount_inr_paise` (with `transaction_id` implicitly present in the rowid leaf), SQLite satisfies the `transactions` filter and aggregation inputs directly from the index without reading base table pages. **Note:** `EXPLAIN QUERY PLAN` verifies access-path selection only; it does not by itself prove runtime speedup at 1,007 rows.

---

## 21. Sample Outputs and Actual Verified Findings

Verified against `data/walletwise.db` and captured in [`evidence/`](evidence/):

- **Automated Quality Gate:** `55 passed` (`pytest -v`), `0` `flake8` violations.
- **Database State:** 103 customers, 102 accounts, 25 merchants, 1,007 transactions (1,004 `INR`, 1 `USD`, 1 `EUR`, 1 `GBP`), 3 cached Frankfurter rates (`USD/INR = 92.25`, `EUR/INR = 100.61`, `GBP/INR = 120.56` on `2026-12-01`), 1 fraud alert (`Alert 1` on `Transaction 2`, `INVESTIGATING`), 2 recorded ETL runs.
- **Data Cleaning:** Out of `1,007` exported records in `transactions_dirty.csv`, `clean_transactions.py` removed `11` defective rows (5 duplicate `transaction_id`s, 3 negative amounts, 1 missing status, 1 missing date, 1 invalid date `32-15-2026`) and produced `996` clean rows while standardizing currency aliases (`inr`, ` INR `, `Rs`, `usd`) and preserving `EUR`/`GBP`/`USD` FX records.
- **Merchant Analytics Reconciliation:**
  - Qualifying successful payments: **346** payments across **25** merchants totaling **₹166,320.20** (`16,632,020` paise).
  - **#1 Merchant:** `Uber` (`TRANSPORT`, 16 txns, `₹9,416.09`, `5.66%`).
  - **#2 Merchant:** `Reliance Digital` (`ELECTRONICS`, 17 txns, `₹8,835.26`, `5.31%`).
  - **#3 Merchant:** `Apple Store` (`ELECTRONICS`, 15 txns, `₹8,140.70`, `4.89%`).
  - **#8 Merchant:** `Amazon` (`E-COMMERCE`, 17 txns, `₹7,154.72`, `4.30%`, incorporating the 3 ETL-imported foreign-currency payments totaling `₹2,028.35`).
  - **Top 20 Total Share (Unrounded Aggregate):** **84.50%** in both SQL and Pandas (`14,053,810 / 16,632,020 × 100 = 84.4985%`); remaining 5 merchants (#21–#25: Zepto, Coursera, Croma, Myntra, MakeMyTrip) account for **15.50%** (`2,578,210 / 16,632,020 × 100`) and are properly included in the denominator.
  - **SQL vs Pandas Validation:** `Same top 20 merchants: True`, `Same transaction counts: True`, `Same transaction values: True`, `Same percentage shares: True`, `Same top-20 aggregate share: True`.

---

## 22. Limitations and Assumptions

- Wallet balances are denominated solely in INR (`accounts.currency = 'INR'`); foreign-currency transactions are converted to INR at ETL import time.
- `ExchangeRateService.convert_to_inr` assumes 2 decimal places (`100` minor units per major unit) for supported currencies (`INR`, `USD`, `EUR`, `GBP`).
- `exchange_rate` columns in SQLite use `REAL` storage while conversions are calculated in `Decimal` (`ROUND_HALF_UP`).
- `scripts/import_foreign_transactions.py` processes `SUCCESS` `PAYMENT` rows for `ACTIVE` accounts (`FROZEN` and `CLOSED` accounts are rejected).
- `detect_high_value_payment` is invoked as a service call rather than triggered automatically inside `pay_merchant` / CLI.
- `generate_synthetic_data.py` uses a relative `-30d` to `now` window for synthetic timestamps when initializing a new DB.

Full details in [docs/limitations.md](docs/limitations.md).

---

## 23. Future Improvements

- Automatic high-value fraud evaluation hook inside payment and ETL workflows (with configurable threshold).
- Customer onboarding, account creation, and account freeze/close workflows in the CLI and service layer.
- Support for zero-decimal currencies (e.g., JPY) with explicit currency exponent metadata.
- Consolidating direct SQL writes in `account_service.py` and `fraud_service.py` behind dedicated repository interfaces.
- Automated benchmark harness on large-scale synthetic datasets (100k+ rows) to measure query runtime improvements beyond `EXPLAIN QUERY PLAN`.

---

## 24. Academic Project Scope and Synthetic-Data Disclaimer

WalletWise is an academic project developed for **MCA Semester I** coursework to demonstrate relational database design, Python OOP, Pandas data engineering, external REST API ETL integration, and SQL analytics. All customer names, phone numbers, email addresses, account balances, merchant transactions (`WW-SYN-*`, `WW-FX-*`), and fraud alerts are **entirely synthetic / simulated** for educational demonstration and carry no real financial value or personally identifiable information.

---

## 25. AI Assistance Disclosure

AI assistance (coding and documentation review assistants) was used during development and finalization for:
- Reviewing codebase architecture, identifying edge-case defects (such as `clean_transactions.py` currency filtering, unrounded SQL top-20 share reconciliation, ETL `ACTIVE` account enforcement, and CLI `EOFError` handling), and expanding unit test coverage (`tests/test_exchange_rate_service.py`, `tests/test_clean_transactions.py`, `tests/test_cli.py`, `tests/test_analytics.py`, and updated `tests/test_foreign_transaction_etl.py`).
- Structuring and drafting technical documentation (`README.md`, `docs/*.md`), evidence traceability (`evidence/finalization-checklist.md`), and the academic project report (`reports/WalletWise_Project_Report.md` and `.pdf`).

All code changes, SQL queries, ETL runs, `pytest` tests, `flake8` lint checks, and reported numeric metrics were directly executed and verified against the project repository and SQLite database.
