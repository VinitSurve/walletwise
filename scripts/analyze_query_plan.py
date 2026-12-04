
from app.database.connection import get_connection


INDEX_NAME = "idx_transactions_merchant_analytics"

ANALYTICS_QUERY = """
SELECT
    m.merchant_id,
    m.merchant_name,
    m.category,
    COUNT(t.transaction_id) AS transaction_count,
    SUM(t.amount_inr_paise) AS total_value_paise

FROM transactions AS t

INNER JOIN merchants AS m
    ON t.merchant_id = m.merchant_id

WHERE
    t.external_reference LIKE 'WW-SYN-%'
    AND t.transaction_type = 'PAYMENT'
    AND t.status = 'SUCCESS'
    AND t.currency = 'INR'
    AND t.amount_inr_paise IS NOT NULL

GROUP BY
    m.merchant_id,
    m.merchant_name,
    m.category
"""


def display_query_plan(connection, heading):
    """Display SQLite's execution plan for the analytics query."""

    print(f"\n{heading}")
    print("=" * 65)

    plan = connection.execute(
        f"EXPLAIN QUERY PLAN {ANALYTICS_QUERY}"
    ).fetchall()

    for row in plan:
        print(f"Step {row[0]}: {row[3]}")


def analyze_query_plan():
    """Compare the query plan before and after indexing."""

    connection = get_connection()

    try:
        # Step 1: Inspect the original query plan.
        display_query_plan(
            connection,
            "QUERY PLAN BEFORE INDEXING",
        )

        # Step 2: Create a composite index.
        connection.execute(
            f"""
            CREATE INDEX IF NOT EXISTS {INDEX_NAME}
            ON transactions (
                transaction_type,
                status,
                currency,
                merchant_id,
                amount_inr_paise,
                external_reference
            )
            """
        )

        connection.commit()

        print("\nIndex created or already exists.")

        # Step 3: Update SQLite's index statistics.
        connection.execute("ANALYZE transactions")

        # Step 4: Inspect the query plan again.
        display_query_plan(
            connection,
            "QUERY PLAN AFTER INDEXING",
        )

        # Step 5: Check whether the new index appears in the plan.
        plan = connection.execute(
            f"EXPLAIN QUERY PLAN {ANALYTICS_QUERY}"
        ).fetchall()

        index_used = any(
            INDEX_NAME in row[3]
            for row in plan
        )

        print("\nINDEX VALIDATION")
        print("=" * 65)
        print(f"Index name: {INDEX_NAME}")
        print(f"Index used by query planner: {index_used}")

        if index_used:
            print("SQLite selected the new index.")
        else:
            print(
                "SQLite did not select the new index. "
                "It may prefer another plan for this dataset."
            )

    finally:
        connection.close()


if __name__ == "__main__":
    analyze_query_plan()
