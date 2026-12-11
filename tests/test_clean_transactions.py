import pandas as pd

import scripts.clean_transactions as cleaner


def test_clean_transactions_handles_all_dirty_cases(
    tmp_path,
    monkeypatch,
):
    dirty_path = tmp_path / "dirty.csv"
    clean_path = tmp_path / "clean.csv"
    report_path = tmp_path / "report.csv"

    rows = [
        # Valid INR with whitespace alias
        {
            "transaction_id": 1,
            "external_reference": "WW-1",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 5000,
            "currency": " Rs ",
            "exchange_rate": None,
            "amount_inr_paise": 5000,
            "status": " success ",
            "transaction_date": "2026-12-01T10:00:00",
        },
        # Duplicate transaction_id -> removed
        {
            "transaction_id": 1,
            "external_reference": "WW-1-DUP",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 5000,
            "currency": "INR",
            "exchange_rate": None,
            "amount_inr_paise": 5000,
            "status": "SUCCESS",
            "transaction_date": "2026-12-01T10:00:00",
        },
        # Negative amount -> removed
        {
            "transaction_id": 2,
            "external_reference": "WW-2",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": -100,
            "currency": "INR",
            "exchange_rate": None,
            "amount_inr_paise": -100,
            "status": "SUCCESS",
            "transaction_date": "2026-12-01T10:00:00",
        },
        # Unsupported currency -> removed
        {
            "transaction_id": 3,
            "external_reference": "WW-3",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 1000,
            "currency": "JPY",
            "exchange_rate": None,
            "amount_inr_paise": None,
            "status": "SUCCESS",
            "transaction_date": "2026-12-01T10:00:00",
        },
        # Missing status -> removed
        {
            "transaction_id": 4,
            "external_reference": "WW-4",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 1000,
            "currency": "INR",
            "exchange_rate": None,
            "amount_inr_paise": 1000,
            "status": None,
            "transaction_date": "2026-12-01T10:00:00",
        },
        # Missing date -> removed
        {
            "transaction_id": 5,
            "external_reference": "WW-5",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 1000,
            "currency": "INR",
            "exchange_rate": None,
            "amount_inr_paise": 1000,
            "status": "SUCCESS",
            "transaction_date": None,
        },
        # Invalid date -> removed
        {
            "transaction_id": 6,
            "external_reference": "WW-6",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 1000,
            "currency": "INR",
            "exchange_rate": None,
            "amount_inr_paise": 1000,
            "status": "SUCCESS",
            "transaction_date": "32-15-2026",
        },
        # Converted EUR payment -> preserved with CONVERTED status
        {
            "transaction_id": 7,
            "external_reference": "WW-7",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 500,
            "currency": "eur",
            "exchange_rate": 100.61,
            "amount_inr_paise": 50305,
            "status": "SUCCESS",
            "transaction_date": "2026-12-01",
        },
        # Unconverted GBP payment with stale INR value -> cleared
        {
            "transaction_id": 8,
            "external_reference": "WW-8",
            "transaction_type": "PAYMENT",
            "source_account_id": 10,
            "destination_account_id": None,
            "merchant_id": 1,
            "merchant_name": "Amazon",
            "amount_minor": 500,
            "currency": "gbp",
            "exchange_rate": None,
            "amount_inr_paise": 500,
            "status": "SUCCESS",
            "transaction_date": "2026-12-01",
        },
    ]

    pd.DataFrame(rows).to_csv(dirty_path, index=False)

    monkeypatch.setattr(cleaner, "DIRTY_FILE", dirty_path)
    monkeypatch.setattr(cleaner, "CLEAN_FILE", clean_path)
    monkeypatch.setattr(cleaner, "REPORT_FILE", report_path)

    cleaner.clean_transactions()

    clean_df = pd.read_csv(clean_path)
    report_df = pd.read_csv(report_path)

    assert list(clean_df["transaction_id"]) == [1, 7, 8]
    assert list(clean_df["currency"]) == ["INR", "EUR", "GBP"]
    assert list(clean_df["conversion_status"]) == [
        "NOT_REQUIRED",
        "CONVERTED",
        "PENDING_RATE",
    ]
    assert clean_df.loc[1, "amount_inr_paise"] == 50305
    assert pd.isna(clean_df.loc[2, "amount_inr_paise"])
    assert list(clean_df["is_successful"]) == [True, True, True]

    report_counts = dict(
        zip(report_df["cleaning_step"], report_df["records_removed"])
    )
    assert report_counts["Duplicate transaction IDs"] == 1
    assert report_counts["Invalid or non-positive amounts"] == 1
    assert report_counts["Invalid currency codes"] == 1
    assert report_counts["Missing or invalid transaction status"] == 1
    assert report_counts["Missing transaction dates"] == 1
    assert report_counts["Invalid transaction dates"] == 1
