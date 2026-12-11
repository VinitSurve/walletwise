
from pathlib import Path

import pandas as pd

from app.database.connection import get_connection


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "transactions_raw.csv"


def export_transactions():
    """Export all transactions from SQLite to a CSV file."""

    connection = get_connection()

    try:
        query = """
            SELECT
                t.transaction_id,
                t.external_reference,
                t.transaction_type,
                t.source_account_id,
                t.destination_account_id,
                t.merchant_id,
                m.merchant_name,
                t.amount_minor,
                t.currency,
                t.exchange_rate,
                t.amount_inr_paise,
                t.status,
                t.transaction_date
            FROM transactions AS t
            LEFT JOIN merchants AS m
                ON t.merchant_id = m.merchant_id
            ORDER BY t.transaction_id
        """

        dataframe = pd.read_sql_query(
            query,
            connection,
        )

        if dataframe.empty:
            print("No transactions found.")
            return

        OUTPUT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        dataframe.to_csv(
            OUTPUT_PATH,
            index=False,
        )

        print("\nTRANSACTION EXPORT COMPLETED")
        print("-" * 40)
        print(f"Total records exported: {len(dataframe)}")
        print(f"Total columns: {len(dataframe.columns)}")
        print(f"Output file: {OUTPUT_PATH}")

        print("\nTRANSACTIONS BY CURRENCY")

        print(
            dataframe.groupby("currency")
            .size()
            .to_string()
        )

        print("\nDATASET PREVIEW")
        print(dataframe.head(5).to_string(index=False))

        print("\nDATASET INFORMATION")
        dataframe.info()

    finally:
        connection.close()


if __name__ == "__main__":
    export_transactions()
