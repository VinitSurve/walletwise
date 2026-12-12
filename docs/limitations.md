# Limitations, Assumptions & Future Scope

This document transparently records known design boundaries, assumptions, and realistic extensions for WalletWise.

## 1. Current Design Assumptions & Limitations

1. **Single Ledger Wallet Currency (`INR`)**:
   - `accounts.currency` is constrained to `'INR'`, and `accounts.balance_paise` stores balances in integer INR paise.
   - Multi-currency support (`USD`, `EUR`, `GBP`) applies to incoming transactions converted to INR at ETL ingestion time rather than multi-currency wallet holdings.
2. **Two-Decimal Minor Unit Assumption**:
   - `ExchangeRateService.convert_to_inr` divides `amount_minor` by `Decimal("100")` and quantizes to `Decimal("0.01")`. Currencies with 0 or 3 decimal places (e.g., `JPY`, `KWD`) are outside the current supported set (`INR`, `USD`, `EUR`, `GBP`).
3. **SQLite `REAL` Storage for Exchange Rates**:
   - Monetary conversion runs in `decimal.Decimal` (`ROUND_HALF_UP`), and the rounded result is stored as exact integer `amount_inr_paise`. However, `exchange_rates.exchange_rate` and `transactions.exchange_rate` are stored in SQLite `REAL` (64-bit IEEE-754 float) columns.
4. **ETL Scope (`SUCCESS` `PAYMENT` Only)**:
   - `scripts/import_foreign_transactions.py` validates account existence, `status = 'ACTIVE'`, and sufficient `balance_paise`, and enforces `status = 'ACTIVE'` in the atomic balance update. It currently imports `SUCCESS` `PAYMENT` rows only (`FAILED`, `PENDING`, or non-`PAYMENT` foreign rows are rejected).
5. **Manual / On-Demand Fraud Detection Invocation**:
   - `fraud_service.detect_high_value_payment` evaluates transactions when called explicitly (e.g., via service calls or verification scripts) rather than automatically inside `account_service.pay_merchant` or `import_foreign_transactions.py`.
6. **Synthetic & CLI Scope**:
   - Customer and account Create/Read/Update/safe Delete are exposed in `app/cli.py` (Options `1`, `2`, `10`–`15`); deleting customers or accounts with linked accounts, non-zero balances, or existing transactions is intentionally blocked to protect ledger integrity. Merchant creation remains script-based (`seed_merchants.py`, `expand_merchants.py`).
   - `generate_synthetic_data.py` generates synthetic timestamps over `-30d` to `now`, so re-seeding a brand-new database on a different calendar date shifts transaction timestamps (while customer names, types, amounts, merchants, and statuses remain deterministic via `RANDOM_SEED = 2026`).
7. **Variant C Target Workload vs. Academic Dataset & Query Plan Evaluation**:
   - Case Study 13 (Variant C) describes a **Delhi-based** platform targeting **15,000 customers** and **40,000 transactions/month**. The current simulated academic dataset contains **103 customers**, **102 accounts**, and **1,007 transactions** (exceeding the 1,000-row minimum without fabricating 15,000 rows).
   - While SQLite can store 40,000 rows/month (~480,000/year) for single-process workloads, high-concurrency production traffic at 15,000+ active users would require WAL concurrency tuning or migrating to a client-server database (e.g., PostgreSQL).
   - `analyze_query_plan.py` verifies SQLite's optimizer switch from `SCAN t` to `SEARCH t USING COVERING INDEX` via `EXPLAIN QUERY PLAN` on 1,007 rows; runtime latency benchmarking on large datasets has not been performed.

## 2. Future Improvements

- **Automated Inline Fraud Scoring**: Trigger `detect_high_value_payment` (plus velocity/burst rules) automatically after successful `pay_merchant` and foreign-currency ETL commits.
- **Joint Ownership & Merchant CLI Management**: Expose joint account linking (`customer_accounts`) and merchant management in `app/cli.py` (currently handled by setup/seed scripts).
- **Full Repository Consolidation**: Move remaining direct SQL queries in `account_service.py`, `fraud_service.py`, and `cli.py` into dedicated repository classes.
- **Currency Exponent Registry**: Parameterize currency minor-unit divisors (`100`, `1`, `1000`) per ISO-4217 code and store exact decimal rate strings (`TEXT`) alongside numeric values if regulatory rate precision is required.
- **Scale Benchmarking**: Stress-test `idx_transactions_merchant_analytics` at 100,000+ rows to measure actual query execution time alongside `EXPLAIN QUERY PLAN`.
