# WalletWise — Digital Wallet Ledger, Multi-Currency ETL & Merchant Analytics

**Case Study 13 (Variant C):** Digital Wallet Transaction Monitoring System in Python & SQLite (MCA Semester I Major Project — Delhi-based digital wallet scenario designed for a target scale of **15,000 customers** and **40,000 transactions/month**, demonstrated on a simulated dataset of **103 customers** and **1,007 transactions**).

WalletWise simulates a digital wallet platform using integer minor units (paise/cents) and `decimal.Decimal` arithmetic (`ROUND_HALF_UP`). It combines a normalized SQLite ledger, OOP wallet inheritance, a menu-driven CLI with safe CRUD operations, rule-based fraud alert monitoring, synthetic data generation, Pandas data cleaning, historical Frankfurter exchange-rate ETL, and reconciled SQL/Pandas merchant analytics.

Detailed technical references live in [`docs/`](docs/): [Architecture](docs/architecture.md) · [Database Design](docs/database-design.md) · [Data Cleaning](docs/data-cleaning.md) · [ETL](docs/etl-documentation.md) · [SQL Analytics](docs/sql-analytics.md) · [Testing](docs/testing.md) · [Limitations](docs/limitations.md) · [Academic Report (PDF)](reports/WalletWise_Project_Report.pdf).

---

## 1. Business Problem & Question

> **Which top 20 merchants account for the largest share of successful merchant payment value (normalized to INR across domestic and foreign-currency transactions), and what percentage of total successful platform merchant payment volume does each contribute?**

Key objectives:
- Enforce relational integrity and non-negative balances in SQLite (`PRAGMA foreign_keys = ON`, `CHECK`, `UNIQUE`, and FX triggers).
- Model `SavingsWallet` and `BusinessWallet` via Python inheritance (`Account`) and execute atomic deposits, withdrawals, transfers, and merchant payments.
- Flag high-value payments and manage fraud alert investigation transitions (`OPEN` → `INVESTIGATING` → `RESOLVED` / `DISMISSED`).
- Clean corrupted transaction exports with Pandas, convert `USD`/`EUR`/`GBP` payments via Frankfurter API v2, and verify that SQL (`v_merchant_transaction_analysis`) and Pandas top-20 rankings match using an all-merchant denominator.

---

## 2. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Runtime & CLI** | Python 3.14, standard library `sqlite3`, `decimal.Decimal` |
| **Database** | SQLite 3 (`data/walletwise.db`, 9 tables, 2 triggers, 3 explicit indexes, 1 view) |
| **Data & Analytics** | `pandas==3.1.2`, SQLite CTEs & window functions (`RANK`, `ROW_NUMBER`, `SUM() OVER ()`) |
| **External API & Seed** | `requests==2.34.2` (Frankfurter API v2), `Faker==40.69.0` |
| **Testing & Lint** | `pytest==9.2.0`, `flake8==7.5.0` |

---

## 3. Architecture & ER Diagram

```mermaid
flowchart LR
    CLI["CLI (app/cli.py)"] --> Svc["Account & Fraud Services"]
    ETL["FX ETL (scripts/import_foreign_transactions.py)"] --> FX["ExchangeRateService + Frankfurter v2"]
    Svc --> DB[("SQLite walletwise.db (PRAGMA foreign_keys = ON)")]
    ETL --> DB
    FX --> DB
    DB --> View["View v_merchant_transaction_analysis"]
    DB --> Pandas["Export, Clean & Analyze (Pandas)"]
    View --> Compare["run_sql_analytics.py Reconciliation"]
    Pandas --> Compare
```

```mermaid
erDiagram
    customers ||--o{ customer_accounts : owns
    accounts ||--o{ customer_accounts : linked_to
    accounts ||--o{ transactions : source_account
    accounts ||--o{ transactions : destination_account
    merchants ||--o{ transactions : receives_payment
    transactions ||--o{ fraud_alerts : triggers
    etl_runs ||--o{ etl_run_items : logs

    customers { INTEGER customer_id PK TEXT full_name TEXT email UK TEXT phone UK }
    accounts { INTEGER account_id PK TEXT account_type INTEGER balance_paise TEXT currency TEXT status }
    customer_accounts { INTEGER customer_id PK,FK INTEGER account_id PK,FK }
    merchants { INTEGER merchant_id PK TEXT merchant_name TEXT category TEXT email UK }
    transactions { INTEGER transaction_id PK TEXT external_reference UK TEXT transaction_type INTEGER source_account_id FK INTEGER destination_account_id FK INTEGER merchant_id FK INTEGER amount_minor TEXT currency REAL exchange_rate INTEGER amount_inr_paise TEXT status TEXT transaction_date }
    fraud_alerts { INTEGER alert_id PK INTEGER transaction_id FK TEXT alert_type TEXT severity TEXT status }
    exchange_rates { INTEGER exchange_rate_id PK TEXT base_currency TEXT quote_currency TEXT requested_date TEXT rate_date REAL exchange_rate }
    etl_runs { INTEGER run_id PK TEXT source_file TEXT status INTEGER total_rows INTEGER imported_rows INTEGER skipped_rows INTEGER failed_rows }
    etl_run_items { INTEGER item_id PK INTEGER run_id FK INTEGER row_number TEXT external_reference TEXT outcome }
```

---

## 4. Database, OOP & CRUD Design

- **Database & 3NF:** `schema.sql` creates 6 core tables; ETL migrations add 3 supporting tables and FX triggers. `customer_accounts` resolves many-to-many joint account ownership (`ON DELETE RESTRICT`). See [docs/database-design.md](docs/database-design.md).
  | Table | Justification |
  | :--- | :--- |
  | `customers` | Customer profile directory with unique `email` and `phone` |
  | `accounts` | Wallet balances in integer paise (`SAVINGS`/`BUSINESS`, `balance_paise >= 0`, `ACTIVE`/`FROZEN`/`CLOSED`) |
  | `customer_accounts` | Junction table supporting joint ownership between `customers` and `accounts` (`ON DELETE RESTRICT`) |
  | `merchants` | Merchant master catalog (`merchant_name`, `category`) |
  | `transactions` | Append-only ledger (`PAYMENT`, `TRANSFER`, `REFUND`, `DEPOSIT`, `WITHDRAWAL`) with FX & type checks |
  | `fraud_alerts` | High-value payment monitoring alerts and investigation states |
  | `exchange_rates` | Persistent historical FX rate cache preventing repeated Frankfurter API lookups |
  | `etl_runs` | Batch execution metadata (`RUNNING`/`SUCCESS`/`PARTIAL`/`FAILED` and row totals) |
  | `etl_run_items` | Row-level ETL outcome audit log (`IMPORTED`/`SKIPPED`/`FAILED`) |
- **OOP Inheritance (`app/models/account.py` & `app/repositories/account_repository.py`):** `Account` defines `balance_paise`, `get_balance()`, and `display_details()`. `SavingsWallet` and `BusinessWallet` override `display_details()`. `get_account_by_id()` returns the matching subclass instance.
- **CRUD & Ledger Integrity:**
  - **Customers & Accounts (CLI Options `1`, `2`, `10`–`15`):** Register customers, create `SAVINGS`/`BUSINESS` accounts, view customers/accounts, update customer contact info or account status (`ACTIVE`/`FROZEN`/`CLOSED`), and safely delete unused accounts/customers (blocked if any transactions, non-zero balance, or linked accounts exist).
  - **Transactions & Fraud Alerts (CLI Options `3`–`9`):** Deposits, withdrawals, transfers, and merchant payments append immutable ledger entries atomically (`commit`/`rollback`). Transactions cannot be edited or deleted so audit trails stay intact. Fraud alerts transition strictly along `OPEN → {INVESTIGATING, DISMISSED}` and `INVESTIGATING → {RESOLVED, DISMISSED}`.

---

## 5. Project Structure

```text
walletwise/
├── app/
│   ├── analytics/merchant_analysis.sql      # View v_merchant_transaction_analysis
│   ├── database/{connection.py,schema.sql}  # SQLite connection (FK=ON) & core DDL
│   ├── etl/{etl_history.sql,exchange_rates.sql,frankfurter_client.py,logging_config.py}
│   ├── models/account.py                    # Account, SavingsWallet, BusinessWallet
│   ├── repositories/                        # Account & exchange-rate lookups
│   ├── services/                            # account_service, exchange_rate_service, fraud_service
│   ├── config.py                            # Optional .env loader & path/API defaults
│   ├── cli.py & main.py                     # Menu-driven CLI (options 0-15)
├── .env.example                             # Sample environment settings (no secrets)
├── data/{.gitkeep,foreign_transactions.csv} # Runtime DB & CSV outputs are gitignored
├── docs/                                    # Detailed technical documentation
├── evidence/                                # Captured outputs & requirement checklist
├── reports/                                 # 3-page academic report (MD + PDF)
├── scripts/                                 # DB init, migrations, seed, ETL, cleaning, analytics
└── tests/                                   # 61 isolated pytest tests
```

---

## 6. Installation & Setup (macOS / zsh)

Optional configuration settings (`WALLETWISE_DB_PATH`, `FRANKFURTER_API_URL`, `FRANKFURTER_TIMEOUT_SECONDS`, `ETL_INPUT_CSV`) can be placed in `.env` (loaded automatically by `app/config.py`). Because Frankfurter API v2 is public and keyless, defaults work out of the box without creating `.env`.

```bash
# 1. Clone repository
git clone https://github.com/VinitSurve/walletwise.git
cd walletwise

# 2. Optional: customize settings via .env (never commit .env)
cp .env.example .env

# 3. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 4. Install pinned dependencies
python3 -m pip install -r requirements.txt
```

---

## 7. Database Initialization & Canonical Dataset Setup

Run scripts as Python modules (`python3 -m ...`) from the repository root. All initialization and migration scripts are idempotent and safe to re-run without deleting existing records.

```bash
# 1. Initialize schema and migrations
python3 -m scripts.init_db
python3 -m scripts.migrate_transaction_types
python3 -m scripts.migrate_exchange_rates
python3 -m scripts.migrate_etl_history
python3 -m scripts.migrate_transaction_fx_validation

# 2. Seed initial merchants (10), demo customers/accounts (IDs 1-2), and baseline demo transactions
python3 -m scripts.seed_merchants
python3 -m scripts.test_database
python3 -m scripts.test_accounts
python3 -m scripts.test_transfer
python3 -m scripts.test_payment

# 3. Generate 100 synthetic customers/accounts and 1,000 transactions (seed=2026),
#    then expand to 25 merchants and distribute synthetic payments round-robin
python3 -m scripts.generate_synthetic_data
python3 -m scripts.expand_merchants

# 4. Import foreign-currency payments (USD, EUR, GBP) via Frankfurter API v2
python3 -m scripts.import_foreign_transactions
```

> **Reproducibility Note:** Running `expand_merchants` *after* `generate_synthetic_data` (plus `test_transfer` / `test_payment` above) reproduces the canonical 25-merchant round-robin distribution (**84.50%** top-20 share). Running `expand_merchants` *before* `generate_synthetic_data` (random merchant assignment) or skipping `test_payment` yields different valid distributions (`86.97%` and `84.48%`), and live Frankfurter reference rates for `2026-12-01` may differ by a few paise (`100.61` vs `100.60` `EUR/INR`). SQL and Pandas match identically on whichever dataset is generated.

---

## 8. Running CLI, Cleaning, Analytics & Tests

```bash
# Interactive wallet CLI (options 0-15)
python3 -m app.main

# Pandas export, synthetic defect injection & cleaning workflow
python3 -m scripts.export_transactions
python3 -m scripts.create_dirty_dataset
python3 -m scripts.clean_transactions

# SQL & Pandas merchant analytics reconciliation + query plan check
python3 -m scripts.analyze_transactions
python3 -m scripts.run_sql_analytics
python3 -m scripts.analyze_query_plan

# Automated tests & PEP 8 / pyflakes lint check
python3 -m pytest -v
python3 -m flake8 app tests scripts
```

---

## 9. Verified Results Summary

Verified on the local project database (`data/walletwise.db`, captured in [`evidence/`](evidence/)) and tested end-to-end in a fresh virtual environment:

- **Pytest & Flake8:** **61 passed** in `pytest -v`; **0 violations** from `flake8 app tests scripts`.
- **Database State:** `103` customers, `102` accounts, `25` merchants, `1,007` transactions (`1,004` `INR`, `1` `USD`, `1` `EUR`, `1` `GBP`), `3` cached FX rates, `1` fraud alert, `2` ETL runs.
- **Data Cleaning:** `1,007` raw/dirty rows → `996` clean rows (`11` removed: 5 duplicate IDs, 3 negative amounts, 1 missing status, 1 missing date, 1 invalid date `32-15-2026`; `EUR`/`GBP`/`USD` preserved).
- **Merchant Analytics (`v_merchant_transaction_analysis` vs. Pandas):**
  - Qualifying payments: **346** across **25** merchants totaling **₹166,320.20** (`16,632,020` paise; top merchant: `Uber` at `₹9,416.09` / `5.66%`; `Amazon` #8 at `₹7,154.72` / `4.30%` including 3 FX payments).
  - Unrounded Top-20 Share: **84.50%** in both SQL and Pandas (`14,053,810 / 16,632,020 × 100`); remaining 5 merchants (#21–#25) hold **15.50%**.
- **Query Optimization (`EXPLAIN QUERY PLAN`):** Creating `idx_transactions_merchant_analytics(transaction_type, status, merchant_id, amount_inr_paise)` transitions `transactions` from `SCAN t` to `SEARCH t USING COVERING INDEX`. (Access-path change only; runtime benchmarking at scale was not performed.)

---

## 10. Limitations, Disclaimer & AI Disclosure

- **Limitations:** Wallet accounts store `INR` balances only (foreign currencies convert on ETL import using 2-decimal assumptions and `REAL` rate columns); fraud detection runs on service invocation rather than automatically inside CLI checkout; customer/account deletion is blocked whenever ledger history or linked accounts exist; `generate_synthetic_data.py` uses `-30d..now` relative timestamps. See [docs/limitations.md](docs/limitations.md).
- **Academic Disclaimer:** Developed for **MCA Semester I** coursework. All customer, merchant, balance, and transaction data is synthetic/simulated.
- **AI Assistance Disclosure:** AI coding and documentation assistants were used for code review, bug fixes, test expansion, documentation structuring, and PDF formatting; all code, SQL queries, ETL runs, `pytest`, and `flake8` outputs were directly executed and verified against this repository.
