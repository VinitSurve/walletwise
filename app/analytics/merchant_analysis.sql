
DROP VIEW IF EXISTS v_merchant_transaction_analysis;

CREATE VIEW v_merchant_transaction_analysis AS

WITH merchant_totals AS (
    SELECT
        m.merchant_id,
        m.merchant_name,
        m.category,

        COUNT(t.transaction_id) AS transaction_count,

        SUM(t.amount_inr_paise) AS total_value_paise,

        AVG(t.amount_inr_paise) AS average_value_paise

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
),

ranked_merchants AS (
    SELECT
        merchant_id,
        merchant_name,
        category,
        transaction_count,
        total_value_paise,
        average_value_paise,

        RANK() OVER (
            ORDER BY total_value_paise DESC
        ) AS value_rank,

        ROW_NUMBER() OVER (
            ORDER BY total_value_paise DESC, merchant_id ASC
        ) AS merchant_rank,

        SUM(total_value_paise) OVER () AS all_merchant_total_paise

    FROM merchant_totals
)

SELECT
    merchant_id,
    merchant_name,
    category,
    transaction_count,
    total_value_paise,
    average_value_paise,
    value_rank,
    merchant_rank,
    all_merchant_total_paise,

    ROUND(
        total_value_paise * 100.0
        / all_merchant_total_paise,
        2
    ) AS share_percentage

FROM ranked_merchants;
