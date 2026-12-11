# Database Design & Relational Integrity

This document specifies WalletWise's SQLite schema, constraints, triggers, normalization properties, migration sequence, and CRUD ledger design.

## 1. Schema Composition

The schema spans three DDL definitions plus migration-managed triggers and indexes:
- Core ledger & fraud schema: [`app/database/schema.sql`](../app/database/schema.sql) (6 tables)
- FX rate cache table: [`app/etl/exchange_rates.sql`](../app/etl/exchange_rates.sql) (`exchange_rates`)
- ETL audit history: [`app/etl/etl_history.sql`](../app/etl/etl_history.sql) (`etl_runs`, `etl_run_items`, 2 indexes)
- FX validation triggers: [`scripts/migrate_transaction_fx_validation.py`](../scripts/migrate_transaction_fx_validation.py) (`trg_validate_transaction_fx_insert`, `trg_validate_transaction_fx_update`)
- Analytics covering index: [`scripts/analyze_query_plan.py`](../scripts/analyze_query_plan.py) (`idx_transactions_merchant_analytics`)
- Analytics view: [`app/analytics/merchant_analysis.sql`](../app/analytics/merchant_analysis.sql) (`v_merchant_transaction_analysis`)

## 2. Foreign Key Enforcement & Deletion Semantics

Every SQLite connection obtained via [`app/database/connection.py`](../app/database/connection.py) executes:

```sql
PRAGMA foreign_keys = ON;
```

SQLite defaults to `PRAGMA foreign_keys = 0` per new connection; verifying `app.database.connection.get_connection()` returns `1` ensures referential integrity is active for every query.

| Child Table | Column | Parent Table | `ON DELETE` Policy | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| `customer_accounts` | `customer_id` | `customers(customer_id)` | `RESTRICT` | Prevents deleting customers who own accounts |
| `customer_accounts` | `account_id` | `accounts(account_id)` | `RESTRICT` | Prevents deleting accounts linked to customers |
| `transactions` | `source_account_id` | `accounts(account_id)` | `NO ACTION` (immediate) | Prevents deleting accounts with ledger history |
| `transactions` | `destination_account_id` | `accounts(account_id)` | `NO ACTION` (immediate) | Prevents deleting transfer recipient accounts |
| `transactions` | `merchant_id` | `merchants(merchant_id)` | `NO ACTION` (immediate) | Prevents deleting merchants referenced by payments |
| `fraud_alerts` | `transaction_id` | `transactions(transaction_id)` | `RESTRICT` | Protects audit alerts from orphaned references |
| `etl_run_items` | `run_id` | `etl_runs(run_id)` | `CASCADE` | Row items belong strictly to their parent run lifecycle |

## 3. Domain Constraints & Triggers

### `accounts`
- `account_type IN ('SAVINGS', 'BUSINESS')`
- `balance_paise >= 0` (integer minor units; prevents negative wallet balances at DB level)
- `currency = 'INR'`
- `status IN ('ACTIVE', 'FROZEN', 'CLOSED')`

### `transactions`
Enforces two composite table-level `CHECK` constraints:
1. **Type-to-participant invariant**:
   - `PAYMENT` & `REFUND`: `merchant_id IS NOT NULL AND destination_account_id IS NULL`
   - `TRANSFER`: `merchant_id IS NULL AND destination_account_id IS NOT NULL AND destination_account_id != source_account_id`
   - `DEPOSIT` & `WITHDRAWAL`: `merchant_id IS NULL AND destination_account_id IS NULL`
2. **Currency-to-INR invariant** (reinforced by `BEFORE INSERT` and `BEFORE UPDATE OF currency, amount_minor, exchange_rate, amount_inr_paise` triggers):
   - `currency = 'INR'` $\implies$ `exchange_rate IS NULL AND amount_inr_paise = amount_minor`
   - `currency != 'INR'` $\implies$ `exchange_rate > 0 AND amount_inr_paise > 0`

### `fraud_alerts` & `etl_runs` / `etl_run_items`
- `fraud_alerts.severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')`
- `fraud_alerts.status IN ('OPEN', 'INVESTIGATING', 'RESOLVED', 'DISMISSED')`
- `etl_runs.status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED')`, all row counts `>= 0`
- `etl_run_items.outcome IN ('IMPORTED', 'SKIPPED', 'FAILED')`, `UNIQUE(run_id, row_number)`

## 4. Third Normal Form (3NF) Analysis

1. **1NF**: All columns are atomic scalar values (no repeating groups or delimited arrays; multi-owner accounts are decomposed into `customer_accounts`).
2. **2NF**: Single-column surrogate primary keys (`customer_id`, `account_id`, `merchant_id`, `transaction_id`, `alert_id`, `exchange_rate_id`, `run_id`, `item_id`) eliminate partial dependencies; `customer_accounts` has composite PK `(customer_id, account_id)` with zero non-key attributes.
3. **3NF**: Non-key attributes depend strictly on their primary key (`merchant_name` and `category` live only in `merchants`, not duplicated in `transactions`; FX rates live in `exchange_rates` keyed by `(base_currency, quote_currency, requested_date)`).
   - **Deliberate historical snapshot note**: `transactions` stores both `exchange_rate` and `amount_inr_paise` at transaction time. Because `amount_inr_paise` depends on `Decimal` `ROUND_HALF_UP` rounding of the exact API rate at import time (whereas SQLite stores `exchange_rate` as `REAL`), persisting `amount_inr_paise` as an immutable ledger snapshot avoids floating-point recalculation drift in analytics and fraud checks.

## 5. Idempotent Migration Design

- `scripts/init_db.py`: Uses `CREATE TABLE IF NOT EXISTS` on all 6 core tables (`schema.sql`).
- `scripts/migrate_transaction_types.py`: Inspects `sqlite_master` for `'DEPOSIT'` and `'WITHDRAWAL'` in `transactions`; exits immediately without touching the table when already present (and rebuilds with `PRAGMA foreign_key_check` if upgrading an older schema).
- `scripts/migrate_exchange_rates.py` & `scripts/migrate_etl_history.py`: Use `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS`.
- `scripts/migrate_transaction_fx_validation.py`: Validates all existing rows first and raises `RuntimeError` if inconsistent data exists before creating triggers via `CREATE TRIGGER IF NOT EXISTS`.

## 6. CRUD Demonstration & Ledger Integrity Assessment

| Entity | Create | Read | Update | Delete |
| :--- | :--- | :--- | :--- | :--- |
| `customers` | CLI Option 10 (`create_customer`) & setup/seed scripts | CLI Option 1 (`show_customers`) | CLI Option 12 (`update_customer`) | CLI Option 14 (`delete_customer`, rejected if linked to accounts) |
| `accounts` | CLI Option 11 (`create_account`) & setup/seed scripts | CLI Option 2 (`show_accounts`), `get_account_by_id` | Balance via Options 3–6/ETL; status via Option 13 (`ACTIVE`/`FROZEN`/`CLOSED`) | CLI Option 15 (`delete_account`, rejected if balance > 0 or transaction history exists) |
| `merchants` | `seed_merchants.py`, `expand_merchants.py` | CLI Option 6 / `show_merchants` | Not exposed | Restricted by `transactions` FK |
| `transactions` | `account_service` & `import_foreign_transactions.py` | CLI Option 7 (`show_transactions`), `v_merchant_transaction_analysis` | **Disallowed** (immutable financial ledger) | **Disallowed** (ledger integrity) |
| `fraud_alerts` | `fraud_service.detect_high_value_payment` | CLI Option 8 (`show_fraud_alerts`), `get_all_alerts` | CLI Option 9 / `update_alert_status` (state-machine enforced) | **Disallowed** (audit integrity; uses `DISMISSED`/`RESOLVED`) |
| `exchange_rates` / `etl_runs` | ETL scripts & `exchange_rate_repository` | `get_exchange_rate`, `etl_runs` SQL queries | `etl_runs` updated upon completion | `etl_run_items` cascades only with parent run |

Financial ledger rows (`transactions`) and audit trails (`fraud_alerts`) are intentionally immutable/state-driven rather than arbitrarily editable or deletable. Customers and accounts with zero dependent ledger records can be safely deleted, while existing accounts with transaction history are protected by foreign-key checks and service validation.
