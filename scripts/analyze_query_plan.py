
from app.database.connection import get_connection


INDEX_NAME = "idx_transactions_merchant_analytics"

CREATE_INDEX_SQL = f"""
CREATE INDEX {INDEX_NAME}
ON transactions (
    transaction_type,
    status,
    merchant_id,
    amount_inr_paise
)
"""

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
WHERE t.transaction_type = 'PAYMENT'
    AND t.status = 'SUCCESS'
    AND t.amount_inr_paise IS NOT NULL
GROUP BY
    m.merchant_id,
    m.merchant_name,
    m.category
ORDER BY total_value_paise DESC
LIMIT 20
"""


def print_query_plan(connection, heading):
    """Display SQLite's execution plan for the analytics query."""
    print(f"\n{heading}")
    print("=" * 70)

    plan = connection.execute(
        "EXPLAIN QUERY PLAN " + ANALYTICS_QUERY
    ).fetchall()

    for row in plan:
        print(f"Step {row[0]}: {row[3]}")

    return plan


def main():
    connection = get_connection()

    try:
        connection.execute(
            f"DROP INDEX IF EXISTS {INDEX_NAME}"
        )
        connection.commit()

        before_plan = print_query_plan(
            connection,
            "QUERY PLAN BEFORE INDEXING",
        )

        before_index_used = any(
            INDEX_NAME in row[3]
            for row in before_plan
        )

        connection.execute(CREATE_INDEX_SQL)
        connection.commit()

        after_plan = print_query_plan(
            connection,
            "QUERY PLAN AFTER INDEXING",
        )

        after_index_used = any(
            INDEX_NAME in row[3]
            for row in after_plan
        )

        print("\nINDEX VALIDATION")
        print("=" * 70)
        print(f"Index name: {INDEX_NAME}")
        print(
            f"Index used before creation: {before_index_used}"
        )
        print(
            f"Index used after creation: {after_index_used}"
        )

        if not before_index_used and after_index_used:
            print(
                "SUCCESS: SQLite selected the newly created "
                "analytics index."
            )
        elif before_index_used:
            print(
                "WARNING: The analytics index was already "
                "present in the baseline execution plan."
            )
        else:
            print(
                "SQLite did not select the analytics index. "
                "The optimizer may prefer another access path."
            )

        print("\nIMPORTANT")
        print("=" * 70)
        print(
            "Index selection does not automatically prove "
            "that query execution became faster."
        )

    finally:
        connection.close()


if __name__ == "__main__":
    main()
