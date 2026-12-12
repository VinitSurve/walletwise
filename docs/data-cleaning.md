# Pandas Data Cleaning & Feature Engineering

This document explains WalletWise's data export, synthetic defect injection, Pandas cleaning rules, and reproducibility guarantees.

## 1. Pipeline Overview

```mermaid
flowchart LR
    DB[("walletwise.db (1,007 txns)")] -->|export_transactions.py| RAW["data/transactions_raw.csv"]
    RAW -->|create_dirty_dataset.py (seed=2026)| DIRTY["data/transactions_dirty.csv"]
    DIRTY -->|clean_transactions.py| CLEAN["data/transactions_clean.csv (996 rows)"]
    DIRTY -->|clean_transactions.py| REPORT["data/cleaning_report.csv"]
    RAW -->|analyze_transactions.py| ANALYTICS["data/merchant_analysis.csv"]
```

> **Why analytics reads `transactions_raw.csv` instead of `transactions_clean.csv`:** `transactions_dirty.csv` deliberately corrupts 20 sampled records from the exported dataset so `clean_transactions.py` can demonstrate Pandas remediation. `analyze_transactions.py` reads the uncorrupted SQLite export (`transactions_raw.csv`) so its merchant rankings reconcile directly with the SQLite view `v_merchant_transaction_analysis`.

## 2. Injected Quality Defects (`scripts/create_dirty_dataset.py`)

With `RANDOM_SEED = 2026`, `dataframe.sample(n=20, random_state=2026)` selects 20 distinct rows and injects five defect categories:
1. **Duplicate `transaction_id` (5 rows)**: Copies `selected_indices[5:10]` IDs onto `selected_indices[0:5]`.
2. **Negative amounts (3 rows)**: Sets `amount_minor = -5000` on `selected_indices[10:13]`.
3. **Inconsistent currency codes (4 rows)**: Sets `selected_indices[13:17]` to `"inr"`, `" INR "`, `"Rs"`, and `"usd"`.
4. **Missing required fields (2 rows)**: Sets `transaction_date = None` (`selected_indices[17]`) and `status = None` (`selected_indices[18]`).
5. **Invalid date string (1 row)**: Sets `transaction_date = "32-15-2026"` (`selected_indices[19]`).

## 3. Cleaning Rules & Decisions (`scripts/clean_transactions.py`)

| Step | Rule & Pandas Logic | Disposition | Records Removed (Current Run) |
| :--- | :--- | :--- | :---: |
| 1. Duplicate IDs | `duplicated(subset=["transaction_id"], keep="first")` | Keeps first occurrence, drops subsequent duplicates | 5 |
| 2. Amount Validation | `pd.to_numeric(..., errors="coerce")`; reject `isna()`, `<= 0`, or non-integer (`% 1 != 0`) | Removes negative/zero/non-numeric/fractional minor amounts | 3 |
| 3. Currency Standardization | Strip + uppercase; map `RS`/`RUPEE`/`RUPEES` $\to$ `INR`; accept `{"INR", "USD", "EUR", "GBP"}`; preserve `currency_original` | Normalizes dirty aliases (`"inr"`, `" INR "`, `"Rs"`, `"usd"`) without losing valid records or `EUR`/`GBP` FX rows | 0 |
| 4. Status Validation | Strip + uppercase; validate against `{"SUCCESS", "FAILED", "PENDING", "REVERSED", "CANCELLED"}` | Removes `NaN` or unrecognized statuses | 1 |
| 5. Date Parsing | `pd.to_datetime(..., format="mixed", errors="coerce")`; track missing vs unparseable separately | Removes 1 missing date and 1 invalid `"32-15-2026"` date | 2 |
| 6. Essential Field & Numeric ID Integrity | Coerce `transaction_id` & `source_account_id` to integers (`% 1 == 0`); strip & reject blank `external_reference` / `transaction_type` | Prevents non-numeric IDs or empty strings from silently becoming `<NA>` during casting | 0 |
| 7. Nullable Integer/Float Casting | Cast IDs & `amount_minor` to `Int64`, monetary FX columns to `Float64` | Preserves nullable FK columns (`destination_account_id`, `merchant_id`) | — |
| 8. FX Protection & Conversion Status | `INR` sets `amount_inr_paise = amount_minor`, `exchange_rate = pd.NA`, `conversion_status = "NOT_REQUIRED"`. Foreign rows with valid `exchange_rate > 0` & `amount_inr_paise > 0` keep values (`"CONVERTED"`). Unconverted foreign rows (e.g., row `411` mutated to `"usd"` without a rate) have `amount_inr_paise` and `exchange_rate` cleared to `pd.NA` (`"PENDING_RATE"`). | Prevents unconverted foreign amounts from masquerading as INR while preserving legitimate ETL FX conversions | — |

## 4. Feature Engineering

`clean_transactions.py` appends seven deterministic derived columns to `transactions_clean.csv`:
- `currency_original`: Raw pre-normalized currency string for auditability.
- `conversion_status`: `NOT_REQUIRED`, `CONVERTED`, or `PENDING_RATE`.
- `transaction_year`, `transaction_month`, `transaction_day`, `transaction_hour`: Integer calendar/time features extracted via `.dt`.
- `transaction_date_only`: Date component (`YYYY-MM-DD`).
- `is_successful`: Boolean (`status == "SUCCESS"`).

## 5. Observed Output Summary

From the verified run on `data/transactions_raw.csv` (1,007 rows):
- Input rows (`transactions_dirty.csv`): **1,007**
- Total rows removed: **11** (`cleaning_report.csv`)
- Output clean rows (`transactions_clean.csv`): **996** (`766` `SUCCESS`, `230` `FAILED`; `450` `PAYMENT`, `208` `WITHDRAWAL`, `189` `TRANSFER`, `149` `DEPOSIT`)
- Engineered-column aggregations (`clean_transactions.py` prints `groupby` breakdowns over `conversion_status` — `NOT_REQUIRED: 992`, `CONVERTED: 3`, `PENDING_RATE: 1` — and `[transaction_year, transaction_month, is_successful]`).
- FX preservation check: `WW-FX-2026-0001` (`USD`), `WW-FX-2026-0002` (`EUR`), `WW-FX-2026-0003` (`GBP`) retain their exact rates and `amount_inr_paise` with `conversion_status = CONVERTED`; dirty row `411` (`WW-SYN-000407`, mutated to `"usd"`) has `amount_inr_paise = NaN` and `conversion_status = PENDING_RATE`.
