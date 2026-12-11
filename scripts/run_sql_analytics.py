
from pathlib import Path

import pandas as pd

from app.database.connection import get_connection


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SQL_FILE = (
    PROJECT_ROOT
    / "app"
    / "analytics"
    / "merchant_analysis.sql"
)

PANDAS_FILE = (
    PROJECT_ROOT
    / "data"
    / "merchant_analysis.csv"
)


def run_sql_analytics():
    """Execute SQL merchant analytics and compare with Pandas."""

    if not SQL_FILE.exists():
        raise FileNotFoundError(
            f"SQL file not found: {SQL_FILE}"
        )

    if not PANDAS_FILE.exists():
        raise FileNotFoundError(
            "Pandas analysis not found. "
            "Run scripts.analyze_transactions first."
        )

    connection = get_connection()

    try:
        sql_content = SQL_FILE.read_text(encoding="utf-8")
        connection.executescript(sql_content)

        sql_results = pd.read_sql_query(
            """
            SELECT
                merchant_rank,
                merchant_id,
                merchant_name,
                category,
                transaction_count,
                total_value_paise,
                share_percentage,
                all_merchant_total_paise
            FROM v_merchant_transaction_analysis
            ORDER BY merchant_rank
            LIMIT 20
            """,
            connection,
        )

    finally:
        connection.close()

    pandas_results = pd.read_csv(PANDAS_FILE)

    if sql_results.empty:
        raise ValueError("SQL analytics returned no merchants.")

    total_value_paise = (
        sql_results["all_merchant_total_paise"].iloc[0]
    )

    print("\nSQL MERCHANT ANALYSIS")
    print("=" * 65)

    print(f"Merchants returned: {len(sql_results)}")
    print(
        f"Total successful payment value: "
        f"₹{total_value_paise / 100:,.2f}"
    )

    print("\nTOP 20 MERCHANTS")
    print("=" * 65)

    display_results = sql_results[
        [
            "merchant_rank",
            "merchant_name",
            "transaction_count",
            "total_value_paise",
            "share_percentage",
        ]
    ].copy()

    display_results["total_value_rupees"] = (
        display_results.pop("total_value_paise") / 100
    )

    print(
        display_results.to_string(
            index=False,
            formatters={
                "total_value_rupees": (
                    lambda value: f"₹{value:,.2f}"
                ),
                "share_percentage": (
                    lambda value: f"{value:.2f}%"
                ),
            },
        )
    )

    sql_top20_share = float(sql_results["share_percentage"].sum())
    pandas_top20_share = float(
        pandas_results["share_percentage"].sum()
    )

    print(
        "\nTop-20 share of total payment value: "
        f"{sql_top20_share:.2f}%"
    )

    comparison = sql_results.merge(
        pandas_results[
            [
                "merchant_id",
                "transaction_count",
                "total_value_paise",
                "share_percentage",
            ]
        ],
        on="merchant_id",
        how="outer",
        suffixes=("_sql", "_pandas"),
        indicator=True,
    )

    same_merchants = (
        len(comparison) == 20
        and (comparison["_merge"] == "both").all()
    )

    same_counts = (
        same_merchants
        and (
            comparison["transaction_count_sql"]
            == comparison["transaction_count_pandas"]
        ).all()
    )

    same_values = (
        same_merchants
        and (
            comparison["total_value_paise_sql"]
            == comparison["total_value_paise_pandas"]
        ).all()
    )

    same_shares = (
        same_merchants
        and (
            (
                comparison["share_percentage_sql"]
                - comparison["share_percentage_pandas"]
            ).abs() < 1e-9
        ).all()
    )

    same_top20_share = (
        same_merchants
        and abs(sql_top20_share - pandas_top20_share) < 1e-9
    )

    print("\nPANDAS VS SQL VALIDATION")
    print("=" * 65)

    print(f"Same top 20 merchants: {same_merchants}")
    print(f"Same transaction counts: {same_counts}")
    print(f"Same transaction values: {same_values}")
    print(f"Same percentage shares: {same_shares}")
    print(f"SQL top-20 aggregate share: {sql_top20_share:.2f}%")
    print(f"Pandas top-20 aggregate share: {pandas_top20_share:.2f}%")
    print(f"Same top-20 aggregate share: {same_top20_share}")

    if all([
        same_merchants,
        same_counts,
        same_values,
        same_shares,
        same_top20_share,
    ]):
        print("\nSUCCESS: Pandas and SQL results match.")
    else:
        print("\nWARNING: Pandas and SQL results differ.")


if __name__ == "__main__":
    run_sql_analytics()
