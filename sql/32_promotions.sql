-- Promotion dependence and category-level discount intensity.
-- Promo sales = net sales recorded on lines with any retail, coupon, or coupon-match discount.
-- Discount depth = discount amount / gross sales value (net sales + discount amount).

CREATE OR REPLACE TABLE marts.promo_dependency AS
SELECT
    household_key,
    segment,
    total_sales,
    promo_sales,
    coupon_linked_sales,
    discount_amt,
    gross_sales,
    promo_share,
    discount_depth,
    coupon_linked_share,
    baskets,
    avg_basket_value,
    recency_days,
    CASE
        WHEN promo_share < 0.40 THEN 'Low (<40%)'
        WHEN promo_share < 0.60 THEN 'Balanced (40-60%)'
        ELSE 'High (60%+)'
    END AS promo_band
FROM marts.household_rfm;

CREATE OR REPLACE TABLE marts.promo_band_summary AS
SELECT
    promo_band,
    COUNT(*) AS households,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS household_share_pct,
    ROUND(SUM(total_sales), 2) AS total_sales,
    ROUND(100.0 * SUM(total_sales) / SUM(SUM(total_sales)) OVER (), 1) AS sales_share_pct,
    ROUND(AVG(total_sales), 2) AS avg_household_sales,
    ROUND(AVG(avg_basket_value), 2) AS avg_basket_value,
    ROUND(100.0 * AVG(promo_share), 1) AS avg_promo_share_pct,
    ROUND(100.0 * AVG(discount_depth), 1) AS avg_discount_depth_pct,
    ROUND(100.0 * AVG(coupon_linked_share), 2) AS avg_coupon_linked_share_pct,
    ROUND(AVG(recency_days), 1) AS avg_recency_days
FROM marts.promo_dependency
GROUP BY promo_band;

CREATE OR REPLACE TABLE marts.department_promo AS
SELECT
    department,
    ROUND(SUM(sales_value), 2) AS sales,
    ROUND(SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END), 2) AS promo_sales,
    ROUND(100.0 * SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) / SUM(sales_value), 1) AS promo_sales_pct,
    ROUND(100.0 * AVG(is_promoted), 1) AS promo_line_pct,
    ROUND(100.0 * SUM(total_discount_amt) / NULLIF(SUM(gross_sales_value), 0), 1) AS discount_depth_pct,
    COUNT(*) AS line_items,
    COUNT(DISTINCT household_key) AS households
FROM intermediate.transactions_enriched
WHERE department IS NOT NULL
GROUP BY department;

CREATE OR REPLACE TABLE marts.weekly_performance AS
SELECT
    week_no,
    MIN(day) AS first_day,
    MAX(day) AS last_day,
    ROUND(SUM(sales_value), 2) AS sales,
    ROUND(SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END), 2) AS promo_sales,
    ROUND(100.0 * SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) / SUM(sales_value), 1) AS promo_sales_pct,
    COUNT(DISTINCT basket_id) AS baskets,
    COUNT(DISTINCT household_key) AS active_households,
    ROUND(SUM(sales_value) / COUNT(DISTINCT basket_id), 2) AS avg_basket_value
FROM intermediate.transactions_enriched
GROUP BY week_no;

CREATE OR REPLACE TABLE marts.promo_overview AS
SELECT
    ROUND(SUM(sales_value), 2) AS net_sales,
    ROUND(SUM(total_discount_amt), 2) AS total_discount_amt,
    ROUND(SUM(gross_sales_value), 2) AS gross_sales,
    ROUND(100.0 * SUM(total_discount_amt) / SUM(gross_sales_value), 1) AS overall_discount_depth_pct,
    ROUND(SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END), 2) AS promo_sales,
    ROUND(100.0 * SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) / SUM(sales_value), 1) AS promo_sales_pct,
    ROUND(100.0 * AVG(is_promoted), 1) AS promo_line_pct,
    ROUND(SUM(CASE WHEN is_coupon_linked = 1 THEN sales_value ELSE 0 END), 2) AS coupon_linked_sales,
    ROUND(100.0 * SUM(CASE WHEN is_coupon_linked = 1 THEN sales_value ELSE 0 END) / SUM(sales_value), 2) AS coupon_linked_sales_pct,
    COUNT(*) AS line_items,
    COUNT(DISTINCT household_key) AS households,
    COUNT(DISTINCT basket_id) AS baskets
FROM intermediate.transactions_enriched;
