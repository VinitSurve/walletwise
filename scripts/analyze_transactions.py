
from pathlib import Path

import pandas as pd

from app.database.connection import get_connection


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_FILE = PROJECT_ROOT / "data" / "transactions_raw.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "merchant_analysis.csv"


def analyze_transactions():
    """Analyze successful merchant payments using original data."""

    if not RAW_FILE.exists():
        raise FileNotFoundError(
            "Raw dataset not found. Run the export script first."
        )

    transactions = pd.read_csv(RAW_FILE)

    connection = get_connection()

    try:
        merchants = pd.read_sql_query(
            """
            SELECT
                merchant_id,
                merchant_name,
                category
            FROM merchants
            """,
            connection,
        )
    finally:
        connection.close()

    # Standardize important text columns.
    transactions["status"] = (
        transactions["status"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    transactions["transaction_type"] = (
        transactions["transaction_type"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    transactions["currency"] = (
        transactions["currency"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    # Convert monetary and ID columns to numeric values.
    transactions["amount_inr_paise"] = pd.to_numeric(
        transactions["amount_inr_paise"],
        errors="coerce",
    )

    transactions["merchant_id"] = pd.to_numeric(
        transactions["merchant_id"],
        errors="coerce",
    ).astype("Int64")

    merchants["merchant_id"] = pd.to_numeric(
        merchants["merchant_id"],
        errors="raise",
    ).astype("Int64")

    # Select successful INR merchant payments.
    payments = transactions[
        (transactions["transaction_type"] == "PAYMENT")
        & (transactions["status"] == "SUCCESS")
        & (transactions["currency"] == "INR")
        & (transactions["amount_inr_paise"].notna())
        & (transactions["merchant_id"].notna())
    ].copy()

    # Remove merchant_name from transactions to avoid
    # merchant_name_x and merchant_name_y after merging.
    payments = payments.drop(
        columns=["merchant_name"],
        errors="ignore",
    )

    # Join transaction records with the merchant master table.
    merged_data = payments.merge(
        merchants,
        on="merchant_id",
        how="inner",
        validate="many_to_one",
    )

    if merged_data.empty:
        raise ValueError(
            "No successful INR merchant payments were found."
        )

    # Group transactions by merchant.
    merchant_summary = (
        merged_data.groupby(
            ["merchant_id", "merchant_name", "category"],
            as_index=False,
        )
        .agg(
            transaction_count=("transaction_id", "count"),
            total_value_paise=("amount_inr_paise", "sum"),
            average_value_paise=("amount_inr_paise", "mean"),
        )
    )

    # Calculate total successful merchant-payment value.
    total_payment_value = merchant_summary[
        "total_value_paise"
    ].sum()

    # Calculate each merchant's percentage contribution.
    merchant_summary["share_percentage"] = (
        merchant_summary["total_value_paise"]
        / total_payment_value
        * 100
    )

    # Sort merchants by transaction value.
    merchant_summary = merchant_summary.sort_values(
        by=["total_value_paise", "merchant_id"],
        ascending=[False, True],
    ).reset_index(drop=True)

    # Assign unique ranks.
    merchant_summary["merchant_rank"] = (
        merchant_summary.index + 1
    )

    # Convert paise into rupees.
    merchant_summary["total_value_rupees"] = (
        merchant_summary["total_value_paise"] / 100
    )

    merchant_summary["average_value_rupees"] = (
        merchant_summary["average_value_paise"] / 100
    )

    # Select the top 20 merchants.
    top_merchants = merchant_summary.head(20).copy()

    # Save results.
    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    top_merchants.to_csv(
        OUTPUT_FILE,
        index=False,
    )

    # Display results.
    print("\nPANDAS MERCHANT ANALYSIS")
    print("=" * 65)

    print(f"Raw transaction records: {len(transactions)}")
    print(f"Successful INR payments: {len(merged_data)}")
    print(f"Unique merchants analyzed: {len(merchant_summary)}")

    print(
        f"Total successful payment value: "
        f"₹{total_payment_value / 100:,.2f}"
    )

    print("\nTOP 20 MERCHANTS")
    print("=" * 65)

    display_columns = [
        "merchant_rank",
        "merchant_name",
        "category",
        "transaction_count",
        "total_value_rupees",
        "share_percentage",
    ]

    print(
        top_merchants[display_columns].to_string(
            index=False,
            formatters={
                "total_value_rupees": lambda value: f"₹{value:,.2f}",
                "share_percentage": lambda value: f"{value:.2f}%",
            },
        )
    )

    print(
        "\nTop-20 share of total payment value: "
        f"{top_merchants['share_percentage'].sum():.2f}%"
    )

    print(f"\nAnalysis saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    analyze_transactions()
