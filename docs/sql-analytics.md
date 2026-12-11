# SQL Analytics & Query Optimization

This document covers WalletWise's analytical SQL view, window-function share denominator semantics, SQL-vs-Pandas cross-validation, and index query-plan analysis.

## 1. Merchant Analytics View (`app/analytics/merchant_analysis.sql`)

The view `v_merchant_transaction_analysis` evaluates all successful merchant payments normalized to INR (`amount_inr_paise`) across two CTE stages:

1. **`merchant_totals`**:
   - Joins `transactions AS t` with `merchants AS m` (`INNER JOIN` on `merchant_id`).
   - Filters `t.transaction_type = 'PAYMENT'`, `t.status = 'SUCCESS'`, and `t.amount_inr_paise IS NOT NULL` (encompassing both domestic INR payments and ETL-imported `USD`/`EUR`/`GBP` payments).
   - Groups by `(m.merchant_id, m.merchant_name, m.category)` and computes `COUNT(t.transaction_id)`, `SUM(t.amount_inr_paise)`, and `AVG(t.amount_inr_paise)`.
2. **`ranked_merchants`**:
   - Applies window functions across the **entire** aggregated merchant set (25 merchants):
     - `RANK() OVER (ORDER BY total_value_paise DESC) AS value_rank`
     - `ROW_NUMBER() OVER (ORDER BY total_value_paise DESC, merchant_id ASC) AS merchant_rank`
     - `SUM(total_value_paise) OVER () AS all_merchant_total_paise`
3. **Final Projection**:
   - Computes unrounded `total_value_paise * 100.0 / all_merchant_total_paise AS share_percentage` so downstream aggregations (such as summing top-20 shares) avoid cumulative 2-decimal per-row rounding drift (`84.46%` vs `84.50%`), while display layers format to `:.2f%`.

## 2. Percentage Denominator Verification

`SUM(total_value_paise) OVER ()` executes inside the view **before** `LIMIT 20` is applied by `scripts/run_sql_analytics.py`. Similarly, `scripts/analyze_transactions.py` sums `merchant_summary["total_value_paise"].sum()` **before** `merchant_summary.head(20)`.

Verified totals across `data/walletwise.db`:
- **All 25 qualifying merchants**: `346` successful payments, `16,632,020` paise (`₹166,320.20`).
- **Top 20 merchants (unrounded aggregate)**: **`84.50%`** (`14,053,810 / 16,632,020 × 100 = 84.49851551405061%`) in both SQL and Pandas.
- **Remaining 5 merchants (Ranks 21–25: Zepto, Coursera, Croma, Myntra, MakeMyTrip)**: **`15.50%`** (`2,578,210 / 16,632,020 × 100 = 15.50148448594939%`).

## 3. SQL vs. Pandas Reconciliation (`scripts/run_sql_analytics.py`)

`run_sql_analytics.py` performs an outer join on `merchant_id` between the SQL view top-20 query and `data/merchant_analysis.csv`, verifying five invariants:
- `Same top 20 merchants: True` (`_merge == "both"` for all 20 rows)
- `Same transaction counts: True`
- `Same transaction values: True` (`total_value_paise`)
- `Same percentage shares: True` (unrounded per-merchant share difference `< 1e-9`)
- `Same top-20 aggregate share: True` (`84.50%` vs `84.50%`, exact difference `< 1e-9`)

### Fresh-Clone Reproducibility Note
Running `scripts.expand_merchants` **after** `scripts.generate_synthetic_data` (alongside `scripts.test_transfer` and `scripts.test_payment`, as documented in `README.md`) redistributes synthetic `PAYMENT` rows round-robin across all 25 merchants and reproduces the **84.50%** top-20 share (`₹166,320.15` on live Dec 11 Frankfurter rate `EUR/INR = 100.60` vs. `₹166,320.20` on Dec 4 cached rate `100.61`). Skipping post-generation redistribution (random 25-merchant selection) or omitting `test_payment` yields different valid distributions (`86.97%` and `84.48%`), with SQL and Pandas matching identically in all cases.

## 4. Index & `EXPLAIN QUERY PLAN` Analysis (`scripts/analyze_query_plan.py`)

The script drops (if present) and recreates a composite covering index:

```sql
CREATE INDEX idx_transactions_merchant_analytics
ON transactions (
    transaction_type,
    status,
    merchant_id,
    amount_inr_paise
);
```

| Stage | SQLite Execution Plan |
| :--- | :--- |
| **Before Indexing** | `SCAN t` $\rightarrow$ `SEARCH m USING INTEGER PRIMARY KEY (rowid=?)` $\rightarrow$ `USE TEMP B-TREE FOR GROUP BY` $\rightarrow$ `USE TEMP B-TREE FOR ORDER BY` |
| **After Indexing** | `SEARCH t USING COVERING INDEX idx_transactions_merchant_analytics (transaction_type=? AND status=?)` $\rightarrow$ `SEARCH m USING INTEGER PRIMARY KEY (rowid=?)` $\rightarrow$ `USE TEMP B-TREE FOR GROUP BY` $\rightarrow$ `USE TEMP B-TREE FOR ORDER BY` |

When querying `v_merchant_transaction_analysis` directly, SQLite also uses `SEARCH t USING COVERING INDEX idx_transactions_merchant_analytics (transaction_type=? AND status=?)` inside the `merchant_totals` co-routine.

**Methodological Caution:** `EXPLAIN QUERY PLAN` confirms SQLite's query planner switched from a full table scan (`SCAN t`) to a covering index range search (`SEARCH t USING COVERING INDEX`). At the current academic dataset size (1,007 rows), index selection alone does not prove measurable wall-clock speedup; benchmark verification on larger datasets would be needed to quantify runtime gains.
