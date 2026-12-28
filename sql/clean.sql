CREATE OR REPLACE TEMP TABLE clean_raw AS
SELECT *
FROM transactions_input;

CREATE OR REPLACE TEMP TABLE clean_with_customer AS
SELECT *
FROM clean_raw
WHERE NULLIF(TRIM(CAST("Customer ID" AS VARCHAR)), '') IS NOT NULL;

CREATE OR REPLACE TEMP TABLE clean_without_cancellations AS
SELECT *
FROM clean_with_customer
WHERE LEFT(UPPER(TRIM(CAST("Invoice" AS VARCHAR))), 1) <> 'C';

CREATE OR REPLACE TEMP TABLE clean_with_positive_quantity AS
SELECT *
FROM clean_without_cancellations
WHERE TRY_CAST("Quantity" AS DOUBLE) > 0;

CREATE OR REPLACE TEMP TABLE clean_with_positive_price AS
SELECT *
FROM clean_with_positive_quantity
WHERE TRY_CAST("Price" AS DOUBLE) > 0;

CREATE OR REPLACE TEMP TABLE clean_with_product_codes AS
SELECT *
FROM clean_with_positive_price
WHERE UPPER(TRIM(CAST("StockCode" AS VARCHAR))) NOT IN (
    'POST',
    'DOT',
    'M',
    'C2',
    'D',
    'S',
    'BANK CHARGES',
    'ADJUST',
    'ADJUST2',
    'AMAZONFEE',
    'CRUK',
    'B',
    'TEST001',
    'TEST002',
    'GIFT'
)
AND NOT regexp_matches(
    LOWER(TRIM(CAST("StockCode" AS VARCHAR))),
    '^gift_0001_'
);

CREATE OR REPLACE TEMP TABLE clean_deduplicated AS
SELECT DISTINCT *
FROM clean_with_product_codes;

SELECT *
FROM (
    VALUES
        (1, 'Missing customer ID', (SELECT COUNT(*) FROM clean_raw) - (SELECT COUNT(*) FROM clean_with_customer)),
        (2, 'Cancelled invoice (starts with C)', (SELECT COUNT(*) FROM clean_with_customer) - (SELECT COUNT(*) FROM clean_without_cancellations)),
        (3, 'Quantity <= 0 or missing/invalid', (SELECT COUNT(*) FROM clean_without_cancellations) - (SELECT COUNT(*) FROM clean_with_positive_quantity)),
        (4, 'Price <= 0 or missing/invalid', (SELECT COUNT(*) FROM clean_with_positive_quantity) - (SELECT COUNT(*) FROM clean_with_positive_price)),
        (5, 'Non-product stock code', (SELECT COUNT(*) FROM clean_with_positive_price) - (SELECT COUNT(*) FROM clean_with_product_codes)),
        (6, 'Exact duplicate row', (SELECT COUNT(*) FROM clean_with_product_codes) - (SELECT COUNT(*) FROM clean_deduplicated))
) AS removal_counts(rule_order, rule, rows_removed)
ORDER BY rule_order;
