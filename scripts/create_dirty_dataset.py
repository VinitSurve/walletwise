
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_FILE = PROJECT_ROOT / "data" / "transactions_raw.csv"
DIRTY_FILE = PROJECT_ROOT / "data" / "transactions_dirty.csv"

RANDOM_SEED = 2026


def create_dirty_dataset():
    """Create a test dataset with deliberate data-quality problems."""

    if not RAW_FILE.exists():
        raise FileNotFoundError(
            "Raw CSV not found. Run the export script first."
        )

    dataframe = pd.read_csv(RAW_FILE)

    original_count = len(dataframe)

    # Select different rows for each type of data-quality problem.
    sample = dataframe.sample(
        n=20,
        random_state=RANDOM_SEED,
    )

    selected_indices = sample.index.tolist()

    # 1. Introduce duplicate transaction IDs.
    dataframe.loc[
        selected_indices[0:5],
        "transaction_id",
    ] = dataframe.loc[
        selected_indices[5:10],
        "transaction_id",
    ].to_numpy()

    # 2. Introduce negative transaction amounts.
    dataframe.loc[
        selected_indices[10:13],
        "amount_minor",
    ] = -5000

    # 3. Introduce inconsistent currency codes.
    dataframe.loc[
        selected_indices[13],
        "currency",
    ] = "inr"

    dataframe.loc[
        selected_indices[14],
        "currency",
    ] = " INR "

    dataframe.loc[
        selected_indices[15],
        "currency",
    ] = "Rs"

    dataframe.loc[
        selected_indices[16],
        "currency",
    ] = "usd"

    # 4. Introduce missing values.
    dataframe.loc[
        selected_indices[17],
        "transaction_date",
    ] = None

    dataframe.loc[
        selected_indices[18],
        "status",
    ] = None

    # 5. Introduce an invalid transaction date.
    dataframe.loc[
        selected_indices[19],
        "transaction_date",
    ] = "32-15-2026"

    DIRTY_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    dataframe.to_csv(
        DIRTY_FILE,
        index=False,
    )

    print("\nDIRTY DATASET CREATED")
    print("-" * 40)
    print(f"Original records: {original_count}")
    print(f"Dirty dataset records: {len(dataframe)}")
    print(f"Output file: {DIRTY_FILE}")

    print("\nDATA QUALITY CHECK")
    print("-" * 40)

    duplicate_count = dataframe.duplicated(
        subset=["transaction_id"]
    ).sum()

    negative_count = (
        dataframe["amount_minor"] < 0
    ).sum()

    missing_count = dataframe.isnull().sum()

    print(f"Duplicate transaction IDs: {duplicate_count}")
    print(f"Negative amounts: {negative_count}")

    print("\nMissing values by column:")
    print(missing_count[missing_count > 0])

    print("\nCurrency values:")
    print(dataframe["currency"].value_counts(dropna=False))

    print("\nInvalid dates will be handled in the cleaning stage.")


if __name__ == "__main__":
    create_dirty_dataset()
