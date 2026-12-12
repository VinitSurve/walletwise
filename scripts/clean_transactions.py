
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DIRTY_FILE = PROJECT_ROOT / "data" / "transactions_dirty.csv"
CLEAN_FILE = PROJECT_ROOT / "data" / "transactions_clean.csv"
REPORT_FILE = PROJECT_ROOT / "data" / "cleaning_report.csv"

VALID_CURRENCIES = {"INR", "USD", "EUR", "GBP"}
VALID_STATUSES = {
    "SUCCESS",
    "FAILED",
    "PENDING",
    "REVERSED",
    "CANCELLED",
}


def clean_transactions():
    """Clean transaction data and generate a cleaning report."""

    if not DIRTY_FILE.exists():
        raise FileNotFoundError(
            "Dirty dataset not found. Run the dirty dataset "
            "generation script first."
        )

    dataframe = pd.read_csv(DIRTY_FILE)

    original_count = len(dataframe)
    cleaning_report = []

    def record_cleaning_step(step, removed, reason):
        cleaning_report.append({
            "cleaning_step": step,
            "records_removed": removed,
            "reason": reason,
        })

    print("\nSTARTING DATA CLEANING")
    print("=" * 50)
    print(f"Records before cleaning: {original_count}")

    # 1. Remove duplicate transaction IDs.
    duplicate_mask = dataframe.duplicated(
        subset=["transaction_id"],
        keep="first",
    )

    duplicate_count = int(duplicate_mask.sum())

    dataframe = dataframe.loc[~duplicate_mask].copy()

    record_cleaning_step(
        "Duplicate transaction IDs",
        duplicate_count,
        "Kept the first occurrence of each transaction ID.",
    )

    # 2. Convert amount values into numeric format.
    dataframe["amount_minor"] = pd.to_numeric(
        dataframe["amount_minor"],
        errors="coerce",
    )

    invalid_amount_mask = (
        dataframe["amount_minor"].isna()
        | (dataframe["amount_minor"] <= 0)
        | (
            dataframe["amount_minor"].notna()
            & (dataframe["amount_minor"] % 1 != 0)
        )
    )

    invalid_amount_count = int(invalid_amount_mask.sum())

    dataframe = dataframe.loc[
        ~invalid_amount_mask
    ].copy()

    record_cleaning_step(
        "Invalid or non-positive amounts",
        invalid_amount_count,
        "Removed missing, invalid, zero and negative amounts.",
    )

    # 3. Standardize currency codes.
    dataframe["currency_original"] = dataframe["currency"]

    dataframe["currency"] = (
        dataframe["currency"]
        .astype("string")
        .str.strip()
        .str.upper()
        .replace({
            "RS": "INR",
            "RUPEE": "INR",
            "RUPEES": "INR",
        })
    )

    invalid_currency_mask = (
        dataframe["currency"].isna()
        | ~dataframe["currency"].isin(VALID_CURRENCIES)
    )

    invalid_currency_count = int(invalid_currency_mask.sum())

    dataframe = dataframe.loc[
        ~invalid_currency_mask
    ].copy()

    record_cleaning_step(
        "Invalid currency codes",
        invalid_currency_count,
        "Standardized known aliases and removed unsupported currencies.",
    )

    # 4. Standardize transaction statuses.
    dataframe["status"] = (
        dataframe["status"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    invalid_status_mask = (
        dataframe["status"].isna()
        | ~dataframe["status"].isin(VALID_STATUSES)
    )

    invalid_status_count = int(invalid_status_mask.sum())

    dataframe = dataframe.loc[
        ~invalid_status_mask
    ].copy()

    record_cleaning_step(
        "Missing or invalid transaction status",
        invalid_status_count,
        "Removed records without a valid transaction status.",
    )

    # 5. Convert transaction dates into datetime values.
    original_dates = dataframe["transaction_date"].copy()

    dataframe["transaction_date"] = pd.to_datetime(
        dataframe["transaction_date"],
        format="mixed",
        errors="coerce",
    )

    missing_date_mask = original_dates.isna()

    invalid_date_mask = (
        dataframe["transaction_date"].isna()
        & ~missing_date_mask
    )

    missing_date_count = int(missing_date_mask.sum())
    invalid_date_count = int(invalid_date_mask.sum())

    dataframe = dataframe.loc[
        dataframe["transaction_date"].notna()
    ].copy()

    record_cleaning_step(
        "Missing transaction dates",
        missing_date_count,
        "Removed transactions without a date.",
    )

    record_cleaning_step(
        "Invalid transaction dates",
        invalid_date_count,
        "Removed dates that could not be converted to datetime.",
    )

    # 6. Validate other essential fields before casting types.
    for id_column in ("transaction_id", "source_account_id"):
        dataframe[id_column] = pd.to_numeric(
            dataframe[id_column],
            errors="coerce",
        )
        non_integer_mask = (
            dataframe[id_column].notna()
            & (dataframe[id_column] % 1 != 0)
        )
        dataframe.loc[non_integer_mask, id_column] = pd.NA

    for text_column in ("external_reference", "transaction_type"):
        dataframe[text_column] = (
            dataframe[text_column]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    dataframe["transaction_type"] = (
        dataframe["transaction_type"].str.upper()
    )

    required_columns = [
        "transaction_id",
        "external_reference",
        "transaction_type",
        "source_account_id",
        "amount_minor",
        "currency",
    ]

    missing_required_mask = dataframe[
        required_columns
    ].isna().any(axis=1)

    missing_required_count = int(
        missing_required_mask.sum()
    )

    dataframe = dataframe.loc[
        ~missing_required_mask
    ].copy()

    record_cleaning_step(
        "Missing essential fields",
        missing_required_count,
        "Removed records missing required transaction information.",
    )

    # 7. Correct data types.
    integer_columns = [
        "transaction_id",
        "source_account_id",
        "destination_account_id",
        "merchant_id",
        "amount_minor",
    ]

    for column in integer_columns:
        dataframe[column] = pd.to_numeric(
            dataframe[column],
            errors="coerce",
        ).astype("Int64")

    # 8. Correct INR values and protect unconverted foreign values.
    dataframe["amount_inr_paise"] = pd.to_numeric(
        dataframe["amount_inr_paise"],
        errors="coerce",
    ).astype("Float64")

    dataframe["exchange_rate"] = pd.to_numeric(
        dataframe["exchange_rate"],
        errors="coerce",
    ).astype("Float64")

    inr_mask = dataframe["currency"] == "INR"
    foreign_mask = dataframe["currency"] != "INR"

    dataframe.loc[
        inr_mask,
        "amount_inr_paise",
    ] = dataframe.loc[
        inr_mask,
        "amount_minor",
    ].astype("Float64")

    dataframe.loc[
        inr_mask,
        "exchange_rate",
    ] = pd.NA

    converted_foreign_mask = (
        foreign_mask
        & dataframe["exchange_rate"].notna()
        & (dataframe["exchange_rate"] > 0)
        & dataframe["amount_inr_paise"].notna()
        & (dataframe["amount_inr_paise"] > 0)
    )

    unconverted_foreign_mask = (
        foreign_mask & ~converted_foreign_mask
    )

    # Do not pretend an unconverted foreign amount is already INR.
    dataframe.loc[
        unconverted_foreign_mask,
        "amount_inr_paise",
    ] = pd.NA

    dataframe.loc[
        unconverted_foreign_mask,
        "exchange_rate",
    ] = pd.NA

    dataframe["conversion_status"] = "NOT_REQUIRED"

    dataframe.loc[
        converted_foreign_mask,
        "conversion_status",
    ] = "CONVERTED"

    dataframe.loc[
        unconverted_foreign_mask,
        "conversion_status",
    ] = "PENDING_RATE"

    # 9. Feature engineering.
    dataframe["transaction_year"] = (
        dataframe["transaction_date"].dt.year
    )

    dataframe["transaction_month"] = (
        dataframe["transaction_date"].dt.month
    )

    dataframe["transaction_day"] = (
        dataframe["transaction_date"].dt.day
    )

    dataframe["transaction_hour"] = (
        dataframe["transaction_date"].dt.hour
    )

    dataframe["transaction_date_only"] = (
        dataframe["transaction_date"].dt.date
    )

    dataframe["is_successful"] = (
        dataframe["status"] == "SUCCESS"
    )

    # 10. Save the cleaned dataset.
    dataframe = dataframe.sort_values(
        by="transaction_id"
    ).reset_index(drop=True)

    CLEAN_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    dataframe.to_csv(
        CLEAN_FILE,
        index=False,
    )

    # 11. Save the cleaning report.
    report_dataframe = pd.DataFrame(cleaning_report)

    report_dataframe.to_csv(
        REPORT_FILE,
        index=False,
    )

    print("\nCLEANING RESULTS")
    print("=" * 50)

    for item in cleaning_report:
        print(
            f"{item['cleaning_step']}: "
            f"{item['records_removed']} removed"
        )

    print("-" * 50)
    print(f"Original records: {original_count}")
    print(f"Clean records: {len(dataframe)}")
    print(f"Total records removed: {original_count - len(dataframe)}")

    print(f"\nClean dataset: {CLEAN_FILE}")
    print(f"Cleaning report: {REPORT_FILE}")

    print("\nCLEAN DATASET PREVIEW")
    print(dataframe.head(5).to_string(index=False))

    print("\nCLEAN DATASET INFORMATION")
    dataframe.info()

    print("\nTRANSACTION STATUS SUMMARY")
    print(
        dataframe.groupby("status")
        .size()
        .to_string()
    )

    print("\nTRANSACTION TYPE SUMMARY")
    print(
        dataframe.groupby("transaction_type")
        .size()
        .to_string()
    )

    print("\nFX CONVERSION STATUS SUMMARY")
    print(
        dataframe.groupby("conversion_status")
        .size()
        .to_string()
    )

    print("\nMONTHLY SUCCESSFUL VS FAILED SUMMARY")
    print(
        dataframe.groupby(
            ["transaction_year", "transaction_month", "is_successful"]
        )
        .size()
        .to_string()
    )


if __name__ == "__main__":
    clean_transactions()
