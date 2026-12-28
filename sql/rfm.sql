CREATE OR REPLACE TEMP TABLE customer_rfm AS
WITH reference AS (
    SELECT CAST(MAX(CAST("InvoiceDate" AS TIMESTAMP)) AS DATE) + INTERVAL 1 DAY AS reference_date
    FROM clean_deduplicated
),
customer_metrics AS (
    SELECT
        CAST("Customer ID" AS VARCHAR) AS customer_id,
        MAX(CAST("InvoiceDate" AS TIMESTAMP)) AS last_purchase_date,
        COUNT(DISTINCT CAST("Invoice" AS VARCHAR)) AS frequency,
        SUM(
            CAST("Quantity" AS DECIMAL(18, 4))
            * CAST("Price" AS DECIMAL(18, 4))
        ) AS monetary
    FROM clean_deduplicated
    GROUP BY CAST("Customer ID" AS VARCHAR)
)
SELECT
    customer_metrics.customer_id,
    DATE_DIFF(
        'day',
        CAST(customer_metrics.last_purchase_date AS DATE),
        CAST(reference.reference_date AS DATE)
    ) AS recency_days,
    customer_metrics.frequency,
    customer_metrics.monetary,
    CAST(reference.reference_date AS DATE) AS reference_date
FROM customer_metrics
CROSS JOIN reference
ORDER BY customer_metrics.customer_id;

CREATE OR REPLACE TEMP TABLE customer_rfm_scored AS
WITH cutoffs AS (
SELECT
    QUANTILE_CONT(recency_days, 0.2) AS recency_q20,
    QUANTILE_CONT(recency_days, 0.4) AS recency_q40,
    QUANTILE_CONT(recency_days, 0.6) AS recency_q60,
    QUANTILE_CONT(recency_days, 0.8) AS recency_q80,
    QUANTILE_CONT(frequency, 0.2) AS frequency_q20,
    QUANTILE_CONT(frequency, 0.4) AS frequency_q40,
    QUANTILE_CONT(frequency, 0.6) AS frequency_q60,
    QUANTILE_CONT(frequency, 0.8) AS frequency_q80,
    QUANTILE_CONT(monetary, 0.2) AS monetary_q20,
    QUANTILE_CONT(monetary, 0.4) AS monetary_q40,
    QUANTILE_CONT(monetary, 0.6) AS monetary_q60,
    QUANTILE_CONT(monetary, 0.8) AS monetary_q80
FROM customer_rfm
),
scored AS (
SELECT
    customer_rfm.*,
    CASE
        WHEN recency_days <= recency_q20 THEN 5
        WHEN recency_days <= recency_q40 THEN 4
        WHEN recency_days <= recency_q60 THEN 3
        WHEN recency_days <= recency_q80 THEN 2
        ELSE 1
    END AS r_score,
    CASE
        WHEN frequency <= frequency_q20 THEN 1
        WHEN frequency <= frequency_q40 THEN 2
        WHEN frequency <= frequency_q60 THEN 3
        WHEN frequency <= frequency_q80 THEN 4
        ELSE 5
    END AS f_score,
    CASE
        WHEN monetary <= monetary_q20 THEN 1
        WHEN monetary <= monetary_q40 THEN 2
        WHEN monetary <= monetary_q60 THEN 3
        WHEN monetary <= monetary_q80 THEN 4
        ELSE 5
    END AS m_score
FROM customer_rfm
CROSS JOIN cutoffs
)
SELECT
*,
CAST((f_score + m_score) / 2.0 AS DECIMAL(2, 1)) AS fm_score
FROM scored;

CREATE OR REPLACE TEMP TABLE customer_rfm_segments AS
SELECT
*,
CASE
    WHEN r_score >= 3 AND fm_score >= 4 THEN 'High-value'
    WHEN r_score >= 3 AND fm_score < 4 THEN 'Loyal'
    WHEN r_score <= 2 AND fm_score >= 3 THEN 'At-risk'
    WHEN r_score <= 2 AND fm_score < 3 THEN 'Inactive'
END AS segment
FROM customer_rfm_scored;

CREATE OR REPLACE TEMP TABLE segment_summary AS
SELECT
    segment,
    COUNT(*) AS customer_count,
    SUM(monetary) AS total_revenue,
    ROUND(AVG(recency_days), 2) AS avg_recency_days,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary), 2) AS avg_monetary,
    ROUND(
        100.0 * SUM(monetary) / SUM(SUM(monetary)) OVER (),
        2
    ) AS revenue_share_pct
FROM customer_rfm_segments
GROUP BY segment
ORDER BY CASE segment
    WHEN 'High-value' THEN 1
    WHEN 'Loyal' THEN 2
    WHEN 'At-risk' THEN 3
    WHEN 'Inactive' THEN 4
END;

SELECT *
FROM customer_rfm_segments;
