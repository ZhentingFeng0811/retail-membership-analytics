-- Automated data-quality and reconciliation checks.
-- The Python runner fails if any check has passed = false.

CREATE OR REPLACE TABLE audit.quality_checks AS
WITH checks AS (
    SELECT 'transactions_row_count' AS check_name, 2595732 AS expected, COUNT(*) AS actual
    FROM staging.transactions
    UNION ALL
    SELECT 'distinct_households', 2500, COUNT(DISTINCT household_key)
    FROM staging.transactions
    UNION ALL
    SELECT 'duplicate_household_basket_product_rows', 0,
           COUNT(*) - COUNT(DISTINCT (household_key || '|' || CAST(basket_id AS VARCHAR) || '|' || CAST(product_id AS VARCHAR)))
    FROM staging.transactions
    UNION ALL
    SELECT 'negative_sales_rows', 0, COUNT(*) FROM staging.transactions WHERE sales_value < 0
    UNION ALL
    SELECT 'transactions_missing_product_dimension', 0, COUNT(*)
    FROM staging.transactions t LEFT JOIN staging.products p USING (product_id)
    WHERE p.product_id IS NULL
    UNION ALL
    SELECT 'campaign_exposure_rows', 7208, COUNT(*) FROM intermediate.campaign_exposures
    UNION ALL
    SELECT 'redemptions_outside_campaign_window', 0, COUNT(*)
    FROM staging.coupon_redemptions r
    JOIN staging.campaigns d USING (campaign)
    WHERE r.day NOT BETWEEN d.start_day AND d.end_day
    UNION ALL
    SELECT 'redemptions_without_target_exposure', 0, COUNT(*)
    FROM staging.coupon_redemptions r
    LEFT JOIN staging.campaign_targets t
      ON t.campaign = r.campaign AND t.household_key = r.household_key
    WHERE t.household_key IS NULL
    UNION ALL
    SELECT 'rfm_households', 2500, COUNT(*) FROM marts.household_rfm
    UNION ALL
    SELECT 'rfm_unassigned_segments', 0, COUNT(*) FROM marts.household_rfm WHERE segment IS NULL
    UNION ALL
    SELECT 'rfm_sales_reconciliation_cents', 0,
           ABS(CAST(ROUND((SELECT SUM(total_sales) FROM marts.household_rfm), 2) AS DECIMAL(18,2))
             - CAST(ROUND((SELECT SUM(sales_value) FROM staging.transactions), 2) AS DECIMAL(18,2)))
    UNION ALL
    SELECT 'campaign_matching_duplicate_targets', 0,
           COUNT(*) - COUNT(DISTINCT (campaign || '|' || target_household_key))
    FROM marts.campaign_matching_pairs
    UNION ALL
    SELECT 'campaign_matching_null_did', 0, COUNT(*) FROM marts.campaign_matching_pairs WHERE did_daily IS NULL
    UNION ALL
    SELECT 'campaign_matching_zero_matched_typeA_campaigns', 0,
           (SELECT COUNT(*) FROM intermediate.campaign_windows) - COUNT(DISTINCT campaign)
    FROM marts.campaign_matching_pairs
)
SELECT
    check_name,
    expected,
    actual,
    (actual = expected) AS passed
FROM checks;
