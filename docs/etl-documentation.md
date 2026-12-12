# Multi-Currency ETL & Frankfurter API Integration

This document details WalletWise's external exchange-rate retrieval, Decimal financial conversion, idempotent CSV ingestion, error handling, and audit logging.

## 1. ETL Processing Flow

```mermaid
flowchart TD
    CSV["data/foreign_transactions.csv"] --> Load["Pandas CSV Load & Text Standardization"]
    Load --> RunInit["INSERT INTO etl_runs (RUNNING)"]
    RunInit --> RowLoop{"For each CSV row"}
    RowLoop --> ValidateRow["Validate external_reference, currency in {USD,EUR,GBP}, amount_minor > 0, status = SUCCESS"]
    ValidateRow -->|Validation error| LogFail["Record FAILED in etl_run_items & etl.log"]
    ValidateRow -->|Valid| DupCheck{"external_reference exists in transactions?"}
    DupCheck -->|Yes| LogSkip["Record SKIPPED (no API call, no debit)"]
    DupCheck -->|No| CacheCheck{"Rate cached in exchange_rates?"}
    CacheCheck -->|Hit| UseCache["Use DB rate (source = DATABASE)"]
    CacheCheck -->|Miss| CallAPI["GET api.frankfurter.dev/v2/rate/{base}/INR?date=YYYY-MM-DD"]
    CallAPI -->|Retryable 429/5xx, Timeout, ConnError| Retry{"Attempt < 3?"}
    Retry -->|Yes| Backoff["Exponential backoff (1s, 2s)"] --> CallAPI
    Retry -->|No| LogFail
    CallAPI -->|200 Valid JSON| SaveRate["INSERT OR IGNORE into exchange_rates"] --> Calc["Decimal * rate -> ROUND_HALF_UP -> int paise"]
    UseCache --> Calc
    Calc --> Txn["BEGIN IMMEDIATE: verify ACTIVE account, balance >= inr_paise & merchant"]
    Txn -->|Error / Insufficient balance| Rollback["ROLLBACK"] --> LogFail
    Txn -->|Success| Commit["INSERT transaction + debit account + COMMIT"] --> LogImp["Record IMPORTED in etl_run_items & etl.log"]
    LogFail --> NextRow["Next row"]
    LogSkip --> NextRow
    LogImp --> NextRow
    NextRow --> Summary["UPDATE etl_runs (SUCCESS / PARTIAL / FAILED)"]
```

## 2. Configuration & Frankfurter API v2 Client (`app/config.py`, `app/etl/frankfurter_client.py`)

- **`.env` Configuration (`.env.example`)**: `app/config.py` loads optional `KEY=VALUE` settings from `.env` (`WALLETWISE_DB_PATH`, `FRANKFURTER_API_URL`, `FRANKFURTER_TIMEOUT_SECONDS`, `ETL_INPUT_CSV`) using Python's standard library, falling back cleanly to repository defaults when `.env` is absent. Frankfurter API v2 requires no API key.
- **Endpoint**: `https://api.frankfurter.dev/v2/rate/{base}/{quote}?date={YYYY-MM-DD}`
- **Headers**: `Accept: application/json`, `User-Agent: WalletWise/1.0`
- **Timeout & Retries**: `REQUEST_TIMEOUT = 15` seconds (configurable via `FRANKFURTER_TIMEOUT_SECONDS`), `MAX_ATTEMPTS = 3`, exponential backoff `sleep(2 ** (attempt - 1))` on `Timeout`, `ConnectionError`, and HTTP `RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}`.
- **Non-Retryable Failure**: HTTP 4xx (except 429), malformed JSON (`ValueError`), missing keys (`{"date", "base", "quote", "rate"}`), currency mismatch, invalid date, or non-finite/non-positive rates immediately raise `FrankfurterAPIError`.
- **Precision Parsing**: `response.json(parse_float=Decimal)` avoids converting JSON float literals to IEEE-754 `float` before creating `Decimal`.

## 3. Financial Rounding (`app/services/exchange_rate_service.py`)

Given `amount_minor` (positive integer cents/pence, 2 decimal places assumed):
1. `source_amount = Decimal(amount_minor) / Decimal("100")`
2. `inr_amount = source_amount * exchange_rate`
3. `inr_amount = inr_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`
4. `amount_inr_paise = int(inr_amount * 100)`

Example verified conversions on `2026-12-01` (Account `2`, Merchant `1` Amazon):
- `WW-FX-2026-0001`: `1000` (`USD 10.00`) $\times$ `92.25` = `₹922.50` (`92250` paise)
- `WW-FX-2026-0002`: `500` (`EUR 5.00`) $\times$ `100.61` = `₹503.05` (`50305` paise)
- `WW-FX-2026-0003`: `500` (`GBP 5.00`) $\times$ `120.56` = `₹602.80` (`60280` paise)

## 4. Idempotency & Audit Trail

- **Rate Cache (`exchange_rates`)**: Keyed by `UNIQUE(base_currency, quote_currency, requested_date)`. Repeated lookups return `source = "DATABASE"` without hitting Frankfurter.
- **Duplicate Transaction Prevention**: `import_transaction` checks `transactions.external_reference` before calling the FX API *and* re-checks inside `BEGIN IMMEDIATE` before inserting/debiting, guaranteeing repeat ETL runs never double-charge an account.
- **Run-Level & Row-Level Tracking**:
  - `etl_runs` logs `source_file`, timestamps, `status` (`SUCCESS` when `failed == 0`, `PARTIAL` when `failed > 0` and `imported + skipped > 0`, `FAILED` otherwise), row counts, and up to 5 error summaries.
  - `etl_run_items` records every CSV row (`row_number` starting at 2 for data rows) with `IMPORTED`, `SKIPPED`, or `FAILED` and a diagnostic message.
  - `logs/etl.log` writes timestamped entries via [`app/etl/logging_config.py`](../app/etl/logging_config.py) with `propagate = False` and handler deduplication.
