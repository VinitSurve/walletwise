
from pathlib import Path

import pandas as pd

from app.database.connection import get_connection
from app.etl.logging_config import configure_etl_logging
from app.services.exchange_rate_service import ExchangeRateService


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_FILE = PROJECT_ROOT / "data" / "foreign_transactions.csv"

REQUIRED_COLUMNS = {
    "external_reference",
    "source_account_id",
    "merchant_id",
    "amount_minor",
    "currency",
    "status",
    "transaction_date",
}


def load_and_transform_csv():
    """Load the CSV using Pandas and standardize its text fields."""

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input CSV not found: {INPUT_FILE}"
        )

    dataframe = pd.read_csv(
        INPUT_FILE,
        dtype=str,
        keep_default_na=False,
    )

    # Remove accidental spaces from column names.
    dataframe.columns = dataframe.columns.str.strip()

    missing_columns = REQUIRED_COLUMNS - set(dataframe.columns)

    if missing_columns:
        raise ValueError(
            "CSV is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    # Remove leading and trailing spaces from text fields.
    for column in dataframe.columns:
        dataframe[column] = dataframe[column].str.strip()

    # Standardize values before processing.
    dataframe["currency"] = dataframe["currency"].str.upper()
    dataframe["status"] = dataframe["status"].str.upper()

    return dataframe


def create_etl_run():
    connection = get_connection()

    try:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO etl_runs (
                    source_file,
                    status
                )
                VALUES (?, 'RUNNING')
                """,
                (INPUT_FILE.name,),
            )

            return cursor.lastrowid

    finally:
        connection.close()


def record_etl_item(
    run_id,
    row_number,
    external_reference,
    outcome,
    message,
):
    connection = get_connection()

    try:
        with connection:
            connection.execute(
                """
                INSERT INTO etl_run_items (
                    run_id,
                    row_number,
                    external_reference,
                    outcome,
                    message
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    row_number,
                    external_reference,
                    outcome,
                    message,
                ),
            )

    finally:
        connection.close()


def finish_etl_run(
    run_id,
    status,
    total_rows,
    imported,
    skipped,
    failed,
    error_summary=None,
):
    connection = get_connection()

    try:
        with connection:
            connection.execute(
                """
                UPDATE etl_runs
                SET
                    completed_at = CURRENT_TIMESTAMP,
                    status = ?,
                    total_rows = ?,
                    imported_rows = ?,
                    skipped_rows = ?,
                    failed_rows = ?,
                    error_summary = ?
                WHERE run_id = ?
                """,
                (
                    status,
                    total_rows,
                    imported,
                    skipped,
                    failed,
                    error_summary,
                    run_id,
                ),
            )

    finally:
        connection.close()


def transaction_exists(external_reference):
    connection = get_connection()

    try:
        row = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE external_reference = ?
            """,
            (external_reference,),
        ).fetchone()

        return row is not None

    finally:
        connection.close()


def import_transaction(row, exchange_service):
    external_reference = row["external_reference"].strip()
    account_id = int(row["source_account_id"])
    merchant_id = int(row["merchant_id"])
    amount_minor = int(row["amount_minor"])
    currency = row["currency"].strip().upper()
    status = row["status"].strip().upper()
    transaction_date = row["transaction_date"].strip()

    if not external_reference:
        raise ValueError("External reference cannot be empty.")

    if currency not in {"USD", "EUR", "GBP"}:
        raise ValueError(f"Unsupported foreign currency: {currency}")

    if amount_minor <= 0:
        raise ValueError("Transaction amount must be positive.")

    if status != "SUCCESS":
        raise ValueError(
            "This importer currently accepts SUCCESS payments only."
        )

    if transaction_exists(external_reference):
        return "SKIPPED"

    conversion = exchange_service.convert_to_inr(
        amount_minor=amount_minor,
        source_currency=currency,
        requested_date=transaction_date,
    )

    amount_inr_paise = conversion["amount_inr_paise"]
    exchange_rate = conversion["exchange_rate"]

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        existing = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE external_reference = ?
            """,
            (external_reference,),
        ).fetchone()

        if existing is not None:
            connection.rollback()
            return "SKIPPED"

        account = connection.execute(
            """
            SELECT balance_paise, status
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

        if account is None:
            raise ValueError(
                f"Account {account_id} does not exist."
            )

        current_balance, account_status = account

        if account_status != "ACTIVE":
            raise ValueError(
                f"Account {account_id} is not active "
                f"(status: {account_status})."
            )

        if current_balance < amount_inr_paise:
            raise ValueError(
                f"Insufficient balance in account {account_id}. "
                f"Available: {current_balance} paise, "
                f"required: {amount_inr_paise} paise."
            )

        merchant = connection.execute(
            """
            SELECT merchant_id
            FROM merchants
            WHERE merchant_id = ?
            """,
            (merchant_id,),
        ).fetchone()

        if merchant is None:
            raise ValueError(
                f"Merchant {merchant_id} does not exist."
            )

        connection.execute(
            """
            INSERT INTO transactions (
                external_reference,
                transaction_type,
                source_account_id,
                destination_account_id,
                merchant_id,
                amount_minor,
                currency,
                exchange_rate,
                amount_inr_paise,
                status,
                transaction_date
            )
            VALUES (?, 'PAYMENT', ?, NULL, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                external_reference,
                account_id,
                merchant_id,
                amount_minor,
                currency,
                float(exchange_rate),
                amount_inr_paise,
                status,
                transaction_date,
            ),
        )

        update_result = connection.execute(
            """
            UPDATE accounts
            SET balance_paise = balance_paise - ?
            WHERE account_id = ?
              AND status = 'ACTIVE'
              AND balance_paise >= ?
            """,
            (
                amount_inr_paise,
                account_id,
                amount_inr_paise,
            ),
        )

        if update_result.rowcount != 1:
            raise RuntimeError(
                "Wallet balance update failed."
            )

        connection.commit()
        return "IMPORTED"

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def main():
    logger = configure_etl_logging()

    print("\nWALLETWISE FOREIGN-CURRENCY ETL")
    print("=" * 50)

    run_id = create_etl_run()

    imported = 0
    skipped = 0
    failed = 0
    total_rows = 0
    errors = []

    exchange_service = ExchangeRateService()

    try:
        logger.info("ETL run %s started.", run_id)

        dataframe = load_and_transform_csv()
        total_rows = len(dataframe)

        logger.info(
            "Pandas loaded and transformed %s rows.",
            total_rows,
        )

        for index, row in dataframe.iterrows():
            # CSV row 1 contains headers, so data starts at row 2.
            row_number = index + 2
            row_data = row.to_dict()

            reference = row_data.get(
                "external_reference",
                "",
            )

            try:
                result = import_transaction(
                    row_data,
                    exchange_service,
                )

                if result == "IMPORTED":
                    imported += 1
                    message = "Transaction imported successfully"
                else:
                    skipped += 1
                    message = "Transaction already exists"

                record_etl_item(
                    run_id,
                    row_number,
                    reference,
                    result,
                    message,
                )

                logger.info(
                    "Run %s | Row %s | %s | %s",
                    run_id,
                    row_number,
                    reference,
                    result,
                )

                print(f"{result}: {reference}")

            except Exception as error:
                failed += 1
                message = str(error)

                errors.append(
                    f"{reference}: {message}"
                )

                record_etl_item(
                    run_id,
                    row_number,
                    reference,
                    "FAILED",
                    message,
                )

                logger.exception(
                    "Run %s | Row %s | %s failed.",
                    run_id,
                    row_number,
                    reference,
                )

                print(
                    f"FAILED: {reference} - {message}"
                )

        if failed == 0:
            final_status = "SUCCESS"
        elif imported + skipped > 0:
            final_status = "PARTIAL"
        else:
            final_status = "FAILED"

        finish_etl_run(
            run_id,
            final_status,
            total_rows,
            imported,
            skipped,
            failed,
            "; ".join(errors[:5]) if errors else None,
        )

        logger.info(
            "Run %s completed | Status: %s | "
            "Total: %s | Imported: %s | Skipped: %s | Failed: %s",
            run_id,
            final_status,
            total_rows,
            imported,
            skipped,
            failed,
        )

        print("\nETL SUMMARY")
        print("=" * 50)
        print(f"Run ID:   {run_id}")
        print(f"Status:   {final_status}")
        print(f"Total:    {total_rows}")
        print(f"Imported: {imported}")
        print(f"Skipped:  {skipped}")
        print(f"Failed:   {failed}")

        print("\nETL RUN COMPLETED")

    except Exception as error:
        error_message = str(error)

        finish_etl_run(
            run_id,
            "FAILED",
            total_rows,
            imported,
            skipped,
            failed,
            error_message,
        )

        logger.exception(
            "ETL run %s failed: %s",
            run_id,
            error_message,
        )

        print(f"\nETL RUN FAILED: {error_message}")

    finally:
        exchange_service.close()


if __name__ == "__main__":
    main()
